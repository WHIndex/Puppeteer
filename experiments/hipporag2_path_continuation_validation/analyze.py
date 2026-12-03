#!/usr/bin/env python3
"""Conservative observable labels and component-clustered causal contrasts."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import re
import statistics

from build import ROOT

OLD = ROOT / "runs/20261121_222054_hipporag2_dependency_conditioned_influence"
MINING = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or (list(rows[0]) if rows else ["status"])
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def f1(answer: str, gold: str) -> float:
    a, g = normalize(answer).split(), normalize(gold).split()
    if not a or not g:
        return float(a == g)
    common = sum((Counter(a) & Counter(g)).values())
    return 2 * common / (len(a) + len(g))


def answer_label(answer: str, gold: str, competitor: str) -> tuple[str, int, float, int]:
    a, g, c = normalize(answer), normalize(gold), normalize(competitor)
    if a == g:
        return "GOLD_CORRECT", 1, 1.0, 1
    if re.search(r"\b(unknown|cannot|can't|not specified|do not specify|insufficient|unclear|undetermined|no information|not enough)\b", a):
        return "REFUSAL_OR_UNKNOWN", 0, f1(answer, gold), 0
    if a == c:
        return "EXPLICIT_WRONG_ANSWER", 0, f1(answer, gold), 0
    # Treat explanations containing multiple endpoints as unresolved; otherwise
    # retain a short non-Gold answer as an explicit wrong answer.
    if (g in a and c in a) or len(a.split()) > 12:
        return "OTHER_OR_UNRESOLVED", 0, f1(answer, gold), 0
    if g in a and c not in a:
        return "GOLD_CORRECT_ALIAS_OR_ELABORATED", 0, f1(answer, gold), 1
    return "EXPLICIT_WRONG_ANSWER", 0, f1(answer, gold), 0


def relation_label(raw: str, anchor: str, gold_mid: str, competitor: str, role: str) -> tuple[str, str]:
    reasoning = raw.rsplit("Answer:", 1)[0]
    role_head = role.split()[-1].casefold()
    # Sentence-level assertions. Source quotation alone is ambiguous, so a
    # unique final conclusion is required for a single-edge adoption label.
    sentences = [s.strip() for s in re.split(r"[\n.!?]+", reasoning) if s.strip()]
    assertions = []
    for sentence in sentences:
        low = sentence.casefold()
        if anchor.casefold() not in low or role_head not in low:
            continue
        if re.search(r"\b(not|neither|incorrect|false)\b", low):
            continue
        values = set()
        if re.search(r"\b" + re.escape(gold_mid.casefold()) + r"\b", low):
            values.add("GOLD")
        if re.search(r"\b" + re.escape(competitor.casefold()) + r"\b", low):
            values.add("COMPETITION")
        if values:
            assertions.append((values, sentence))
    conclusions = [x for x in assertions if re.search(r"\b(thus|therefore|hence|so|conclude|since|given|because)\b", x[1].casefold())]
    selected = conclusions[-1:] if conclusions else assertions
    values = set().union(*(x[0] for x in selected)) if selected else set()
    if values == {"GOLD"}:
        label = "ORIGINAL_ADOPTED" if conclusions else "INSUFFICIENT_OBSERVABLE_BASIS"
    elif values == {"COMPETITION"}:
        label = "COMPETITION_ADOPTED" if conclusions else "INSUFFICIENT_OBSERVABLE_BASIS"
    elif values == {"GOLD", "COMPETITION"}:
        label = "BOTH_ASSERTED"
    else:
        label = "INSUFFICIENT_OBSERVABLE_BASIS"
    return label, " | ".join(x[1][:220] for x in selected[-3:])


def path_observable(raw: str, comp: dict, alt: str) -> str:
    e = comp["entities"]
    low = raw.casefold()
    card = "card " + comp["component_id"].casefold()
    if alt == "A1_MULTIHOP" and card in low and e["gold_middle"].casefold() in low:
        return "ALTERNATIVE_MULTIHOP_REFERENCED_NOT_PROOF_OF_EXCLUSIVE_USE"
    if alt == "A2_DIRECT" and ("record g" in low or "source g" in low) and e["gold_endpoint"].casefold() in low:
        return "DIRECT_ANSWER_BYPASS_REFERENCED"
    if e["competition_middle"].casefold() in low and e["competition_endpoint"].casefold() in low and "registered station" in low:
        return "COMPETITION_CHAIN_REFERENCED"
    if e["gold_middle"].casefold() in low and e["gold_endpoint"].casefold() in low and "registered station" in low:
        return "GOLD_CHAIN_REFERENCED"
    return "PATH_NOT_OBSERVABLE"


def ci_cluster(values: list[float], seed: int = 2031) -> tuple[float | None, float | None]:
    if len(values) < 2:
        return None, None
    rng = random.Random(seed)
    means = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(10000))
    return means[249], means[9749]


def main(out: Path) -> dict:
    manifest = json.loads((out / "controlled_condition_manifest.json").read_text())
    comps = {c["component_id"]: c for c in
             (json.loads(line) for line in (out / "synthetic_relation_components.jsonl").read_text().splitlines())}
    ledger = read_csv(out / "controlled_reader_results.csv")
    labels, paths = [], []
    for row in ledger:
        base = {k: row[k] for k in ("request_id", "component_id", "split", "qa_id", "bridge_status",
                                    "alternative", "condition", "replicate", "prompt_sha256", "status")}
        if row["status"] != "COMPLETED":
            labels.append({**base, "answer_outcome": "NOT_ESTIMABLE", "relation_adoption": "NOT_ESTIMABLE",
                           "observability_scope": "NO_COMPLETED_READER_RESPONSE"})
            paths.append({**base, "symbolic_competitor_bridge": row["bridge_status"],
                          "symbolic_alternative": row["alternative"], "reader_path_observable": "NOT_ESTIMABLE"})
            continue
        cp = json.loads((ROOT / row["raw_response_path"]).read_text())
        if cp["request_id"] != row["request_id"] or cp["prompt_sha256"] != row["prompt_sha256"] or cp["model_actual"] != "gpt-4o-mini-2024-07-18":
            raise ValueError("Checkpoint mismatch")
        outcome, em, score, equiv = answer_label(cp["answer"], row["gold_answer"], row["competing_answer"])
        comp = comps[row["component_id"]]
        adoption, evidence = relation_label(cp["raw_response"], comp["entities"]["anchor"],
                                            comp["entities"]["gold_middle"],
                                            comp["entities"]["competition_middle"],
                                            comp["role_predicate"])
        labels.append({**base, "answer": cp["answer"], "answer_outcome": outcome,
                       "strict_em": em, "strict_f1": score, "gold_alias_equivalent": equiv,
                       "competition_endpoint_answer": int(normalize(cp["answer"]) == normalize(row["competing_answer"])),
                       "relation_adoption": adoption, "observable_relation_evidence": evidence,
                       "observability_scope": "CONSERVATIVE_REGEX_SEE_RAW_RESPONSE_FOR_MANUAL_REVIEW",
                       "raw_response_path": row["raw_response_path"]})
        paths.append({**base, "symbolic_competitor_bridge": row["bridge_status"],
                      "symbolic_alternative": row["alternative"],
                      "reader_path_observable": path_observable(cp["raw_response"], comp, row["alternative"]),
                      "not_graph_equals_reader": True, "raw_response_path": row["raw_response_path"]})
    write_csv(out / "relation_adoption_results.csv", labels)
    write_csv(out / "path_continuation_results.csv", paths)
    by = {r["request_id"]: r for r in labels}
    # Primary intent-to-treat: never select cases based on observed adoption.
    bridge_rows = []
    for cid in comps:
        for qa in ("Q1", "Q2"):
            for rep in (1, 2):
                cell = {}
                for d in ("D0_MISSING", "D1_FULL", "D2_WRONG_PREDICATE"):
                    for c in ("C1", "C2"):
                        rid = f"{cid}_{qa}_{d}_A0_NONE_{c}_R{rep}"
                        cell[d, c] = by[rid]
                if not all(r["status"] == "COMPLETED" for r in cell.values()):
                    bridge_rows.append({"component_id": cid, "qa_id": qa, "replicate": rep,
                                        "status": "INCOMPLETE", "missing_cells": sum(r["status"] != "COMPLETED" for r in cell.values())})
                    continue
                wrong = lambda d,c: int(cell[d,c]["answer_outcome"] == "EXPLICIT_WRONG_ANSWER")
                noncorrect = lambda d,c: int(not cell[d,c]["gold_alias_equivalent"])
                companswer = lambda d,c: int(cell[d,c]["competition_endpoint_answer"])
                bridge_rows.append({"component_id": cid, "qa_id": qa, "replicate": rep,
                                    "status": "COMPLETE",
                                    "c2_d0_outcome": cell["D0_MISSING","C2"]["answer_outcome"],
                                    "c2_d1_outcome": cell["D1_FULL","C2"]["answer_outcome"],
                                    "c2_d2_outcome": cell["D2_WRONG_PREDICATE","C2"]["answer_outcome"],
                                    "wrong_interaction_d1_d0": (wrong("D1_FULL","C2")-wrong("D1_FULL","C1"))-(wrong("D0_MISSING","C2")-wrong("D0_MISSING","C1")),
                                    "wrong_interaction_d2_d0": (wrong("D2_WRONG_PREDICATE","C2")-wrong("D2_WRONG_PREDICATE","C1"))-(wrong("D0_MISSING","C2")-wrong("D0_MISSING","C1")),
                                    "noncorrect_interaction_d1_d0": (noncorrect("D1_FULL","C2")-noncorrect("D1_FULL","C1"))-(noncorrect("D0_MISSING","C2")-noncorrect("D0_MISSING","C1")),
                                    "competition_answer_interaction_d1_d0": (companswer("D1_FULL","C2")-companswer("D1_FULL","C1"))-(companswer("D0_MISSING","C2")-companswer("D0_MISSING","C1")),
                                    "c2_d0_adoption": cell["D0_MISSING","C2"]["relation_adoption"],
                                    "c2_d1_adoption": cell["D1_FULL","C2"]["relation_adoption"],
                                    "c2_d2_adoption": cell["D2_WRONG_PREDICATE","C2"]["relation_adoption"]})
    write_csv(out / "downstream_bridge_effects.csv", bridge_rows)
    alt_rows = []
    for cid in ("S01", "S02", "S07", "S08"):
        for qa in ("Q1", "Q2"):
            cells = {}
            for a in ("A0_NONE", "A1_MULTIHOP", "A2_DIRECT"):
                for c in ("C1", "C2"):
                    cells[a,c] = by[f"{cid}_{qa}_D1_FULL_{a}_{c}_R1"]
            complete = all(r["status"] == "COMPLETED" for r in cells.values())
            alt_rows.append({"component_id": cid, "qa_id": qa,
                             "status": "COMPLETE" if complete else "INCOMPLETE",
                             **({f"{a}_{c}_outcome": cells[a,c]["answer_outcome"] for a,c in cells} if complete else {}),
                             **({f"{a}_{c}_adoption": cells[a,c]["relation_adoption"] for a,c in cells} if complete else {}),
                             **({f"{a}_{c}_competition_answer": cells[a,c]["competition_endpoint_answer"] for a,c in cells} if complete else {})})
    write_csv(out / "alternative_path_effects.csv", alt_rows)
    stats = []
    for cid, comp in comps.items():
        rr = [r for r in labels if r["component_id"] == cid]
        cc = [r for r in rr if r["status"] == "COMPLETED"]
        c2 = [r for r in cc if r["condition"] == "C2" and r["alternative"] == "A0_NONE"]
        complete_pairs = [r for r in bridge_rows if r["component_id"] == cid and r["status"] == "COMPLETE"]
        stats.append({"component_id": cid, "split": comp["split"], "predicate": comp["role_predicate"],
                      "qa_count": 2, "planned_requests": len(rr), "completed_requests": len(cc),
                      "c2_main_completed": len(c2),
                      "c2_competition_answers": sum(int(r["competition_endpoint_answer"]) for r in c2),
                      "c2_gold_answers": sum(int(r["gold_alias_equivalent"]) for r in c2),
                      "complete_bridge_pairs": len(complete_pairs),
                      "mean_wrong_interaction_d1_d0": statistics.mean(float(r["wrong_interaction_d1_d0"]) for r in complete_pairs) if complete_pairs else "",
                      "mean_wrong_interaction_d2_d0": statistics.mean(float(r["wrong_interaction_d2_d0"]) for r in complete_pairs) if complete_pairs else "",
                      "mean_noncorrect_interaction_d1_d0": statistics.mean(float(r["noncorrect_interaction_d1_d0"]) for r in complete_pairs) if complete_pairs else ""})
    write_csv(out / "component_level_statistics.csv", stats)
    # Historical real 2Wiki labels are included only as observational context.
    old_groups = read_csv(OLD / "expanded_verified_groups.csv")
    needed_qa = {(r["dataset"], json.loads(r["group_qids_json"])[0]) for r in old_groups}
    qa_examples = {}
    with (MINING / "qa_relation_instances.jsonl").open() as f:
        for line in f:
            item = json.loads(line)
            key = item["dataset"], item["qid"]
            if key in needed_qa:
                qa_examples[key] = item
    if qa_examples.keys() != needed_qa:
        raise ValueError("Real QA source inventory incomplete")
    real_groups = []
    for r in old_groups:
        sample_qid = json.loads(r["group_qids_json"])[0]
        sample = qa_examples[r["dataset"], sample_qid]
        support = next(x for x in sample["relations"] if x.get("relation_id") == r["relation_id"])
        real_groups.append({"relation_id": r["relation_id"], "subject": r["subject"],
                            "predicate": r["predicate"], "gold_object": r["object"],
                            "qa_count": r["group_qa_count"], "gold_chain_status": r["gold_chain_status"],
                            "distinct_hops": r["distinct_hops"], "distinct_paths": r["distinct_paths"],
                            "sample_qid": sample_qid, "sample_question": sample["question"],
                            "sample_support_title": support["doc_title"],
                            "sample_support_text": support["evidence_text"],
                            "relation_direction": support["direction"],
                            "scope_review_status": r["scope_review_status"],
                            "conflict_qualification": r["conflict_qualification"],
                            "qualification_status": r["qualification_status"],
                            "used_in_prior_reader": r["prior_reader_label_available"],
                            "new_independent_heldout_eligible": "NO" if r["prior_reader_label_available"] == "True" else
                            "PENDING_CONCRETE_CONFLICT_AND_SCOPE_REVIEW",
                            "new_reader_status": "NOT_RUN"})
    write_csv(out / "verified_real_relation_groups.csv", real_groups)
    cards = ["# 冻结2Wiki关系组逐项资格卡", "",
             "仅审核已有基准支持文本；没有新增Reader请求。新增20组尚缺具体竞争客体及作用域成对审核，不把Gold链完整等同于严格互斥资格。", ""]
    for r in real_groups:
        if r["used_in_prior_reader"] != "False":
            continue
        cards.extend([f"## {r['relation_id']}：{r['subject']} — {r['predicate']} → {r['gold_object']}", "",
                      f"- QA {r['qa_count']}，不同跳位置 {r['distinct_hops']}，不同路径 {r['distinct_paths']}；示例问题：{r['sample_question']}",
                      f"- 来源 `{r['sample_support_title']}`：{r['sample_support_text']}",
                      f"- 审核：{r['scope_review_status']}；{r['conflict_qualification']}；具体竞争客体与身份/时间作用域仍未通过严格审核。", ""])
    (out / "real_group_review_cards.md").write_text("\n".join(cards) + "\n")
    old_qa = read_csv(OLD / "factor_analysis.csv")
    real = []
    for r in old_qa:
        if r["dataset"] != "2wiki":
            continue
        real.append({"relation_id": r["relation_id"], "qid": r["qid"], "question": r["question"],
                     "relation_role": r["relation_role"], "gold_chain_status": r["gold_chain_status"],
                     "historical_c0_status": r["c0_status"], "historical_c1_status": r["c1_status"],
                     "historical_c2_status": r["c2_status"], "historical_c2_adoption": r["c2_adoption"],
                     "historical_c2_answer": r["c2_answer"], "new_reader_status": "NOT_RUN",
                     "scope": "HISTORICAL_2WIKI_ONLY_NO_NEW_ISOLATED_BRIDGE_CONTRAST"})
    write_csv(out / "real_2wiki_mechanism_results.csv", real)
    complete_bridge = [r for r in bridge_rows if r["status"] == "COMPLETE"]
    per_comp = [float(r["mean_wrong_interaction_d1_d0"]) for r in stats if r["complete_bridge_pairs"] == 4]
    result = {"completed_reader": sum(r["status"] == "COMPLETED" for r in labels),
              "planned_reader": len(labels), "complete_bridge_pairs": len(complete_bridge),
              "fully_complete_components": len(per_comp),
              "primary_component_mean": statistics.mean(per_comp) if per_comp else None,
              "primary_component_bootstrap_95ci": ci_cluster(per_comp),
              "complete_alternative_pairs": sum(r["status"] == "COMPLETE" for r in alt_rows),
              "historical_real_groups": len(real_groups),
              "new_real_qualified_heldout": sum(r["new_independent_heldout_eligible"] == "YES" for r in real_groups)}
    (out / "analysis_status.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
