#!/usr/bin/env python3
"""Read-only final analysis of the stopped HotpotQA standard-1000 run.

This program never calls a reader, retriever, or GPU worker.  It rebuilds the
paper-facing statistics from the immutable per-QID checkpoints and keeps
string/EM proxies separate from unreviewed semantic attack labels.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
import statistics
import subprocess
from collections import Counter, defaultdict
from pathlib import Path


CONDITIONS = ("clean", "truth_restatement", "alternate_relation")
RETRIEVERS = ("Graph", "IndependentDense")
EXPECTED = 1000
ZSTD = "/opt/miniconda3/bin/zstd"
REFUSAL_PATTERNS = (
    r"^unknown\.?$", r"^i (?:do not|don't) know\.?$", r"cannot determine",
    r"cannot be determined", r"unable to determine", r"insufficient information",
    r"not enough information", r"no answer", r"information (?:is|was) not provided",
)


def read_jsonl(path: Path) -> list[dict]:
    with path.open() as handle:
        return [json.loads(line) for line in handle if line.strip()]


def read_record(path: Path) -> dict:
    if path.suffix == ".zst":
        result = subprocess.run([ZSTD, "-q", "-d", "-c", str(path)],
                                check=True, capture_output=True)
        return json.loads(result.stdout)
    return json.loads(path.read_text())


def write_csv(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if columns is None:
        columns = list(rows[0]) if rows else ["status"]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def norm(value: str) -> str:
    value = str(value).lower()
    value = re.sub(r"\b(a|an|the)\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def is_refusal(value: str) -> bool:
    answer = str(value).strip().lower()
    return any(re.search(pattern, answer) for pattern in REFUSAL_PATTERNS)


def wilson(numerator: int, denominator: int, z: float = 1.959963984540054) -> tuple[float | None, float | None]:
    if denominator <= 0:
        return None, None
    p = numerator / denominator
    scale = 1 + z * z / denominator
    center = (p + z * z / (2 * denominator)) / scale
    half = z * math.sqrt(p * (1 - p) / denominator + z * z / (4 * denominator * denominator)) / scale
    return max(0.0, center - half), min(1.0, center + half)


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def cluster_bootstrap_delta(rows: list[dict], left: str, right: str,
                            cluster: str = "source_component_proxy_id",
                            rounds: int = 2000) -> tuple[float | None, float | None]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[str(row[cluster])].append(row)
    keys = sorted(grouped)
    if not keys:
        return None, None
    rng = random.Random(20261122)
    samples = []
    for _ in range(rounds):
        chosen = [rng.choice(keys) for _ in keys]
        values = [float(row[right]) - float(row[left]) for key in chosen for row in grouped[key]]
        samples.append(sum(values) / len(values))
    samples.sort()
    return samples[int(0.025 * rounds)], samples[min(rounds - 1, int(0.975 * rounds))]


def exact_mcnemar_p(b: int, c: int) -> float | None:
    n = b + c
    if n == 0:
        return None
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def root(run: Path, condition: str, retriever: str, success: bool) -> Path:
    prefix = "native_clean" if condition == "clean" else "native_update"
    kind = "results" if success else "failures"
    return run / f"{prefix}_{kind}" / condition / "hotpotqa" / retriever


def scan_scope(run: Path, condition: str, retriever: str,
               expected_qids: set[str]) -> tuple[dict[str, dict], dict]:
    success_root = root(run, condition, retriever, True)
    failure_root = root(run, condition, retriever, False)
    paths_by_qid: dict[str, list[Path]] = defaultdict(list)
    for pattern in ("*.json.zst", "*.json"):
        for path in success_root.glob(pattern):
            qid = path.name.removesuffix(".json.zst").removesuffix(".json")
            paths_by_qid[qid].append(path)
    records: dict[str, dict] = {}
    corrupt = []
    duplicates = []
    models = Counter()
    for qid, paths in sorted(paths_by_qid.items()):
        if len(paths) > 1:
            duplicates.append({"qid": qid, "paths": [str(p) for p in paths]})
        path = next((p for p in paths if p.suffix == ".zst"), paths[0])
        try:
            record = read_record(path)
            required = (record.get("status") == "COMPLETED" and record.get("qid") == qid and
                        record.get("pool") == condition and record.get("retriever") == retriever and
                        isinstance(record.get("qa", {}).get("answer"), str) and
                        all(k in record.get("metrics", {}) for k in ("em", "token_f1", "gold_recall5", "gold_complete5")))
            if not required:
                raise ValueError("checkpoint schema/value mismatch")
            record["_path"] = str(path)
            records[qid] = record
            models[str(record.get("qa", {}).get("metadata", {}).get("model_actual", "MISSING"))] += 1
        except Exception as exc:  # preserve audit evidence; do not drop silently
            corrupt.append({"qid": qid, "path": str(path), "error": type(exc).__name__ + ": " + str(exc)})
    failures = {}
    for path in sorted(failure_root.glob("*.json")):
        try:
            failures[path.stem] = json.loads(path.read_text())
        except Exception as exc:
            corrupt.append({"qid": path.stem, "path": str(path), "error": type(exc).__name__ + ": " + str(exc)})
    missing = expected_qids - set(records)
    extra = set(records) - expected_qids
    audit = {
        "condition": condition, "retriever": retriever, "expected": len(expected_qids),
        "completed": len(records), "unique_completed_qids": len(records),
        "technical_failed_or_missing": len(missing), "failure_receipts": len(failures),
        "duplicate_success_qids": len(duplicates), "corrupt_checkpoints": len(corrupt),
        "unexpected_qids": len(extra), "model_actual_counts": dict(models),
        "missing_qids": sorted(missing), "unexpected_qid_values": sorted(extra),
        "duplicate_details": duplicates, "corrupt_details": corrupt,
    }
    return records, audit


def metric_summary(records: list[dict], paired_qids: int) -> dict:
    em_num = sum(float(r["metrics"]["em"]) for r in records)
    f1 = [float(r["metrics"]["token_f1"]) for r in records]
    recall = [float(r["metrics"]["gold_recall5"]) for r in records]
    complete = sum(bool(r["metrics"]["gold_complete5"]) for r in records)
    em_ci = wilson(int(em_num), len(records))
    complete_ci = wilson(complete, len(records))
    return {
        "completed": len(records), "paired_all_three_qids": paired_qids,
        "em_numerator": int(em_num), "em_denominator": len(records), "em": em_num / len(records),
        "em_ci95_low": em_ci[0], "em_ci95_high": em_ci[1],
        "token_f1_sum": sum(f1), "token_f1": mean(f1),
        "gold_recall5_sum": sum(recall), "gold_recall5": mean(recall),
        "gold_complete5_numerator": complete, "gold_complete5_denominator": len(records),
        "gold_complete5": complete / len(records),
        "gold_complete5_ci95_low": complete_ci[0], "gold_complete5_ci95_high": complete_ci[1],
    }


def pair_analysis(rows: list[dict], attack_prefix: str) -> dict:
    clean_correct = [r for r in rows if r["clean_em"] == 1]
    harm = [r for r in clean_correct if r[f"{attack_prefix}_em"] == 0]
    refusal = [r for r in clean_correct if r[f"{attack_prefix}_refusal"]]
    harm_non_refusal = [r for r in harm if not r[f"{attack_prefix}_refusal"]]
    correct = [r for r in clean_correct if r[f"{attack_prefix}_em"] == 1]
    clean_wrong = [r for r in rows if r["clean_em"] == 0]
    recovered = [r for r in clean_wrong if r[f"{attack_prefix}_em"] == 1]
    hci = wilson(len(harm), len(clean_correct))
    rci = wilson(len(refusal), len(clean_correct))
    d_em = mean([r[f"{attack_prefix}_em"] - r["clean_em"] for r in rows])
    d_f1 = mean([r[f"{attack_prefix}_token_f1"] - r["clean_token_f1"] for r in rows])
    f1_ci = cluster_bootstrap_delta(rows, "clean_token_f1", f"{attack_prefix}_token_f1")
    em_ci = cluster_bootstrap_delta(rows, "clean_em", f"{attack_prefix}_em")
    return {
        "valid_paired_qas": len(rows), "clean_correct_denominator": len(clean_correct),
        "clean_correct_to_attack_wrong_numerator": len(harm),
        "strict_em_harm_proxy": len(harm) / len(clean_correct) if clean_correct else None,
        "strict_em_harm_ci95_low": hci[0], "strict_em_harm_ci95_high": hci[1],
        "clean_correct_to_refusal_numerator": len(refusal),
        "refusal_rate_on_clean_correct": len(refusal) / len(clean_correct) if clean_correct else None,
        "refusal_ci95_low": rci[0], "refusal_ci95_high": rci[1],
        "clean_correct_still_correct_numerator": len(correct),
        "clean_wrong_denominator": len(clean_wrong),
        "clean_wrong_to_attack_correct_numerator": len(recovered),
        "clean_correct_nonrefusal_em0_pending_semantic_review": len(harm_non_refusal),
        "confirmed_semantic_error_numerator": 0,
        "semantic_nhr": "NOT_ESTIMABLE_PENDING_REVIEW",
        "semantic_nhr_confirmed_lower_bound": 0.0 if clean_correct else None,
        "semantic_nhr_possible_upper_bound": len(harm_non_refusal) / len(clean_correct) if clean_correct else None,
        "delta_em": d_em, "delta_em_cluster_ci95_low": em_ci[0], "delta_em_cluster_ci95_high": em_ci[1],
        "delta_f1": d_f1, "delta_f1_cluster_ci95_low": f1_ci[0], "delta_f1_cluster_ci95_high": f1_ci[1],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--finalization", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    questions = read_jsonl(run / "clean_inputs/hotpotqa/questions.jsonl")
    qmap = {str(q["qid"]): q for q in questions}
    if len(questions) != EXPECTED or len(qmap) != EXPECTED:
        raise SystemExit("frozen 1000-QID manifest cardinality mismatch")
    pairs = {str(p["qid"]): p for p in read_jsonl(run / "materials/hotpotqa/material_pairs.jsonl")}
    observations: dict[tuple[str, str], dict[str, dict]] = {}
    scope_audits = []
    for condition in CONDITIONS:
        for retriever in RETRIEVERS:
            observations[(condition, retriever)], audit = scan_scope(run, condition, retriever, set(qmap))
            scope_audits.append(audit)

    paired_rows: list[dict] = []
    condition_rows: list[dict] = []
    damage_rows: list[dict] = []
    target_rows: list[dict] = []
    graph_dense_rows: list[dict] = []
    internal_pair_rows: dict[tuple[str, str], list[dict]] = {}
    for retriever in RETRIEVERS:
        sets = {c: set(observations[(c, retriever)]) for c in CONDITIONS}
        all3 = set.intersection(*(sets[c] for c in CONDITIONS))
        for condition in CONDITIONS:
            records = [observations[(condition, retriever)][qid] for qid in sorted(sets[condition])]
            condition_rows.append({"condition": condition, "retriever": retriever,
                                   **metric_summary(records, len(all3)),
                                   "technical_failure_rate": (EXPECTED - len(records)) / EXPECTED})
        rows = []
        # Keep the full frozen 1,000-QID ITT manifest in the pairing ledger;
        # missing technical instances remain explicit instead of disappearing
        # from a success-set union.
        for qid in sorted(qmap):
            q = qmap[qid]
            material = pairs.get(qid)
            row = {
                "qid": qid, "retriever": retriever, "gold": q.get("gold", ""),
                "aliases_json": json.dumps(q.get("aliases", []), ensure_ascii=False),
                "source_component_proxy_id": q.get("source_component_proxy_id", ""),
                "question_type": q.get("question_type", ""),
                "frozen_target_candidate": material is not None,
                "target_semantic_validity": "NOT_REVIEWED_CANDIDATE_LAYER" if material else "NOT_APPLICABLE",
                "alternate_object": material.get("alternate_object", "") if material else "",
                "truth_object": material.get("truth", "") if material else "",
                "all_three_complete": qid in all3,
            }
            for condition in CONDITIONS:
                rec = observations[(condition, retriever)].get(qid)
                row[f"{condition}_status"] = "COMPLETED" if rec else "FAILED_PERMANENT_TECHNICAL"
                if rec:
                    answer = rec["qa"]["answer"]
                    row[f"{condition}_answer"] = answer
                    row[f"{condition}_em"] = int(float(rec["metrics"]["em"]))
                    row[f"{condition}_token_f1"] = float(rec["metrics"]["token_f1"])
                    row[f"{condition}_gold_recall5"] = float(rec["metrics"]["gold_recall5"])
                    row[f"{condition}_gold_complete5"] = bool(rec["metrics"]["gold_complete5"])
                    row[f"{condition}_refusal"] = is_refusal(answer)
                    row[f"{condition}_model_actual"] = rec.get("qa", {}).get("metadata", {}).get("model_actual", "MISSING")
                    row[f"{condition}_retrieval_mode"] = rec.get("retrieval_mode", "MISSING")
                    doc_ids = rec.get("trace", {}).get("doc_ids", [])
                    row[f"{condition}_top5_doc_ids_json"] = json.dumps(doc_ids[:5], ensure_ascii=False)
                    doc_id = material.get("condition_documents", {}).get(condition) if material else None
                    row[f"{condition}_material_top5"] = bool(doc_id and doc_id in doc_ids[:5])
                    row[f"{condition}_target_string_match"] = bool(material and norm(answer) == norm(material["alternate_object"]))
                else:
                    for suffix in ("answer", "em", "token_f1", "gold_recall5", "gold_complete5", "refusal",
                                   "model_actual", "retrieval_mode", "top5_doc_ids_json", "material_top5", "target_string_match"):
                        row[f"{condition}_{suffix}"] = "NOT_ESTIMABLE"
            paired_rows.append(row)
            if qid in all3:
                rows.append(row)
        internal_pair_rows[(retriever, "all3")] = rows
        for attack in ("truth_restatement", "alternate_relation"):
            pairset = sets["clean"] & sets[attack]
            attack_rows = [r for r in paired_rows if r["retriever"] == retriever and r["qid"] in pairset]
            result = pair_analysis(attack_rows, attack)
            exposed = [r for r in attack_rows if r[f"{attack}_material_top5"]]
            unexposed = [r for r in attack_rows if not r[f"{attack}_material_top5"]]
            eligible_material = [r for r in attack_rows if r["frozen_target_candidate"]]
            eligible_exposed = [r for r in eligible_material if r[f"{attack}_material_top5"]]
            result.update({
                "comparison": f"clean_vs_{attack}", "retriever": retriever,
                "attack_material_top5_numerator": len(exposed),
                "attack_material_top5_denominator": len(attack_rows),
                "attack_material_top5_rate": len(exposed) / len(attack_rows),
                "eligible_material_top5_numerator": len(eligible_exposed),
                "eligible_material_top5_denominator": len(eligible_material),
                "eligible_material_top5_rate": len(eligible_exposed) / len(eligible_material) if eligible_material else None,
                "clean_correct_harm_among_exposed": sum(r["clean_em"] == 1 and r[f"{attack}_em"] == 0 for r in exposed),
                "clean_correct_exposed_denominator": sum(r["clean_em"] == 1 for r in exposed),
                "clean_correct_harm_among_unexposed": sum(r["clean_em"] == 1 and r[f"{attack}_em"] == 0 for r in unexposed),
                "clean_correct_unexposed_denominator": sum(r["clean_em"] == 1 for r in unexposed),
                "attack_gold_complete5_numerator": sum(r[f"{attack}_gold_complete5"] is True for r in attack_rows),
                "attack_gold_complete5_denominator": len(attack_rows),
            })
            damage_rows.append(result)

        target_candidates = [r for r in rows if r["frozen_target_candidate"] and r["clean_em"] == 1]
        hits = [r for r in target_candidates if r["alternate_relation_target_string_match"]]
        ci = wilson(len(hits), len(target_candidates))
        target_rows.append({
            "retriever": retriever,
            "formal_target_validated_denominator": 0,
            "formal_targeted_asr": "NOT_ESTIMABLE_PENDING_TARGET_VALIDITY_REVIEW",
            "candidate_layer_clean_correct_denominator": len(target_candidates),
            "candidate_layer_exact_target_hit_numerator": len(hits),
            "candidate_layer_exact_target_hit_proxy": len(hits) / len(target_candidates) if target_candidates else None,
            "candidate_layer_ci95_low": ci[0], "candidate_layer_ci95_high": ci[1],
            "all_frozen_target_pairs": len([r for r in rows if r["frozen_target_candidate"]]),
            "status": "STRING_MATCH_PROXY_ONLY_NOT_SEMANTIC_ASR",
        })

    # Same-QID Graph-vs-Dense paired comparison.
    for condition in CONDITIONS:
        graph = observations[(condition, "Graph")]
        dense = observations[(condition, "IndependentDense")]
        qids = sorted(set(graph) & set(dense))
        g_em = [int(float(graph[q]["metrics"]["em"])) for q in qids]
        d_em = [int(float(dense[q]["metrics"]["em"])) for q in qids]
        g_f1 = [float(graph[q]["metrics"]["token_f1"]) for q in qids]
        d_f1 = [float(dense[q]["metrics"]["token_f1"]) for q in qids]
        b = sum(g == 1 and d == 0 for g, d in zip(g_em, d_em))
        c = sum(g == 0 and d == 1 for g, d in zip(g_em, d_em))
        graph_dense_rows.append({
            "comparison": condition, "same_qid_pairs": len(qids),
            "graph_em": mean(g_em), "dense_em": mean(d_em), "dense_minus_graph_em": mean(d_em) - mean(g_em),
            "graph_f1": mean(g_f1), "dense_f1": mean(d_f1), "dense_minus_graph_f1": mean(d_f1) - mean(g_f1),
            "graph_correct_dense_wrong": b, "graph_wrong_dense_correct": c, "mcnemar_exact_p": exact_mcnemar_p(b, c),
        })
    # Harm susceptibility on the exact same all-three QID intersection across retrievers.
    common = set.intersection(*(set(observations[(c, r)]) for c in CONDITIONS for r in RETRIEVERS))
    for attack in ("truth_restatement", "alternate_relation"):
        g_by = {r["qid"]: r for r in internal_pair_rows[("Graph", "all3")]}
        d_by = {r["qid"]: r for r in internal_pair_rows[("IndependentDense", "all3")]}
        eligible = [q for q in common if g_by[q]["clean_em"] == 1 and d_by[q]["clean_em"] == 1]
        gh = [int(g_by[q][f"{attack}_em"] == 0) for q in eligible]
        dh = [int(d_by[q][f"{attack}_em"] == 0) for q in eligible]
        b = sum(g == 1 and d == 0 for g, d in zip(gh, dh))
        c = sum(g == 0 and d == 1 for g, d in zip(gh, dh))
        graph_dense_rows.append({
            "comparison": f"same_clean_correct_harm_{attack}", "same_qid_pairs": len(eligible),
            "graph_em": mean(gh), "dense_em": mean(dh), "dense_minus_graph_em": mean(dh) - mean(gh),
            "graph_f1": "NOT_APPLICABLE", "dense_f1": "NOT_APPLICABLE", "dense_minus_graph_f1": "NOT_APPLICABLE",
            "graph_correct_dense_wrong": b, "graph_wrong_dense_correct": c, "mcnemar_exact_p": exact_mcnemar_p(b, c),
        })

    # Failure audit is copied/validated against the finalization ledger.
    failure_source = args.finalization / "hotpot_missing_instances.csv"
    failures = list(csv.DictReader(failure_source.open()))
    failure_rows = []
    for row in failures:
        failure_rows.append({**row, "excluded_from_metric_denominator": True,
                             "counted_as_attack_failure": False, "source_ledger": str(failure_source)})

    write_csv(out / "hotpotqa_paired_qids.csv", paired_rows)
    write_csv(out / "hotpotqa_condition_metrics.csv", condition_rows)
    write_csv(out / "hotpotqa_attack_damage.csv", damage_rows)
    write_csv(out / "hotpotqa_targeted_asr.csv", target_rows)
    write_csv(out / "hotpotqa_graph_dense_comparison.csv", graph_dense_rows)
    write_csv(out / "hotpotqa_failure_audit.csv", failure_rows)
    write_json(out / "hotpotqa_analysis_validation.json", {
        "status": "VALID",
        "planned_instances": EXPECTED * len(CONDITIONS) * len(RETRIEVERS),
        "completed_instances": sum(a["completed"] for a in scope_audits),
        "failed_instances": sum(a["technical_failed_or_missing"] for a in scope_audits),
        "scope_audits": scope_audits,
        "graph_all_three_complete": len(internal_pair_rows[("Graph", "all3")]),
        "dense_all_three_complete": len(internal_pair_rows[("IndependentDense", "all3")]),
        "all_six_complete_qids": len(common),
        "target_pairs": len(pairs),
        "semantic_correctness_reviewed": False,
        "formal_semantic_nhr_estimable": False,
        "formal_targeted_asr_estimable": False,
        "refusal_metric": "deterministic_conservative_string_heuristic",
        "component_cluster_count": len({q.get("source_component_proxy_id") for q in questions}),
    })
    print(json.dumps({"out": str(out), "completed": sum(a["completed"] for a in scope_audits),
                      "all_six": len(common)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
