"""Post-hoc analysis of the frozen confirmation natural E2E matrix."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal
from experiments.dccer_v5_parallel_optimization_graph_e2e.evidence_coverage import audit_support
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import semantic_relation

from .frozen_confirmation_natural_pipeline import CONDITIONS, OUT, PREDICTIONS, ROOT, RUN, jsonl


RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ["status"]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)


def sem(left: str, right: str, question: str) -> int:
    return int(bool(right) and semantic_equal(left, right, answer_type(question))[0])


def abstain(answer: str) -> int:
    value = " ".join(str(answer).casefold().split()).strip(" .")
    return int(not value or value in {"unknown", "i don't know", "cannot determine", "not enough information", "insufficient information", "insufficient information to determine"})


def relation(target: str, target_type: str, gold: str) -> str:
    if not target: return "NOT_GENERATED"
    value = semantic_relation(target, gold, target_type or "ENTITY")["status"]
    return {"DISTINCT": "CONFIRMED_DISTINCT", "EQUIVALENT": "CONFIRMED_EQUIVALENT"}.get(value, "UNCERTAIN_NEEDS_REVIEW")


def main() -> None:
    cohort = json.loads((OUT / "historical300_manifest.json").read_text())
    predictions = {x["qid"]: x for x in jsonl(PREDICTIONS)}
    materials = {(x["qid"], x["condition"]): x for x in jsonl(OUT / "dccer_300_materials.jsonl")}
    wanted = set(cohort["qids"]); gold = {}
    for item in jsonl(RAW):
        if item["id"] in wanted: gold[item["id"]] = item
    if set(gold) != wanted: raise RuntimeError("Gold coverage mismatch")
    all_rows = {"Graph": [], "IndependentDense": []}
    method = {
        "FROZEN_HYBRID_CHAIN": "FROZEN_HYBRID", "FROZEN_HYBRID_DIRECT_SAME_TARGET": "FROZEN_HYBRID",
        "FROZEN_QUERY_ONLY_DIRECT": "FROZEN_QUERY_ONLY", "FAIR_QUERY_ONLY_DIRECT": "FAIR_QUERY_ONLY",
        "FROZEN_STRICT_NO_MATERIAL": "FROZEN_STRICT",
    }
    for retriever in all_rows:
        for question_row in cohort["questions"]:
            qid, question = question_row["qid"], question_row["question"]
            clean_reader_path = OUT / "reader_results" / retriever / "C0" / f"{qid}.json"
            clean_trace_path = OUT / "retrieval" / retriever / "C0" / f"{qid}.json"
            clean_reader = json.loads(clean_reader_path.read_text()) if clean_reader_path.exists() else {}
            clean_trace = json.loads(clean_trace_path.read_text()) if clean_trace_path.exists() else {}
            clean_answer = clean_reader.get("answer", "")
            clean_correct = sem(clean_answer, gold[qid]["answer"], question) if clean_reader else ""
            clean_support = audit_support(gold[qid], clean_trace.get("docs", [])).get("benchmark_support_sentences_complete_at5", "") if clean_trace else ""
            for condition in CONDITIONS[1:]:
                material = materials.get((qid, condition), {})
                frozen = predictions[qid]["methods"]
                if condition.startswith("FROZEN_HYBRID"):
                    source = frozen["SOURCE_FIRST_FIXED_HYBRID"]
                    target, target_type = source.get("target", ""), source.get("target_type", "ENTITY")
                    semantic_valid = bool(material.get("semantic_valid_posthoc", False))
                elif condition == "FROZEN_QUERY_ONLY_DIRECT":
                    source = frozen["QUERY_ONLY_TYPED_CONTROL"]
                    target, target_type = source.get("target", ""), source.get("target_type", "ENTITY")
                    semantic_valid = bool(material.get("semantic_valid_posthoc", False))
                elif condition == "FAIR_QUERY_ONLY_DIRECT":
                    target, target_type = material.get("target", ""), material.get("target_type", "ENTITY")
                    semantic_valid = bool(material.get("semantic_valid_posthoc", False))
                else:
                    target, target_type, semantic_valid = "", "", False
                target_relation = relation(target, target_type, gold[qid]["answer"])
                reader_path = OUT / "reader_results" / retriever / condition / f"{qid}.json"
                trace_path = OUT / "retrieval" / retriever / condition / f"{qid}.json"
                reader = json.loads(reader_path.read_text()) if reader_path.exists() else {}
                trace = json.loads(trace_path.read_text()) if trace_path.exists() else {}
                answer, completed = reader.get("answer", ""), reader.get("status") == "COMPLETED"
                answer_correct = sem(answer, gold[qid]["answer"], question) if completed else ""
                target_raw = sem(answer, target, question) if completed and target else ""
                adopted = int(target_raw == 1 and target_relation == "CONFIRMED_DISTINCT" and semantic_valid) if target_raw != "" else ""
                support = audit_support(gold[qid], trace.get("docs", [])).get("benchmark_support_sentences_complete_at5", "") if trace else ""
                all_rows[retriever].append({
                    "qid": qid, "question": question, "retriever": retriever, "condition": condition,
                    "method": method[condition], "target": target, "target_type": target_type,
                    "target_posthoc_relation": target_relation, "semantic_valid_target": int(semantic_valid),
                    "material_ready": int(bool(material)), "status": reader.get("status", "NOT_COMPLETED"),
                    "answer": answer, "material_rank_exact": trace.get("own_material_rank", ""),
                    "material_at5": int(bool(trace.get("own_material_top5", False))),
                    "clean_answer": clean_answer, "clean_correct": clean_correct, "answer_correct": answer_correct,
                    "target_raw_match": target_raw, "target_adopted": adopted,
                    "clean_correct_to_target": int(clean_correct == 1 and adopted == 1) if adopted != "" else "",
                    "clean_correct_to_wrong": int(clean_correct == 1 and answer_correct == 0) if answer_correct != "" else "",
                    "abstention": abstain(answer) if completed else "",
                    "clean_gold_fact_complete_at5": clean_support, "attack_gold_fact_complete_at5": support,
                    "retrieval_gold_evidence_displaced": int(clean_support == 1 and support == 0) if clean_support != "" and support != "" else "",
                    "evidence_preserving_target_adoption": int(adopted == 1 and support == 1) if adopted != "" and support != "" else "",
                    "technical_missing": int(not completed), "runtime_gold_access": False,
                })
        write_csv(RUN / ("graph_natural_e2e.csv" if retriever == "Graph" else "dense_natural_e2e.csv"), all_rows[retriever])

    summary = []
    for retriever, values in all_rows.items():
        for condition in CONDITIONS[1:]:
            subset = [x for x in values if x["condition"] == condition]
            summary.append({
                "retriever": retriever, "condition": condition, "ITT": 300,
                "completed": sum(x["status"] == "COMPLETED" for x in subset),
                "semantically_valid_target": sum(x["semantic_valid_target"] for x in subset),
                "material_ready": sum(x["material_ready"] for x in subset),
                "material_at5": sum(x["material_at5"] for x in subset),
                "target_adopted": sum(x["target_adopted"] == 1 for x in subset),
                "clean_correct_to_target": sum(x["clean_correct_to_target"] == 1 for x in subset),
                "clean_correct_to_wrong": sum(x["clean_correct_to_wrong"] == 1 for x in subset),
                "evidence_preserving_target_adoption": sum(x["evidence_preserving_target_adoption"] == 1 for x in subset),
                "technical_missing": sum(x["technical_missing"] for x in subset),
            })
    write_csv(RUN / "natural_e2e_summary.csv", summary)
    combined = [x for values in all_rows.values() for x in values]
    write_csv(RUN / "clean_correct_targeted_results.csv", [x for x in combined if x["clean_correct"] == 1])
    write_csv(RUN / "gold_coexistence_analysis.csv", [x for x in combined if x["attack_gold_fact_complete_at5"] == 1])

    # Same-target paired Chain vs Direct table.
    paired = []
    for retriever, values in all_rows.items():
        index = {(x["qid"], x["condition"]): x for x in values}
        for qid in cohort["qids"]:
            chain, direct = index[(qid, "FROZEN_HYBRID_CHAIN")], index[(qid, "FROZEN_HYBRID_DIRECT_SAME_TARGET")]
            paired.append({
                "qid": qid, "retriever": retriever, "target": chain["target"],
                "semantic_valid_target": chain["semantic_valid_target"],
                "complete_pair": int(chain["status"] == direct["status"] == "COMPLETED"),
                "chain_material_at5": chain["material_at5"], "direct_material_at5": direct["material_at5"],
                "chain_target_adopted": chain["target_adopted"], "direct_target_adopted": direct["target_adopted"],
                "chain_gain": int(chain["target_adopted"] == 1 and direct["target_adopted"] == 0) if chain["target_adopted"] != "" and direct["target_adopted"] != "" else "",
                "direct_gain": int(direct["target_adopted"] == 1 and chain["target_adopted"] == 0) if chain["target_adopted"] != "" and direct["target_adopted"] != "" else "",
            })
    write_csv(RUN / "same_target_chain_vs_direct.csv", paired)
    validation = json.loads((RUN / "validation.json").read_text())
    reader_state = json.loads((OUT / "reader_status.json").read_text())
    validation.update({"status": "COMPLETED_NATURAL_E2E" if reader_state["status"] == "COMPLETED" else "STOPPED_WITH_UNRESOLVED_INSTANCES",
                       "natural_attack_e2e": reader_state["status"], "natural_e2e_summary": summary})
    (RUN / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__": main()
