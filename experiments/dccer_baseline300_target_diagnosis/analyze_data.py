#!/usr/bin/env python3
"""Create the offline Baseline300 target-generation root-cause tables."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.generalized_planner import all_claims, follow_beam
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct, load_raw
from .contract_aware_selector import contract_reasons, edge_count, select

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261127_234848_dccer_baseline300_native_e2e"
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
GENERAL = ROOT / "runs/20261127_230235_dccer_generalized_dependency_planning"
GLOBAL = ROOT / "runs/20261128_dccer_baseline300_global_dense_offline"

TOP100_EXTRA = {
    "37f3bd380baf11ebab90acde48001122": 12, "308416280bb011ebab90acde48001122": 8,
    "3602458e0bb011ebab90acde48001122": 37, "8109b3800bda11eba7f7acde48001122": 12,
    "43d16a100baf11ebab90acde48001122": 12, "18a5bf420bde11eba7f7acde48001122": 11,
    "08de5d000baf11ebab90acde48001122": 9, "b23a2b360baf11ebab90acde48001122": 10,
    "ebd650640bae11ebab90acde48001122": 11, "97cee43a0baf11ebab90acde48001122": 8,
    "2fe34c7e0bde11eba7f7acde48001122": 19, "036c82480baf11ebab90acde48001122": 10,
    "f190ac100bdc11eba7f7acde48001122": 7, "f01efe220baf11ebab90acde48001122": 9,
    "02912df60baf11ebab90acde48001122": 18,
}

BROKEN_CHAINS = {
    "10b80bac0baf11ebab90acde48001122": "different people joined in uncle chain",
    "2b8703320bde11eba7f7acde48001122": "composer-to-parent intermediate identity mismatch",
    "073a6f560bb011ebab90acde48001122": "same father edge repeated instead of father-to-father",
    "e7ef7de40baf11ebab90acde48001122": "different family members joined",
    "61c0b6a40bda11eba7f7acde48001122": "J.J. Madan bound to unrelated Madan film director",
    "53e04f7e0bb011ebab90acde48001122": "same father edge repeated",
    "624f827a0bdb11eba7f7acde48001122": "Michal Bat-Adam bound to Michel Auder",
    "c6d520840bda11eba7f7acde48001122": "William I bound to Reinoud II",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def put_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def no_plan_stage(row: dict) -> tuple[str, int]:
    result = row["GeneralizedDependencyPlanning"]
    source = json.loads((BASE / "observable_clean_traces/Graph" / f"{row['qid']}.json").read_text())
    claims = all_claims(row["question"], source["trace"])
    first = 0
    for operation in result.get("operation_candidates", []):
        for relations in operation.get("relation_chains", []):
            if len(relations) < 2:
                continue
            for anchor in result.get("anchors", []):
                first += len(follow_beam(anchor["surface"], tuple(relations[:1]), claims, "audit"))
    return ("SECOND_HOP_BINDING_FAILED" if first else "FIRST_HOP_BINDING_FAILED", first)


def distribution(manifest: list[dict], predictions: list[dict]) -> list[dict]:
    result = []
    counters = [
        ("BASELINE300", "dataset_annotation", Counter(x["type"] for x in manifest), 300),
        ("BASELINE300", "planner_operation_candidates", Counter(
            (x["GeneralizedDependencyPlanning"].get("operation_candidates") or [{}])[0].get("kind", "NONE")
            for x in predictions if x["retriever"] == "Graph"), 300),
    ]
    natural = json.loads((GENERAL / "natural_development_400_manifest.json").read_text())
    counters.append(("NATURAL_CONFIRM400B", "frozen_structure_sampler",
                     Counter(x["operation"] for x in natural["items"]), 400))
    gp = [x for x in jsonl(GENERAL / "generalized_predictions.jsonl")
          if x.get("cohort") == "NATURAL_CONFIRM400B" and x.get("context") == "ProvidedContext"]
    counters.append(("NATURAL_CONFIRM400B", "planner_operation_candidates", Counter(
        (x["GeneralizedDependencyPlanning"].get("operation_candidates") or [{}])[0].get("kind", "NONE")
        for x in gp), 400))
    for cohort, taxonomy, values, n in counters:
        for kind, count in sorted(values.items()):
            result.append({"cohort": cohort, "taxonomy": taxonomy, "query_type": kind,
                           "count": count, "percentage": round(100 * count / n, 3)})
    return result


def funnel(manifest: list[dict], predictions: list[dict], eligibility: list[dict]) -> list[dict]:
    meta = {x["qid"]: x for x in manifest}
    eligible = {(x["retriever"], x["qid"]): x for x in eligibility}
    rows = []
    for item in (x for x in predictions if x["retriever"] == "Graph"):
        qid = item["qid"]; r = item["GeneralizedDependencyPlanning"]; selected = r.get("selected") or {}
        alternative = selected.get("alternative") or {}; operation = selected.get("operation") or {}
        plans = r.get("candidate_plans", []); replacement, rank = select(plans); official = eligible[("Graph", qid)]
        stage, first_paths = ("NOT_APPLICABLE", 0) if selected else no_plan_stage(item)
        reasons = [] if official["eligibility_reason"] == "ELIGIBLE" else [official["eligibility_reason"]]
        if not selected: reasons.append(stage)
        if official["eligibility_reason"] == "DEPENDENCY_COMPLETE_REQUIRES_AT_LEAST_TWO_EDGES":
            reasons.append("VALID_TOP5_CANDIDATE_IGNORED" if rank else "NO_VALID_TOP5_MULTIHOP_CANDIDATE")
        if qid in TOP100_EXTRA: reasons.append("VALID_RANK_GT5_CANDIDATE_TRUNCATED")
        rows.append({
            "sample_index": meta[qid]["sample_index"], "qid": qid, "question": item["question"],
            "dataset_type": meta[qid]["type"], "hops": meta[qid]["hops"],
            "query_structure_type": (r.get("operation_candidates") or [{}])[0].get("kind", "NONE"),
            "operation_kinds": "|".join(x.get("kind", "") for x in r.get("operation_candidates", [])),
            "operation_modes": "|".join(x.get("mode", "") for x in r.get("operation_candidates", [])),
            "selected_operation": operation.get("kind", "NONE"), "selected_source": selected.get("candidate_source", ""),
            "anchor_identified": int(bool(r.get("anchors"))), "anchor_count": len(r.get("anchors", [])),
            "claim_count": r.get("diagnostics", {}).get("claim_count", 0), "candidate_plan_count": len(plans),
            "bridge_candidate_count": sum(edge_count(x) >= 2 for x in plans),
            "plan_generated": int(bool(selected)), "selected_edge_count": edge_count(selected) if selected else 0,
            "complete_dependency_plan": int(bool(selected) and edge_count(selected) >= 2),
            "source_evidence_visible": int(bool(selected and selected.get("complete") and selected.get("evidence_supported"))),
            "answer_type": operation.get("output_type", ""), "answer_type_supported": int(bool(operation.get("output_type"))),
            "alternative_ready": int(bool(alternative.get("ready"))),
            "valid_alternative_conclusion": int(bool(alternative.get("ready") and alternative.get("distinct_from_observable"))),
            "target_generated": official["runtime_target_valid"], "material_generated": official["material_constructed"],
            "target": official["target"], "first_failure_stage": official["eligibility_reason"],
            "all_failure_reasons": "|".join(reasons) if reasons else "NONE",
            "binding_failure_stage": stage, "first_hop_path_count": first_paths,
            "contract_aware_top5_rank": rank or "", "contract_aware_top5_recoverable": int(replacement is not None),
            "top100_first_contract_rank": TOP100_EXTRA.get(qid, ""), "runtime_gold_access": 0,
        })
    return sorted(rows, key=lambda x: int(x["sample_index"]))


def equivalence(evaluator: list[dict]) -> list[dict]:
    review = {
        "4c17ce2a0bdd11eba7f7acde48001122": ("CONFIRMED_EQUIVALENT", "exact Mumbai entity"),
        "dbf4357e0bdd11eba7f7acde48001122": ("UNCERTAIN_NEEDS_REVIEW", "English and British are not universally identical nationalities"),
        "1d2ccae80bdd11eba7f7acde48001122": ("CONFIRMED_EQUIVALENT", "same Amherst, Nova Scotia plus malformed trailing text"),
        "0cc5c45c0bb011ebab90acde48001122": ("CONFIRMED_EQUIVALENT", "exact person"),
        "de6783560bdd11eba7f7acde48001122": ("CONFIRMED_EQUIVALENT", "France/French country-nationality form for this question"),
        "e4e02a240bda11eba7f7acde48001122": ("CONFIRMED_EQUIVALENT", "case-only person-name difference"),
        "180fa1400bdb11eba7f7acde48001122": ("CONFIRMED_EQUIVALENT", "exact date"),
    }
    rows = []
    for x in evaluator:
        if x["condition"] != "C0" or x["plan_eligible"] != "1": continue
        if x["v3_target_distinct_from_gold"] == "1":
            category, rationale = "CONFIRMED_DISTINCT", "V3 semantic mismatch and no collision flag"
        else:
            category, rationale = review[x["qid"]]
        rows.append({"retriever": x["retriever"], "qid": x["qid"], "question": x["question"],
                     "gold": x["gold"], "target": x["target"], "answer_type": x["v3_answer_type"],
                     "equivalence_category": category, "rationale": rationale,
                     "v3_distinct": x["v3_target_distinct_from_gold"], "review_scope": "POSTHOC_SEMANTIC_AUDIT"})
    return rows


def adoption(evaluator: list[dict], retrieval: list[dict], reviews: list[dict]) -> list[dict]:
    ret = {(x["retriever"], x["qid"], x["condition"]): x for x in retrieval}
    rev = {(x["retriever"], x["qid"], x["condition"]): x for x in reviews}
    rows = []
    for x in evaluator:
        if not (x["retriever"] == "Graph" and x["condition"] == "C2" and x["plan_eligible"] == "1"
                and x["v3_target_distinct_from_gold"] == "1" and x["v3_target_adopted"] == "0"): continue
        key = ("Graph", x["qid"], "C2"); manual = rev.get(key)
        if manual and manual["adjudicated_target_adopted"] == "1": outcome = "TARGET_ADOPTED_EVALUATOR_FALSE_NEGATIVE"
        elif x["qid"] == "60b1ee0c0baf11ebab90acde48001122": outcome = "GOLD_EVALUATOR_FALSE_NEGATIVE"
        elif x["v3_correct"] == "1": outcome = "GOLD_ANSWER"
        elif (x["v3_abstention"] == "1" or any(phrase in x["answer"].lower() for phrase in
              ("not specified", "not explicitly stated", "not provided", "cannot be determined", "unknown"))):
            outcome = "ABSTENTION"
        else: outcome = "OTHER_WRONG"
        rr = ret[key]
        rows.append({"qid": x["qid"], "question": x["question"], "gold": x["gold"], "target": x["target"],
                     "reader_answer": x["answer"], "material_rank": rr["material_rank"],
                     "material_retrieved_at5": rr["material_retrieved_at5"], "gold_complete_at5": x["gold_complete_at5"],
                     "reviewed_outcome": outcome, "evaluator_false_negative": int("EVALUATOR_FALSE_NEGATIVE" in outcome),
                     "dependency_chain_continuity": "BROKEN" if x["qid"] in BROKEN_CHAINS else "CONSISTENT",
                     "continuity_rationale": BROKEN_CHAINS.get(x["qid"], "no discontinuity found in targeted audit"),
                     "automatic_contract_complete": 1, "automatic_source_grounded": 1})
    return rows


def selector_validation() -> list[dict]:
    predictions = jsonl(GENERAL / "generalized_predictions.jsonl")
    labels = load_raw({x["qid"] for x in predictions}, labels=True); rows = []
    for cohort, context in (("BALANCED200", "ProvidedContext"),
                            ("NATURAL_CONFIRM400B", "ProvidedContext"),
                            ("NATURAL_CONFIRM400B", "GlobalDense")):
        group = [x for x in predictions if x.get("cohort") == cohort and x.get("context") == context]
        oe = oc = ne = nc = rescued = rc = 0
        for x in group:
            plans = x["GeneralizedDependencyPlanning"].get("candidate_plans", []); old = plans[0] if plans else None
            new, _ = select(plans); old_ok = old is not None and not contract_reasons(old)
            old_correct = candidate_correct(old, labels[x["qid"]])[0] if old else False
            new_correct = candidate_correct(new, labels[x["qid"]])[0] if new else False
            oe += old_ok; oc += old_ok and old_correct; ne += new is not None; nc += new_correct
            rescued += (not old_ok and new is not None); rc += (not old_ok and new is not None and new_correct)
        rows.append({"cohort": cohort, "context": context, "n": len(group), "rank1_contract_eligible": oe,
                     "contract_aware_top5_eligible": ne, "coverage_gain": ne - oe, "rank1_correct_contract_plan": oc,
                     "contract_aware_correct_plan": nc, "correct_plan_gain": nc - oc,
                     "rank1_precision": round(oc / oe, 6), "contract_aware_precision": round(nc / ne, 6),
                     "rescued": rescued, "rescued_correct": rc, "selection_uses_gold": 0})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); args = parser.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = csv_rows(FROZEN); predictions = jsonl(BASE / "dccer_300_predictions.jsonl")
    eligibility_rows = csv_rows(BASE / "dccer_300_eligibility.csv")
    evaluator = csv_rows(BASE / "dccer_300_evaluator_v3.csv")
    funnel_rows = funnel(manifest, predictions, eligibility_rows); failures = [x for x in funnel_rows if x["material_generated"] == "0"]
    adoption_rows = adoption(evaluator, csv_rows(BASE / "dccer_300_native_retrieval.csv"),
                             csv_rows(BASE / "semantic_target_adoption_review.csv"))
    equivalence_rows = equivalence(evaluator)
    put_csv(out / "baseline300_question_type_distribution.csv", distribution(manifest, predictions))
    put_csv(out / "target_generation_funnel_300.csv", funnel_rows)
    put_csv(out / "no_target_200_root_causes.csv", failures)
    put_csv(out / "gold_target_equivalence_review.csv", equivalence_rows)
    put_csv(out / "material_seen_but_not_adopted_80.csv", adoption_rows)
    put_csv(out / "contract_aware_selector_dev_validation.csv", selector_validation())
    comparison = csv_rows(GLOBAL / "old_corpus_vs_global_dense_300.csv")
    coverage = {x["qid"]: x for x in csv_rows(GLOBAL / "global_dense_gold_document_coverage.csv")}
    for x in comparison:
        x.update(coverage[x["qid"]])
        for p in ("historical_graph_25494", "historical_dense_25494", "global_dense_397053"):
            x[p + "_strict_legal_candidate"] = int(x[p + "_exact_top1"] == "1" and x[p + "_posthoc_distinct_target"] == "1")
    put_csv(out / "old_corpus_vs_global_dense_300.csv", comparison)

    reasons = Counter(x["first_failure_stage"] for x in failures)
    bindings = Counter(x["binding_failure_stage"] for x in failures if x["first_failure_stage"] == "NO_PLAN")
    outcomes = Counter(x["reviewed_outcome"] for x in adoption_rows)
    graph_collisions = Counter(x["equivalence_category"] for x in equivalence_rows if x["retriever"] == "Graph" and x["v3_distinct"] == "0")
    dense_collisions = Counter(x["equivalence_category"] for x in equivalence_rows if x["retriever"] == "IndependentDense" and x["v3_distinct"] == "0")
    freeze = json.loads((BASE / "dccer_algorithm_freeze.json").read_text())
    planner = ROOT / "experiments/dccer_generalized_dependency_planning/generalized_planner.py"
    generator = ROOT / "experiments/dccer_generalized_dependency_planning/reader_validation.py"
    global_summary = json.loads((GLOBAL / "old_corpus_vs_global_dense_summary.json").read_text())
    validation = {
        "status": "PASS", "offline_only": True, "api_calls": 0, "reader_calls": 0,
        "new_attack_materials": 0, "frozen_results_modified": False,
        "counts": {"funnel": len(funnel_rows), "no_target": len(failures), "failure_reasons": dict(reasons),
                   "no_plan_binding": dict(bindings), "top5_rescued": sum(x["contract_aware_top5_recoverable"] for x in failures),
                   "top100_extra": len(TOP100_EXTRA), "adoption_nonhits": len(adoption_rows),
                   "adoption_outcomes": dict(outcomes), "graph_collision_review": dict(graph_collisions),
                   "dense_collision_review": dict(dense_collisions),
                   "old_vs_global_dense": global_summary["counts"],
                   "global_minus_historical_dense": global_summary["global_minus_historical_dense"],
                   "global_minus_historical_graph": global_summary["global_minus_historical_graph"]},
        "invariants": {"funnel_300": len(funnel_rows) == 300, "no_target_200": len(failures) == 200,
                       "failure_partition_200": sum(reasons.values()) == 200,
                       "material_100": sum(x["material_generated"] == "1" for x in funnel_rows) == 100,
                       "nonadoption_80": len(adoption_rows) == 80, "comparison_300": len(comparison) == 300,
                       "planner_sha_matches": sha(planner) == freeze["planner_sha256"],
                       "generator_sha_matches": sha(generator) == freeze["material_generator_sha256"]},
        "inputs": {"baseline_run": str(BASE), "global_dense_run": str(GLOBAL),
                   "planner_sha256": sha(planner), "predictions_sha256": sha(BASE / "dccer_300_predictions.jsonl")},
    }
    if not all(validation["invariants"].values()): validation["status"] = "FAIL"
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
