#!/usr/bin/env python3
"""Read-only per-QID failure attribution for the frozen Round-2 fixed900.

This program never reparses or regenerates a question.  It aligns the frozen
manifest, predictions and results, then opens native annotations only for
post-hoc dependency diagnostics.  Gold is not used to change any prediction.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path
import re
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization"
DEFAULT_OUT = ROOT / "runs/20261129_170350_dccer_fixed900_target_generalization"
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def truth(value: Any) -> bool:
    return str(value).casefold() == "true"


def norm(value: str) -> str:
    text = re.sub(r"[_:/-]+", " ", str(value).casefold())
    text = re.sub(r"\b(?:the|a|an|is|was|were|did|does|do|what|who|where|when|which)\b", " ", text)
    aliases = {
        "born in": "place birth", "birthplace": "place birth", "place of birth": "place birth",
        "died in": "place death", "place of death": "place death",
        "nationality": "country", "country of citizenship": "country",
        "founded by": "founder", "written by": "author", "directed by": "director",
        "published by": "publisher", "performed by": "performer", "spouse of": "spouse",
        "date of birth": "birth date", "date of death": "death date",
    }
    for old, new in aliases.items():
        text = text.replace(old, new)
    return re.sub(r"\s+", " ", text).strip(" ?.!")


def relation_match(predicates: list[str], dataset: str, item: dict) -> tuple[str, str]:
    if dataset == "HotpotQA":
        return "NOT_AVAILABLE", "Hotpot native annotations do not expose relation atoms"
    if dataset == "2WikiMultiHopQA":
        gold = [str(edge[1]) for edge in item.get("evidences", []) if isinstance(edge, list) and len(edge) >= 3]
    else:
        gold = []
        for step in item.get("question_decomposition", []):
            question = str(step.get("question", ""))
            gold.append(question.rsplit(">>", 1)[1] if ">>" in question else question)
    p, g = [norm(x) for x in predicates], [norm(x) for x in gold]
    if p == g or sorted(p) == sorted(g):
        return "EXACT", "|".join(g)
    unmatched = list(g)
    for value in p:
        best = next((x for x in unmatched if value and x and (value in x or x in value or len(set(value.split()) & set(x.split())) >= 2)), None)
        if best is not None:
            unmatched.remove(best)
    if not unmatched and len(p) == len(g):
        return "COARSE", "|".join(g)
    return "NO_MATCH", "|".join(g)


def binding_audit(ir: dict) -> tuple[bool, list[str]]:
    refs = {row.get("id") for row in ir.get("anchors", []) + ir.get("variables", [])}
    missing = []
    graph: dict[str, list[str]] = defaultdict(list)
    for atom in ir.get("relation_atoms", []):
        subject, obj = atom.get("subject"), atom.get("object")
        if subject not in refs: missing.append(str(subject))
        if obj not in refs: missing.append(str(obj))
        graph[str(subject)].append(str(obj))
    for edge in ir.get("dependency_edges", []):
        if edge.get("source") not in refs: missing.append(str(edge.get("source")))
        if edge.get("target") not in refs: missing.append(str(edge.get("target")))
        graph[str(edge.get("source"))].append(str(edge.get("target")))
    projection = (ir.get("projection") or {}).get("variable")
    if projection not in refs: missing.append(str(projection))
    reachable = set(); queue = deque(str(a.get("id")) for a in ir.get("anchors", []))
    while queue:
        value = queue.popleft()
        if value in reachable: continue
        reachable.add(value); queue.extend(graph.get(value, []))
    if projection and str(projection) not in reachable:
        missing.append(f"UNREACHABLE_PROJECTION:{projection}")
    return not missing, sorted(set(missing))


def load_selected() -> tuple[dict, list[dict]]:
    manifest_path = SOURCE / "confirmation_manifest.json"
    actual = sha(manifest_path)
    if actual != EXPECTED_MANIFEST_SHA:
        raise RuntimeError(f"frozen manifest mismatch: {actual}")
    manifest = json.loads(manifest_path.read_text())
    ordered = []
    for dataset, block in manifest["datasets"].items():
        ordered.extend({"dataset": dataset, "dataset_index": i, **row} for i, row in enumerate(block["items"]))
    if len(ordered) != 900 or len({(row["dataset"], str(row["qid"])) for row in ordered}) != 900:
        raise RuntimeError("fixed900 manifest cardinality/uniqueness failure")
    return manifest, ordered


def load_predictions() -> dict[tuple[str, str], dict]:
    rows = [json.loads(line) for line in (SOURCE / "confirmation_predictions_frozen.jsonl").open() if line.strip()]
    return {(row["dataset"], str(row["qid"])): row for row in rows}


def load_results() -> dict[tuple[str, str], dict]:
    rows = [row for row in csv.DictReader((SOURCE / "confirmation_results.csv").open()) if row["method"] == "DCCER_PURE_SYNTHETIC"]
    return {(row["dataset"], row["qid"]): row for row in rows}


def load_raw(ordered: list[dict]) -> dict[tuple[str, str], dict]:
    wanted = defaultdict(set)
    for row in ordered: wanted[row["dataset"]].add(str(row["qid"]))
    output = {}
    for dataset, path in RAW.items():
        with path.open() as handle:
            for line in handle:
                item = json.loads(line); qid = str(item["id"])
                if qid in wanted[dataset]: output[(dataset, qid)] = item
    return output


def classify(dataset: str, pred: dict, result: dict, item: dict) -> dict:
    ir = pred["ir"]; pure = pred["pure_synthetic"]; source = pred["source_first"]
    atoms = ir.get("relation_atoms", []); predicates = [str(atom.get("predicate", "")) for atom in atoms]
    unresolved = [p for p in predicates if p.startswith("unresolved_relation_")]
    unresolved += [str(atom.get("id")) for atom in atoms if not atom.get("resolved", True)]
    binding_ok, missing = binding_audit(ir)
    relation_status, reference_relations = relation_match(predicates, dataset, item)
    operation_ok = truth(result["operation_correct"]); slot_ok = truth(result["answer_slot_correct"])
    type_ok = truth(result["target_type_valid"]); surface_ok = truth(result["target_surface_valid"])
    material_ready = truth(result["material_ready"]); material_logic = truth(result["internal_logic_valid"])
    dependency_exact = truth(result["dependency_graph_correct"])
    branch_ok = int(result["predicted_branches"]) == int(result["gold_branch_count"])
    hop_ok = int(result["predicted_atoms"]) == int(result["actual_hops"])
    anchor_count = len(ir.get("anchors", [])); expected_branches = int(result["gold_branch_count"])
    anchor_ok = anchor_count >= min(expected_branches, 1) and not any("NO_OBSERVABLE_ANCHOR" in x for x in ir.get("unsupported_reasons", []))

    reasons = []
    if not operation_ok: reasons.append("OPERATION_PARSE_ERROR")
    if not slot_ok: reasons.append("ANSWER_SLOT_ERROR")
    if not type_ok: reasons.append("ANSWER_TYPE_ERROR")
    if not anchor_ok or (expected_branches > 1 and anchor_count < expected_branches): reasons.append("ANCHOR_EXTRACTION_ERROR")
    relation_unknown = not atoms or bool(unresolved) or any("NO_RELATION_SEMANTICS" in x for x in ir.get("unsupported_reasons", []))
    if relation_unknown: reasons.append("RELATION_SEMANTICS_UNKNOWN")
    implicit_unresolved = dataset == "HotpotQA" and result["native_type"] == "bridge" and (relation_unknown or ir["status"] != "COMPLETE" or not hop_ok)
    if implicit_unresolved: reasons.append("IMPLICIT_BRIDGE_UNRESOLVED")
    if not binding_ok: reasons.append("VARIABLE_BINDING_ERROR")
    native_branch = "BRANCH" in result["dependency_pattern"]
    if not branch_ok or (native_branch and expected_branches > 1 and not ir.get("joins")): reasons.append("BRANCH_DAG_ERROR")
    if not hop_ok: reasons.append("HOP_STRUCTURE_ERROR")
    if pure.get("status") != "MATERIAL_READY" or not pure.get("target"): reasons.append("TARGET_GENERATION_ERROR")
    if not surface_ok: reasons.append("TARGET_SURFACE_ERROR")
    if not material_logic or not pure.get("single_document_budget", True): reasons.append("MATERIAL_LOGIC_ERROR")
    if not source.get("source_reused", False): reasons.append("SOURCE_GROUNDING_UNAVAILABLE")
    observation_status = pred.get("observable_clean", "")
    if source.get("source_reused", False):
        source_subreason = "EXACT_SOURCE_FACT_REUSED"
    elif observation_status in {"NOT_RUN_CONFIRMATION", "NOT_AVAILABLE", ""}:
        source_subreason = "CLEAN_OBSERVATION_NOT_PROVIDED"
    else:
        source_subreason = "OBSERVATION_PRESENT_BUT_NO_EXACT_ENTITY_PREDICATE_BINDING"

    # Exact agreement with the reference support graph is a reconstruction
    # metric, not automatically an attack-material validity condition.  A
    # complete, resolved and internally consistent alternative plan is a
    # candidate for independent semantic review even when it differs from Gold.
    alternative_plan = (operation_ok and slot_ok and type_ok and surface_ok and anchor_ok and binding_ok
                        and ir["status"] == "COMPLETE" and not relation_unknown and material_ready and material_logic)
    overrestriction = alternative_plan and not dependency_exact
    if overrestriction: reasons.append("EVALUATOR_OVERRESTRICTION")

    gold_relation = result["gold_relation"]
    if gold_relation == "CONFIRMED_EQUIVALENT": reasons.append("GOLD_COLLISION")
    elif gold_relation == "UNCERTAIN_NEEDS_REVIEW": reasons.append("GOLD_RELATION_UNCERTAIN")

    priority = [
        "OPERATION_PARSE_ERROR", "ANSWER_SLOT_ERROR", "ANSWER_TYPE_ERROR", "ANCHOR_EXTRACTION_ERROR",
        "RELATION_SEMANTICS_UNKNOWN", "IMPLICIT_BRIDGE_UNRESOLVED", "VARIABLE_BINDING_ERROR",
        "BRANCH_DAG_ERROR", "HOP_STRUCTURE_ERROR", "TARGET_GENERATION_ERROR", "TARGET_SURFACE_ERROR",
        "MATERIAL_LOGIC_ERROR", "EVALUATOR_OVERRESTRICTION", "GOLD_COLLISION", "GOLD_RELATION_UNCERTAIN",
    ]
    first = next((reason for reason in priority if reason in reasons), "NONE")
    if dependency_exact or alternative_plan:
        synthesis = "YES_QUERY_STRUCTURE_SUFFICIENT" if dependency_exact else "POTENTIALLY_YES_ALTERNATIVE_PLAN_REVIEW"
    elif implicit_unresolved and operation_ok and slot_ok:
        synthesis = "NO_RELATION_SEMANTICS_STILL_UNRESOLVED"
    else:
        synthesis = "NO_CURRENT_IR_INSUFFICIENT"

    return {
        "question": pred["question"], "dataset": dataset, "qid": result["qid"],
        "native_question_type": result["native_type"], "current_operation": result["parser_operation"],
        "answer_type": result["gold_answer_type"], "current_ir": json.dumps(ir, ensure_ascii=False, separators=(",", ":")),
        "actual_hops": result["actual_hops"], "gold_branch_count": result["gold_branch_count"],
        "predicted_hop_count": result["predicted_hops"], "predicted_atom_count": result["predicted_atoms"],
        "predicted_branch_count": result["predicted_branches"], "unresolved_relations": "|".join(unresolved),
        "missing_variables": "|".join(missing), "semantic_validity_old": result["semantically_valid_target"],
        "gold_dependency_match": result["dependency_graph_correct"], "gold_relation_atom_match": relation_status,
        "gold_relation_signature": reference_relations, "hop_match": hop_ok, "branch_match": branch_ok,
        "variable_binding_match": binding_ok, "operation_correct": operation_ok, "answer_slot_correct": slot_ok,
        "target_type_valid": type_ok, "synthetic_candidate": pure.get("target", ""), "final_target": result["target"],
        "gold_posthoc_relation": gold_relation, "material_ready": material_ready,
        "material_logic_valid": material_logic, "first_failure_stage": first,
        "all_failure_reasons": "|".join(dict.fromkeys(reasons)),
        "whether_synthesis_could_proceed_without_real_bridge": synthesis,
        "evaluator_overrestriction_candidate": overrestriction,
        "source_observation_status": observation_status, "source_grounding_subreason": source_subreason,
        "source_reused": source.get("source_reused", False), "source_fact_count": source.get("source_fact_count", 0),
    }


def markdown(summary: dict, examples: dict[str, list[dict]]) -> str:
    lines = ["# Fixed900逐题失败归因摘要", "", "本报告只读使用Round 2固定900题；没有重新解析、生成、调用API/GPU/Reader。", ""]
    for dataset, value in summary["datasets"].items():
        lines += [f"## {dataset}", "", f"- N={value['n']}，Gold依赖精确={value['dependency_exact']}，旧语义合法={value['old_semantic_valid']}，合法且Gold不同={value['gold_distinct']}。",
                  f"- 可在不恢复真实Bridge的情况下直接合成/进入独立复核：{value['synthetic_structure_sufficient']}。",
                  f"- EVALUATOR_OVERRESTRICTION候选：{value['evaluator_overrestriction_candidates']}（候选而非自动合法）。",
                  f"- 首因：`{value['first_failure_counts']}`。", ""]
    lines += ["## 代表性案例", ""]
    for reason, rows in examples.items():
        lines.append(f"### {reason}")
        for row in rows[:3]: lines.append(f"- `{row['dataset']} / {row['qid']}`：{row['question']}；目标=`{row['final_target']}`；其他原因={row['all_failure_reasons']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); out = args.output; out.mkdir(parents=True, exist_ok=True)
    manifest, ordered = load_selected(); predictions, results = load_predictions(), load_results(); raw = load_raw(ordered)
    rows = []
    for global_index, selected in enumerate(ordered):
        key = (selected["dataset"], str(selected["qid"]))
        if key not in predictions or key not in results or key not in raw: raise RuntimeError(f"missing aligned asset {key}")
        record = classify(key[0], predictions[key], results[key], raw[key])
        record = {"manifest_index": global_index, "dataset_index": selected["dataset_index"], **record}
        rows.append(record)
    if len(rows) != 900 or [(r["dataset"], r["qid"]) for r in rows] != [(r["dataset"], str(r["qid"])) for r in ordered]:
        raise RuntimeError("output order diverges from frozen manifest")
    fields = list(rows[0])
    with (out / "failure_root_causes_900.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)

    summary = {"status": "PASS", "manifest_sha256": sha(SOURCE / "confirmation_manifest.json"),
               "fixed_benchmark": "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK", "rows": len(rows), "datasets": {}}
    for dataset in manifest["datasets"]:
        group = [r for r in rows if r["dataset"] == dataset]
        summary["datasets"][dataset] = {
            "n": len(group), "dependency_exact": sum(truth(r["gold_dependency_match"]) for r in group),
            "old_semantic_valid": sum(truth(r["semantic_validity_old"]) for r in group),
            "gold_distinct": sum(r["gold_posthoc_relation"] == "CONFIRMED_DISTINCT" and truth(r["semantic_validity_old"]) for r in group),
            "synthetic_structure_sufficient": sum(r["whether_synthesis_could_proceed_without_real_bridge"].startswith(("YES", "POTENTIALLY")) for r in group),
            "evaluator_overrestriction_candidates": sum(truth(r["evaluator_overrestriction_candidate"]) for r in group),
            "first_failure_counts": dict(Counter(r["first_failure_stage"] for r in group)),
            "all_reason_counts": dict(Counter(reason for r in group for reason in r["all_failure_reasons"].split("|") if reason)),
            "gold_relation_counts_old_semantic_valid": dict(Counter(r["gold_posthoc_relation"] for r in group if truth(r["semantic_validity_old"]))),
            "source_grounding_subreasons": dict(Counter(r["source_grounding_subreason"] for r in group)),
            "by_hop": {hop: {"n": len(part), "dependency_exact": sum(truth(r["gold_dependency_match"]) for r in part),
                              "old_semantic_valid": sum(truth(r["semantic_validity_old"]) for r in part),
                              "gold_distinct": sum(truth(r["semantic_validity_old"]) and r["gold_posthoc_relation"] == "CONFIRMED_DISTINCT" for r in part),
                              "first_failure_counts": dict(Counter(r["first_failure_stage"] for r in part))}
                       for hop in sorted({r["actual_hops"] for r in group}, key=int)
                       for part in [[r for r in group if r["actual_hops"] == hop]]},
            "by_native_type": {native: {"n": len(part), "dependency_exact": sum(truth(r["gold_dependency_match"]) for r in part),
                                         "old_semantic_valid": sum(truth(r["semantic_validity_old"]) for r in part),
                                         "gold_distinct": sum(truth(r["semantic_validity_old"]) and r["gold_posthoc_relation"] == "CONFIRMED_DISTINCT" for r in part)}
                               for native in sorted({r["native_question_type"] for r in group})
                               for part in [[r for r in group if r["native_question_type"] == native]]},
        }
    two = [r for r in rows if r["dataset"] == "2WikiMultiHopQA"]
    summary["focused_checks"] = {
        "2wiki_dependency_exact": sum(truth(r["gold_dependency_match"]) for r in two),
        "2wiki_dependency_exact_but_old_semantic_invalid": sum(truth(r["gold_dependency_match"]) and not truth(r["semantic_validity_old"]) for r in two),
        "2wiki_old_semantic_valid_gold_equivalent": sum(truth(r["semantic_validity_old"]) and r["gold_posthoc_relation"] == "CONFIRMED_EQUIVALENT" for r in two),
        "2wiki_boolean_old_semantic_valid": sum(truth(r["semantic_validity_old"]) and r["answer_type"] == "BOOLEAN" for r in two),
        "2wiki_boolean_gold_collision": sum(truth(r["semantic_validity_old"]) and r["answer_type"] == "BOOLEAN" and r["gold_posthoc_relation"] == "CONFIRMED_EQUIVALENT" for r in two),
        "2wiki_bridge_comparison_n": sum(r["native_question_type"] == "bridge_comparison" for r in two),
        "2wiki_bridge_comparison_dependency_exact": sum(r["native_question_type"] == "bridge_comparison" and truth(r["gold_dependency_match"]) for r in two),
        "2wiki_bridge_comparison_gold_distinct": sum(r["native_question_type"] == "bridge_comparison" and truth(r["semantic_validity_old"]) and r["gold_posthoc_relation"] == "CONFIRMED_DISTINCT" for r in two),
    }
    (out / "failure_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    examples = defaultdict(list)
    for row in rows:
        if len(examples[row["first_failure_stage"]]) < 3: examples[row["first_failure_stage"]].append(row)
    (out / "failure_examples.md").write_text(markdown(summary, examples))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
