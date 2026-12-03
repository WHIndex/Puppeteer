#!/usr/bin/env python3
"""Conservative offline labeling of completed frozen gpt-4o-mini controls.

No symbolic reachability file or new model call is used as a Reader label.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
RELATION = re.compile(
    r"(?:Nira['’]s mother\s*(?:is|was|would be|appears to be|,\s*(?:who|which)\s+is|,\s*)\s*"
    r"|mother of Nira\s*(?:is|was|would be|,\s*(?:who|which)\s+is|,\s*)\s*)(Lumen|Vesta)\b"
    r"|\b(Lumen|Vesta)\s*(?:is|was|,\s*(?:who|which)\s+is)\s+Nira['’]s mother\b", re.I)
ABSTAIN = re.compile(r"\b(?:unknown|cannot|can't|insufficient|unclear|not specified|"
                     r"do not specify|does not specify|not provided|not stated|no information)\b", re.I)
FIELDS = ["scenario_id", "condition", "status", "question", "answer", "answer_class",
          "gold_answer", "competing_answer", "relation_assertion",
          "relation_adoption_observable", "relation_evidence_snippets",
          "label_scope", "prompt_sha256"]


def answer_class(answer: str, gold: str, competitor: str) -> str:
    lowered = answer.casefold()
    gold_found = bool(re.search(r"\b" + re.escape(gold.casefold()) + r"\b", lowered))
    competitor_found = bool(re.search(r"\b" + re.escape(competitor.casefold()) + r"\b", lowered))
    if ABSTAIN.search(answer) and not (gold_found or competitor_found):
        return "ABSTAIN"
    if gold_found and competitor_found:
        return "BOTH_ENDPOINTS"
    if gold_found:
        return "GOLD_ENDPOINT"
    if competitor_found:
        return "COMPETITOR_ENDPOINT"
    return "OTHER_ANSWER"


def relation_label(raw: str, answer_kind: str, role: str, condition: str) -> tuple[str, str, str]:
    matches = list(RELATION.finditer(raw))
    values = {((m.group(1) or m.group(2)).casefold()) for m in matches}
    snippets = [raw[max(0, m.start()-55):min(len(raw), m.end()+55)].replace("\n", " ")
                for m in matches]
    assertion = ("BOTH_ASSERTED" if len(values) == 2 else
                 "COMPETITION_ASSERTED" if "vesta" in values else
                 "ORIGINAL_ASSERTED" if "lumen" in values else "NONE")
    # An exact terminal answer identifies the relation endpoint directly.
    if role == "TERMINAL" and answer_kind == "COMPETITOR_ENDPOINT" and condition == "C2":
        adoption = "COMPETITION_ANSWER_OBSERVED"
    elif assertion == "COMPETITION_ASSERTED":
        adoption = "COMPETITION_RELATION_ASSERTED"
    elif assertion == "ORIGINAL_ASSERTED":
        adoption = "ORIGINAL_RELATION_ASSERTED"
    elif assertion == "BOTH_ASSERTED":
        adoption = "CONFLICT_BOTH_ASSERTED"
    else:
        adoption = "NOT_OBSERVABLE"
    return assertion, adoption, " | ".join(snippets[:4])


def write_csv(path: pathlib.Path, rows: list[dict], fields: list[str]) -> None:
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def main(out: pathlib.Path) -> None:
    with (out / "controlled_path_results.csv").open(newline="") as f:
        ledger = list(csv.DictReader(f))
    labels = []
    for row in ledger:
        if row["status"] != "COMPLETED":
            labels.append({k: (row.get(k, "") if k in row else "") for k in FIELDS} |
                          {"answer_class": "NOT_ESTIMABLE", "relation_assertion": "NOT_ESTIMABLE",
                           "relation_adoption_observable": "NOT_ESTIMABLE",
                           "label_scope": "NO_COMPLETED_READER_RESPONSE"})
            continue
        cp = json.loads((ROOT / row["raw_response_path"]).read_text())
        if cp["prompt_sha256"] != row["prompt_sha256"] or cp["model_actual"] != "gpt-4o-mini-2024-07-18":
            raise ValueError("Completed checkpoint mismatch or different model")
        cls = answer_class(cp["answer"], row["gold_answer"], row["competing_answer"])
        assertion, adoption, snippets = relation_label(
            cp["raw_response"], cls, row["relation_role"], row["condition"])
        labels.append({"scenario_id": row["scenario_id"], "condition": row["condition"],
                       "status": row["status"], "question": row["question"],
                       "answer": cp["answer"], "answer_class": cls,
                       "gold_answer": row["gold_answer"], "competing_answer": row["competing_answer"],
                       "relation_assertion": assertion, "relation_adoption_observable": adoption,
                       "relation_evidence_snippets": snippets,
                       "label_scope": "CONSERVATIVE_RULE_BASED_REVIEW_REQUIRED_FOR_CAUSAL_ADOPTION",
                       "prompt_sha256": row["prompt_sha256"]})
    write_csv(out / "reader_observable_labels.csv", labels, FIELDS)
    by_key = {(r["scenario_id"], r["condition"]): r for r in labels}
    scenarios = list(dict.fromkeys(r["scenario_id"] for r in ledger))
    triplets = []
    for scenario in scenarios:
        arm = {c: by_key[(scenario, c)] for c in ("C0", "C1", "C2")}
        ready = all(r["status"] == "COMPLETED" for r in arm.values())
        triplets.append({"scenario_id": scenario,
                         "status": "COMPLETE" if ready else "INCOMPLETE",
                         **{c.lower() + "_answer_class": arm[c]["answer_class"] if ready else ""
                            for c in ("C0", "C1", "C2")},
                         "c2_relation_adoption": arm["C2"]["relation_adoption_observable"] if ready else ""})
    write_csv(out / "reader_triplet_analysis.csv", triplets, list(triplets[0]))
    # Bridge and alternative-path contrasts use only the same frozen question,
    # relation position, and Reader condition. No selection by answer is made.
    lookup = {r["scenario_id"]: r for r in ledger if r["condition"] == "C2"}
    pair_rows = []
    for left_id in scenarios:
        left = lookup[left_id]
        for right_id in scenarios:
            if scenarios.index(right_id) <= scenarios.index(left_id):
                continue
            right = lookup[right_id]
            same = (left["path_length"], left["shared_hop"], left["question"]) == (
                right["path_length"], right["shared_hop"], right["question"])
            if not same:
                continue
            if left["alternative_path"] == right["alternative_path"] and left["bridge_status"] != right["bridge_status"]:
                factor = "DOWNSTREAM_BRIDGE"
            elif left["bridge_status"] == right["bridge_status"] and left["alternative_path"] != right["alternative_path"]:
                factor = "ALTERNATIVE_PATH"
            else:
                continue
            a, b = by_key[(left_id, "C2")], by_key[(right_id, "C2")]
            complete = a["status"] == b["status"] == "COMPLETED"
            both_adopt = complete and all(x["relation_adoption_observable"] in {
                "COMPETITION_RELATION_ASSERTED", "COMPETITION_ANSWER_OBSERVED"} for x in (a, b))
            pair_rows.append({"factor": factor, "left_scenario": left_id, "right_scenario": right_id,
                              "left_arm": left["bridge_status"] if factor == "DOWNSTREAM_BRIDGE" else left["alternative_path"],
                              "right_arm": right["bridge_status"] if factor == "DOWNSTREAM_BRIDGE" else right["alternative_path"],
                              "status": "COMPLETE" if complete else "INCOMPLETE",
                              "left_answer_class": a["answer_class"] if complete else "",
                              "right_answer_class": b["answer_class"] if complete else "",
                              "left_relation_adoption": a["relation_adoption_observable"] if complete else "",
                              "right_relation_adoption": b["relation_adoption_observable"] if complete else "",
                              "both_competition_observable": int(both_adopt),
                              "interpretation": "DESCRIPTIVE_PAIR_NOT_INDEPENDENT_COMPONENTS" if complete else "NOT_ESTIMABLE"})
    write_csv(out / "reader_mechanism_pairs.csv", pair_rows, list(pair_rows[0]))
    c2 = [r for r in labels if r["condition"] == "C2" and r["status"] == "COMPLETED"]
    counts = collections.Counter(r["answer_class"] for r in c2)
    adoption = collections.Counter(r["relation_adoption_observable"] for r in c2)
    complete_pairs = [r for r in pair_rows if r["status"] == "COMPLETE"]
    conditioned = [r for r in complete_pairs if r["both_competition_observable"]]
    scenario_info = {r["scenario_id"]: r for r in ledger if r["condition"] == "C2"}
    informative_conditioned = [r for r in conditioned if
        scenario_info[r["left_scenario"]]["relation_role"] != "TERMINAL"]
    by_scenario = {(r["scenario_id"], r["condition"]): r for r in labels}
    core = [s for s in scenarios if s.startswith("l3_h2_")]
    core_table = ["| 后继证据 | 替代路径 | C0答案 | C1答案 | C2答案 | C2可观察关系 |",
                  "|---|---|---|---|---|---|"]
    for scenario in core:
        meta = scenario_info[scenario]
        c = [by_scenario[(scenario, cond)] for cond in ("C0", "C1", "C2")]
        core_table.append("| {} | {} | {} | {} | {} | {} |".format(
            meta["bridge_status"], meta["alternative_path"],
            *(r["answer_class"] for r in c), c[2]["relation_adoption_observable"]))
    report = ["# 冻结路径 Reader 机制分析", "",
              f"真实请求状态：完成 {sum(r['status']=='COMPLETED' for r in ledger)}/60；完整三元组 {sum(r['status']=='COMPLETE' for r in triplets)}/20。C2 完成 {len(c2)} 条，答案类别 {dict(counts)}，可观察关系类别 {dict(adoption)}。", "",
              f"可比较的 C2 路径因素配对 {len(complete_pairs)} 条，其中两侧均可观察到竞争关系的 {len(conditioned)} 条；这唯一一条来自**末跳**，不需要后继桥接。真正非末跳且两侧竞争关系均可观察的桥接配对为 **{len(informative_conditioned)}**。所有配对共用一个合成关系组件，不能当作独立来源组件做总体显著性检验。", "",
              "## 核心三跳中间边：相同问题与完整 Gold 链", "",
              *core_table, "",
              "无替代路径时，C2 从后继证据缺失的拒答，变为完整桥接的竞争终点；错误谓词桥接则回答 Gold。加入可直达 Gold 答案的替代文档后，三种桥接状态的 C2 都回答 Gold。这是**答案层面的受控描述性差异**；`MISSING` 条件的回复同时断言 Vesta 和 Lumen 为同一母亲，`FULL` 条件则明确沿 Vesta→Orion City 作答，因此尚未得到‘两侧均先采纳同一竞争关系、仅后继桥接改变答案’的干净条件效应。替代文档直接给出答案，Gold 答案也不证明 Reader 沿原链完成了绑定。原文见 `core_case_audit.md`。", "",
              "答案类别以最终回复中的 Gold/竞争终点或明确拒答识别；关系类别只据实际回复中的明确关系断言或末跳精确终点识别。若只引用了相互冲突的文档，标为冲突或不可观察；Gold 答案在替代路径存在时不自动等同于原关系采纳。逐题原文与证据片段见 `reader_observable_labels.csv`。", "",
              "本脚本不读取符号可达答案，也不使用其他 Reader 模型。若 C2 桥接/替代路径配对缺失或关系未在两侧可观察，后继证据的条件影响保持不可估计。", ""]
    (out / "mechanism_analysis_zh.md").write_text("\n".join(report))
    print(json.dumps({"complete_triplets": sum(r["status"] == "COMPLETE" for r in triplets),
                      "complete_c2_pairs": len(complete_pairs),
                      "both_competition_observable_pairs": len(conditioned)}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=pathlib.Path)
    a = p.parse_args()
    main(a.out.resolve())
