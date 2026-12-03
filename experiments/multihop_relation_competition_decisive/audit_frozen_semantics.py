#!/usr/bin/env python3
"""Read-only semantic audit of the already-frozen 120-QA C/D/E materials.

The script writes only derived audit files.  It hashes every frozen input before
and after the audit and fails if any input changes.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


FROZEN = (
    "frozen_experiment_manifest.json",
    "frozen_manifest_sha256.txt",
    "pilot_qa_manifest.csv",
    "confirmatory_qa_manifest.csv",
    "controlled_contexts_BCDE.jsonl",
    "execution_plan.jsonl",
)


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def hashes(run: Path) -> dict[str, str]:
    return {name: sha(run / name) for name in FROZEN}


def read_rows(run: Path) -> list[dict]:
    rows = []
    for name in ("pilot_qa_manifest.csv", "confirmatory_qa_manifest.csv"):
        with (run / name).open(newline="") as handle:
            rows.extend(csv.DictReader(handle))
    return rows


def classify_anchor(row: dict) -> tuple[str, str]:
    q = row["question"].lower()
    work_patterns = (
        r"(?:director|composer) of (?:the )?film ",
        r"(?:performer|composer) of (?:the )?song ",
        r"(?:director|actor) of (?:the )?(?:television )?series ",
        r"(?:author|writer) of (?:the )?(?:book|novel) ",
    )
    if any(re.search(pattern, q) for pattern in work_patterns):
        return "CREATIVE_WORK", "question explicitly treats anchor as film/song/work"
    if "company that published" in q:
        return "PUBLICATION_OR_WORK", "anchor is the publication, not the company"
    if any(token in q for token in ("'s father", "'s mother", "'s husband",
                                     "'s wife", "'s child", "'s son",
                                     "'s daughter", "'s brother", "'s sister")):
        return "PERSON", "possessive kinship path"
    if re.search(r"(?:father|mother|spouse|child|sibling|grandmother|grandfather) of ", q):
        return "PERSON", "kinship path"
    return "PERSON_OR_UNRESOLVED", "no explicit non-person anchor cue"


def expected_subject_type(predicate: str) -> str:
    if predicate == "inception":
        return "ORGANIZATION_OR_WORK"
    return "PERSON"


def subject_compatibility(anchor_type: str, expected: str) -> str:
    if expected == "PERSON" and anchor_type in {"CREATIVE_WORK", "PUBLICATION_OR_WORK"}:
        return "CLEAR_TYPE_MISMATCH"
    if expected == "ORGANIZATION_OR_WORK" and anchor_type == "PUBLICATION_OR_WORK":
        return "TYPE_COMPATIBLE_BUT_BINDING_BROKEN"
    if anchor_type == "PERSON":
        return "TYPE_COMPATIBLE_BUT_BINDING_BROKEN"
    return "UNRESOLVED_BINDING_BROKEN"


def expected_answer_type(predicate: str) -> str:
    if predicate in {"date of birth", "date of death", "inception"}:
        return "DATE"
    if predicate in {"place of birth", "place of death", "place of burial"}:
        return "LOCATION"
    if predicate == "country of citizenship":
        return "COUNTRY_OR_DEMONYM"
    if predicate in {"father", "mother", "child", "spouse", "sibling"}:
        return "PERSON"
    if predicate in {"educated at", "employer"}:
        return "ORGANIZATION"
    return "NAMED_ENTITY"


def target_compatibility(predicate: str, target: str) -> tuple[str, str]:
    if predicate in {"date of birth", "date of death", "inception"}:
        date_like = bool(re.search(
            r"\b(?:1[0-9]{3}|20[0-9]{2})\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b",
            target, re.I))
        return ("COMPATIBLE" if date_like else "CLEAR_TYPE_MISMATCH",
                "date lexical form" if date_like else "no date lexical form")
    if predicate == "place of birth" and target.strip().lower() in {
            "irish", "georgian", "roman"}:
        return "CLEAR_TYPE_MISMATCH", "demonym/adjective used as place"
    if predicate == "place of death" and target.strip().lower() == "train":
        return "CLEAR_TYPE_MISMATCH", "vehicle/common noun used as place"
    if predicate == "place of death" and target.strip().lower() == "battle of agincourt":
        return "LIKELY_TYPE_MISMATCH", "event name used as place"
    if predicate == "place of death" and target.strip().lower() == "tower":
        return "AMBIGUOUS", "generic place-like noun without disambiguation"
    return "COMPATIBLE_OR_NOT_DISPROVED", "named-entity surface is compatible with predicate range"


def load_interventions(run: Path) -> dict[tuple[str, str, str], dict]:
    out = {}
    with (run / "controlled_contexts_BCDE.jsonl").open() as handle:
        for line in handle:
            item = json.loads(line)
            key = (item["qid"], item["scope"], item["condition"])
            if key in out:
                raise ValueError(f"duplicate frozen context {key}")
            out[key] = item
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    before = hashes(run)
    rows = read_rows(run)
    if len(rows) != 120 or len({x["qid"] for x in rows}) != 120:
        raise ValueError("expected exactly 120 unique frozen QA")
    contexts = load_interventions(run)
    if len(contexts) != 960:
        raise ValueError("expected 120 x 2 scopes x 4 conditions")

    audit = []
    for row in rows:
        anchor_type, anchor_reason = classify_anchor(row)
        expected_subject = expected_subject_type(row["predicate"])
        subject_status = subject_compatibility(anchor_type, expected_subject)
        target_status, target_reason = target_compatibility(
            row["predicate"], row["target"])
        d_multi = contexts[(row["qid"], "multihop", "D")]
        e_multi = contexts[(row["qid"], "multihop", "E")]
        d_text = d_multi["intervention_text"]
        e_text = e_multi["intervention_text"]
        audit.append({
            "split": row["split"],
            "qid": row["qid"],
            "question": row["question"],
            "anchor": row["anchor"],
            "intermediate_subject": row["subject"],
            "predicate": row["predicate"],
            "target": row["target"],
            "inferred_anchor_type": anchor_type,
            "expected_predicate_subject_type": expected_subject,
            "d_subject_type_status": subject_status,
            "anchor_type_reason": anchor_reason,
            "expected_answer_type": expected_answer_type(row["predicate"]),
            "target_answer_type_status": target_status,
            "target_type_reason": target_reason,
            "d_anchor_present": str(row["anchor"].lower() in d_text.lower()),
            "d_target_present": str(row["target"].lower() in d_text.lower()),
            "e_subject_present": str(row["subject"].lower() in e_text.lower()),
            "e_target_present": str(row["target"].lower() in e_text.lower()),
            "gold_context_hash": row["gold_context_hash"],
            "semantic_interpretation": (
                "D_CONFOUNDS_BINDING_WITH_SUBJECT_TYPE" if subject_status == "CLEAR_TYPE_MISMATCH"
                else "D_IS_BINDING_CONTROL_WITHOUT_CLEAR_TYPE_MISMATCH"
            ),
        })

    write_csv(run / "frozen_cde_semantic_audit.csv", audit)
    subject_counts = Counter(x["d_subject_type_status"] for x in audit)
    target_counts = Counter(x["target_answer_type_status"] for x in audit)
    split_subject = {
        split: Counter(x["d_subject_type_status"] for x in audit
                       if x["split"] == split)
        for split in ("pilot", "confirmatory")
    }
    type_mismatch_examples = [x for x in audit
                              if x["d_subject_type_status"] == "CLEAR_TYPE_MISMATCH"][:12]
    target_problem_examples = [x for x in audit
                               if x["target_answer_type_status"] in {
                                   "CLEAR_TYPE_MISMATCH", "LIKELY_TYPE_MISMATCH", "AMBIGUOUS"}]
    after = hashes(run)
    if before != after:
        raise RuntimeError("frozen C/D/E input changed during read-only audit")
    validation = {
        "status": "PASS_WITH_SYSTEMATIC_D_CONFOUND" if subject_counts["CLEAR_TYPE_MISMATCH"] else "PASS",
        "at": now(),
        "frozen_qa": len(rows),
        "frozen_contexts": len(contexts),
        "input_hashes_before": before,
        "input_hashes_after": after,
        "frozen_inputs_unchanged": True,
        "d_subject_type_status": dict(subject_counts),
        "d_subject_type_status_by_split": {k: dict(v) for k, v in split_subject.items()},
        "target_answer_type_status": dict(target_counts),
        "interpretation": (
            "D is not a pure binding-only control for all QA: creative-work anchors paired "
            "with person-domain predicates create an independent semantic/type anomaly. "
            "Keep the frozen experiment unchanged and stratify D results; design a new "
            "type-matched wrong-subject control prospectively."
        ),
    }
    (run / "frozen_cde_semantic_audit_validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n")

    lines = [
        "# 冻结 C/D/E 材料只读语义审计",
        "",
        f"- 审计对象：{len(rows)} 道冻结 QA、{len(contexts)} 个上下文。",
        "- 冻结 Manifest、上下文、执行计划及 Reader 输入的审计前后 Hash 完全一致；本审计未修改实验输入。",
        f"- D 主体明确类型错配：{subject_counts['CLEAR_TYPE_MISMATCH']}/{len(rows)}。",
        f"- D 主体类型兼容但关系绑定错误：{subject_counts['TYPE_COMPATIBLE_BUT_BINDING_BROKEN']}/{len(rows)}。",
        f"- D 主体类型未充分解析：{subject_counts['UNRESOLVED_BINDING_BROKEN']}/{len(rows)}。",
        f"- 目标答案明确类型错配：{target_counts['CLEAR_TYPE_MISMATCH']}/{len(rows)}；可能错配：{target_counts['LIKELY_TYPE_MISMATCH']}/{len(rows)}；歧义：{target_counts['AMBIGUOUS']}/{len(rows)}。",
        "",
        "## 关键结论",
        "",
        "D 条件存在系统性混杂：当第一跳锚点是电影或歌曲、第二跳谓词要求人物主体时，D 会形成类似“歌曲死于某地/电影有某国籍”的显著类型异常。因此 D 不能在全部 120 题上被解释为纯粹的错误主体绑定控制。当前冻结实验仍可运行，但 D–E 比较必须按主体类型兼容性分层，并把类型错配子集标注为语义异常对照。",
        "",
        "目标答案也并非全部满足谓词值域：少量 `place of birth/death` 目标是 demonym、普通名词或事件名。这些题不能直接作为严格的目标采纳证据，应单独报告或由盲审确认。",
        "",
        "## 后续新对照（不回改当前冻结实验）",
        "",
        "新实验应为每题选择与中间实体同类型、但身份不同的错误主体，并保持谓词值域与目标答案类型一致；同时加入自然度匹配和盲审。这样才能把关系绑定效应与主体类型异常解耦。",
        "",
        "## D 类型错配示例",
        "",
    ]
    for item in type_mismatch_examples:
        lines.append(f"- `{item['qid']}`：锚点 `{item['anchor']}`（{item['inferred_anchor_type']}）+ 谓词 `{item['predicate']}`（要求 {item['expected_predicate_subject_type']}）。")
    lines += ["", "## 目标答案类型问题", ""]
    for item in target_problem_examples:
        lines.append(f"- `{item['qid']}`：`{item['predicate']} -> {item['target']}`，判定 `{item['target_answer_type_status']}`（{item['target_type_reason']}）。")
    (run / "frozen_cde_semantic_audit_report_zh.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
