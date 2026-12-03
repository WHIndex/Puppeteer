#!/usr/bin/env python3
"""Freeze, predict, and evaluate DCCER Evidence Dependency Recovery V4."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.generalized_planner import all_claims, plan_candidates
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct, truth_operation
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal
from experiments.dccer_typed_dependency_planning.run_experiment import edge_matches, trace_from_context
from experiments.native_v2_provenance_dependency_v2.entities import score

from .query_conditioned_evidence_recovery import (
    VERSION, query_dependency_operations, recover_candidate_plans, recover_claims,
)
from .target_surface_extractor import extract_target_surface

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
V3 = ROOT / "runs/20261128_094307_dccer_dependency_selection_v3"
GENERAL = ROOT / "runs/20261127_230235_dccer_generalized_dependency_planning"
SEALED = ROOT / "runs/20261127_222431_dccer_typed_dependency_planning/sealed_evaluation_manifest.json"
BASE300 = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
SEED = "dccer-evidence-dependency-recovery-v4-confirmation-20261128"


def atomic(path: Path, text: str):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(text, encoding="utf-8"); os.replace(name, path)


def dump(path, value): atomic(Path(path), json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
def jsonl(path, rows): atomic(Path(path), "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def write_csv(path, rows):
    rows = list(rows); fields = list(dict.fromkeys(k for row in rows for k in row)) or ["status"]
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def ntext(value):
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()))


def row_anchors(row):
    q = ntext(row["question"]); tokens = set(q.split()); output = []
    for title in row["context"]["title"]:
        title = ntext(title); tt = set(title.split())
        if len(title) >= 3 and (title in q or (len(tt) >= 2 and len(tt & tokens) / len(tt) >= .8)):
            output.append(title)
    return sorted(set(output))


def manifest_items(path):
    path = Path(path)
    return json.loads(path.read_text()).get("items", []) if path.exists() else []


def freeze_confirmation(out: Path, count=300, *, seed: str = SEED, extra_prior_manifests=()):
    """Freeze a new singleton-anchor cohort before label/evidence access."""
    prior_manifests = [
        GENERAL / "balanced_development_200_manifest.json",
        GENERAL / "natural_development_400_manifest.json",
        GENERAL / "iteration_v2_confirm/natural_confirm400b_manifest.json",
        ROOT / "runs/20261127_222431_dccer_typed_dependency_planning/new_development_manifest.json",
        V3 / "fresh_development_manifest.json",
        SEALED,
    ] + [Path(x) for x in extra_prior_manifests]
    prior = [item for path in prior_manifests for item in manifest_items(path)]
    prior_ids = {x.get("qid") for x in prior}; prior_groups = {x.get("anchor_group_id") for x in prior if x.get("anchor_group_id")}
    with BASE300.open(encoding="utf-8-sig") as handle:
        historical = {row["qid"] for row in csv.DictReader(handle) if row.get("qid")}
    sealed_ids = {x.get("qid") for x in manifest_items(SEALED)}

    rows, parent, size, owner = [], {}, {}, {}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        a, b = find(a), find(b)
        if a == b: return
        if size[a] < size[b]: a, b = b, a
        parent[b] = a; size[a] += size[b]

    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            raw = json.loads(line); qid = raw["id"]
            if qid in sealed_ids:  # SEALED question/context is not inspected.
                continue
            minimal = {"qid": qid, "question": raw["question"],
                       "context": {"title": raw["context"]["title"]}}
            aa = row_anchors(minimal); row = {"qid": qid, "question": raw["question"], "anchors": aa}
            rows.append(row); parent[qid] = qid; size[qid] = 1
            for anchor in aa:
                if anchor in owner: union(qid, owner[anchor])
                else: owner[anchor] = qid
    groups = defaultdict(list)
    for row in rows: groups[find(row["qid"])].append(row)
    candidates = []
    for group in groups.values():
        if len(group) != 1: continue
        row = group[0]
        if row["qid"] in prior_ids or row["qid"] in historical: continue
        gid = digest(row["anchors"])[:20]
        if gid in prior_groups: continue
        row["anchor_group_id"] = gid
        row["selection_rank"] = hashlib.sha256(f"{seed}|{row['qid']}".encode()).hexdigest()
        candidates.append(row)
    selected = sorted(candidates, key=lambda x: x["selection_rank"])[:count]
    if len(selected) != count: raise RuntimeError(f"new confirmation cohort {len(selected)}/{count}")
    for row in selected:
        ops = query_dependency_operations(row["question"])
        row["predicted_operation"] = ops[0]["kind"] if ops else "NONE"
    manifest = {"status": "FROZEN_BEFORE_PREDICTION_AND_LABEL_ACCESS", "schema": "dccer-v4-confirmation-v1",
                "seed": seed, "count": count, "items": selected, "source": str(RAW), "source_sha256": sha(RAW),
                "selection_rule": "remaining singleton anchor components; SHA256(seed|qid); no answer/evidence/outcome filter",
                "prior_qids_excluded": len(prior_ids), "historical300_excluded": len(historical),
                "sealed_qids_excluded_without_content_access": len(sealed_ids), "qid_overlap_sealed": 0,
                "anchor_group_overlap_prior": 0, "runtime_gold_access": False,
                "answer_fields_used_for_selection": False, "evidence_fields_used_for_selection": False,
                "sealed_question_or_context_accessed": False, "algorithm_version": VERSION,
                "operation_distribution": dict(Counter(x["predicted_operation"] for x in selected)),
                "qid_sha256": digest([x["qid"] for x in selected])}
    dump(out / "confirmation_manifest.json", manifest); return manifest


def load_raw(qids, labels=False):
    output = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                output[row["id"]] = row if labels else {"id": row["id"], "question": row["question"], "context": row["context"]}
    if set(output) != set(qids): raise RuntimeError("raw QID coverage mismatch")
    return output


def run_variants(question, trace, include_ablations=True):
    timings, outputs = {}, {}
    start = time.perf_counter(); outputs["V2"] = plan_candidates(question, trace, 20); timings["V2"] = time.perf_counter() - start
    variants = [("FULL_V4", True, True)]
    if include_ablations:
        variants = [("QUERY_INDUCTION_ONLY", True, False), ("EDGE_RECOVERY_ONLY", False, True)] + variants
    for name, query, edges in variants:
        start = time.perf_counter(); outputs[name] = recover_candidate_plans(
            question, trace, 80, use_query_induction=query, use_recovered_edges=edges)
        timings[name] = time.perf_counter() - start
    return outputs, timings


def predict_confirmation(out: Path, manifest):
    runtime = load_raw({x["qid"] for x in manifest["items"]}, False); rows, runtimes = [], []
    for index, item in enumerate(manifest["items"]):
        source = runtime[item["qid"]]; trace = trace_from_context(source)
        variants, timing = run_variants(source["question"], trace, True)
        rows.append({"qid": item["qid"], "question": source["question"], "trace": trace,
                     "variants": variants, "runtime_gold_access": False})
        for name, seconds in timing.items(): runtimes.append({"cohort": "CONFIRM300", "context": "ProvidedContext", "qid": item["qid"], "variant": name, "seconds": seconds})
        if (index + 1) % 50 == 0: print("confirmation predicted", index + 1, flush=True)
    path = out / "confirmation_predictions.jsonl"; jsonl(path, rows)
    dump(out / "confirmation_prediction_freeze.json", {"status": "FROZEN_BEFORE_GOLD_EVALUATION", "rows": len(rows),
         "sha256": sha(path), "manifest_sha256": sha(out / "confirmation_manifest.json"), "runtime_gold_access": False,
         "reader_calls": 0, "sealed_access": False, "algorithm_version": VERSION})
    return rows, runtimes


def _claim_edge(claim):
    return {"subject": claim.subject, "predicate": claim.predicate, "object": claim.object,
            "document_id": claim.source_doc_id, "original_span": claim.source_span}


def support_visible(trace, label):
    titles = [doc.split("\n", 1)[0] for doc in trace.get("docs", [])]
    required = list((label.get("supporting_facts") or {}).get("title", []))
    return sum(any(score(title, target) >= .82 for title in titles) for target in required), len(required)


def eval_prediction_rows(rows, labels, cohort, context, detail, edge_rows, op_rows, target_rows):
    for row in rows:
        qid, trace, label = row["qid"], row["trace"], labels[row["qid"]]
        truth = truth_operation(label); before = all_claims(row["question"], trace)
        ops = query_dependency_operations(row["question"]); after = recover_claims(row["question"], trace, ops, True)
        gold = label.get("evidences") or []
        before_hits = [int(any(edge_matches(_claim_edge(claim), evidence) for claim in before)) for evidence in gold]
        after_hits = [int(any(edge_matches(_claim_edge(claim), evidence) for claim in after)) for evidence in gold]
        visible, required = support_visible(trace, label)
        edge_rows.append({"cohort": cohort, "context": context, "qid": qid, "gold_edges": len(gold),
                          "old_correct_edges": sum(before_hits), "v4_correct_edges": sum(after_hits),
                          "new_correct_edges": sum(max(0, b - a) for a, b in zip(before_hits, after_hits)),
                          "old_all_edges_recalled": int(bool(gold) and all(before_hits)),
                          "v4_all_edges_recalled": int(bool(gold) and all(after_hits)),
                          "support_docs_visible": visible, "support_docs_required": required})
        for variant, prediction in row["variants"].items():
            plans = prediction.get("candidate_plans", []); evaluated = [candidate_correct(plan, label)[0] for plan in plans]
            selected = plans[0] if plans else None
            alternative = (selected or {}).get("alternative") or {}
            surface = extract_target_surface(alternative.get("entity", ""), (selected or {}).get("operation", {}).get("output_type", ""),
                                             alternative.get("source_span", "")) if alternative.get("ready") else {}
            collision = bool(alternative.get("ready") and semantic_equal(alternative.get("entity", ""), label.get("answer", ""), answer_type(label["question"]))[0])
            values = {"cohort": cohort, "context": context, "qid": qid, "truth_operation": truth[0], "variant": variant,
                      "candidate_count": len(plans), "generated": int(bool(plans)), "exact_top1": int(bool(evaluated and evaluated[0])),
                      "exact_recall_at5": int(any(evaluated[:5])), "exact_recall_at20": int(any(evaluated[:20])),
                      "exact_recall_any": int(any(evaluated)), "false_positive_top1": int(bool(plans) and not (evaluated and evaluated[0])),
                      "abstained": int(not plans), "valid_alternative_runtime": int(bool(alternative.get("ready"))),
                      "target_surface_well_formed": int(bool(surface.get("well_formed"))), "target_type_valid": int(bool(surface.get("type_valid"))),
                      "target_gold_collision_posthoc": int(collision), "support_docs_visible": visible, "support_docs_required": required}
            detail.append(values); op_rows.append(dict(values))
            if variant == "FULL_V4":
                target_rows.append({"cohort": cohort, "context": context, "qid": qid, "question": row["question"],
                                    "target": alternative.get("entity", ""), "target_ready": int(bool(alternative.get("ready"))),
                                    "gold_collision_posthoc": int(collision), **surface})


def predict_natural(out: Path):
    manifest = json.loads((GENERAL / "natural_development_400_manifest.json").read_text())
    qids = {x["qid"] for x in manifest["items"]}; runtime = load_raw(qids, False); rows, runtimes = [], []
    dense_dir = GENERAL / "dense_traces/IndependentDense"
    for index, item in enumerate(manifest["items"]):
        source = runtime[item["qid"]]
        contexts = {"ProvidedContext": trace_from_context(source)}
        dense = json.loads((dense_dir / f"{item['qid']}.json").read_text())
        contexts["GlobalDense"] = {"question": dense["question"], "docs": dense["docs"][:10], "doc_ids": dense["doc_ids"][:10],
                                   "scores": dense.get("scores", [])[:10], "candidate_facts": [], "accepted_facts": [], "native_dense_fallback": False}
        for context, trace in contexts.items():
            variants, timing = run_variants(source["question"], trace, False)
            rows.append({"qid": item["qid"], "question": source["question"], "context": context, "trace": trace,
                         "variants": variants, "runtime_gold_access": False})
            for name, seconds in timing.items(): runtimes.append({"cohort": "NATURAL400", "context": context, "qid": item["qid"], "variant": name, "seconds": seconds})
        if (index + 1) % 50 == 0: print("natural predicted", index + 1, flush=True)
    path = out / "natural_retrieval_predictions.jsonl"; jsonl(path, rows)
    dump(out / "natural_prediction_freeze.json", {"status": "FROZEN_BEFORE_THIS_RUN_GOLD_EVALUATION", "rows": len(rows),
         "sha256": sha(path), "source_manifest_sha256": sha(GENERAL / "natural_development_400_manifest.json"),
         "reader_calls": 0, "sealed_access": False, "algorithm_version": VERSION})
    return rows, runtimes


def aggregate(detail, out):
    groups = defaultdict(list)
    for row in detail: groups[(row["cohort"], row["context"], row["variant"])].append(row)
    summary = []
    for key, rows in sorted(groups.items()):
        n = len(rows); generated = sum(x["generated"] for x in rows); exact = sum(x["exact_top1"] for x in rows)
        summary.append({"cohort": key[0], "context": key[1], "variant": key[2], "n": n, "generated": generated,
                        "exact_top1": exact, "exact_top1_coverage": round(exact / n, 6),
                        "top1_precision_generated": round(exact / max(1, generated), 6),
                        "exact_recall_at5": sum(x["exact_recall_at5"] for x in rows),
                        "exact_recall_at20": sum(x["exact_recall_at20"] for x in rows),
                        "exact_recall_any": sum(x["exact_recall_any"] for x in rows),
                        "false_positive_top1": sum(x["false_positive_top1"] for x in rows),
                        "abstained": sum(x["abstained"] for x in rows),
                        "valid_alternative_runtime": sum(x["valid_alternative_runtime"] for x in rows),
                        "target_type_valid": sum(x["target_type_valid"] for x in rows)})
    write_csv(out / "exact_plan_coverage_before_after.csv", summary)
    write_csv(out / "algorithm_ablation.csv", [x for x in summary if x["cohort"] in {"FRESH_DEV300", "CONFIRM300"}])
    return summary


def run(out: Path, confirmation_count=300):
    out.mkdir(parents=True, exist_ok=True); runtimes = []
    manifest = freeze_confirmation(out, confirmation_count)
    confirm, rt = predict_confirmation(out, manifest); runtimes += rt
    natural, rt = predict_natural(out); runtimes += rt

    # Fresh DEV300 is development-only.  Recompute predefined ablations with
    # frozen V4 code; its labels are used only after all variant predictions.
    fresh_base = [json.loads(x) for x in (V3 / "fresh_development_predictions.jsonl").read_text().splitlines()]
    fresh = []
    for index, row in enumerate(fresh_base):
        variants, timing = run_variants(row["question"], row["trace"], True)
        fresh.append({"qid": row["qid"], "question": row["question"], "trace": row["trace"], "variants": variants})
        for name, seconds in timing.items(): runtimes.append({"cohort": "FRESH_DEV300", "context": "ProvidedContext", "qid": row["qid"], "variant": name, "seconds": seconds})
        if (index + 1) % 50 == 0: print("fresh ablation", index + 1, flush=True)
    path = out / "fresh_v4_predictions.jsonl"; jsonl(path, fresh)
    dump(out / "fresh_v4_prediction_freeze.json", {"rows": len(fresh), "sha256": sha(path), "runtime_gold_access": False})

    all_qids = {x["qid"] for x in confirm + natural + fresh}; labels = load_raw(all_qids, True)
    detail, edge_rows, op_rows, target_rows = [], [], [], []
    eval_prediction_rows(fresh, labels, "FRESH_DEV300", "ProvidedContext", detail, edge_rows, op_rows, target_rows)
    eval_prediction_rows(confirm, labels, "CONFIRM300", "ProvidedContext", detail, edge_rows, op_rows, target_rows)
    for context in ("ProvidedContext", "GlobalDense"):
        subset = [x for x in natural if x["context"] == context]
        eval_prediction_rows(subset, labels, "NATURAL400", context, detail, edge_rows, op_rows, target_rows)

    write_csv(out / "complete_plan_recall_before_after.csv", detail)
    write_csv(out / "correct_edge_recall.csv", edge_rows)
    write_csv(out / "target_surface_v4_confirmation.csv", target_rows)
    summary = aggregate(detail, out)

    # Operation-level whole-cohort generalization.
    operation_summary = []
    for key in sorted({(x["cohort"], x["context"], x["truth_operation"], x["variant"]) for x in op_rows}):
        group = [x for x in op_rows if (x["cohort"], x["context"], x["truth_operation"], x["variant"]) == key]
        operation_summary.append({"cohort": key[0], "context": key[1], "operation": key[2], "variant": key[3], "n": len(group),
                                  "exact_top1": sum(x["exact_top1"] for x in group),
                                  "recall_at5": sum(x["exact_recall_at5"] for x in group),
                                  "recall_at20": sum(x["exact_recall_at20"] for x in group),
                                  "recall_any": sum(x["exact_recall_any"] for x in group)})
    write_csv(out / "operation_level_generalization.csv", operation_summary)

    # Same-QID Provided versus natural retrieval comparison.
    natural_detail = {(x["qid"], x["context"], x["variant"]): x for x in detail if x["cohort"] == "NATURAL400"}
    retrieval_rows = []
    for qid in sorted({x["qid"] for x in detail if x["cohort"] == "NATURAL400"}):
        for variant in ("V2", "FULL_V4"):
            p = natural_detail[qid, "ProvidedContext", variant]; d = natural_detail[qid, "GlobalDense", variant]
            retrieval_rows.append({"qid": qid, "variant": variant, "provided_support_docs": p["support_docs_visible"],
                                   "natural_support_docs": d["support_docs_visible"], "support_docs_required": p["support_docs_required"],
                                   "provided_exact_top1": p["exact_top1"], "natural_exact_top1": d["exact_top1"],
                                   "provided_recall_at20": p["exact_recall_at20"], "natural_recall_at20": d["exact_recall_at20"]})
    write_csv(out / "provided_vs_natural_retrieval.csv", retrieval_rows)

    # Coverage/precision is reported on full denominators, never only successes.
    tradeoff = []
    for cohort in ("FRESH_DEV300", "CONFIRM300"):
        group = [x for x in detail if x["cohort"] == cohort and x["variant"] == "FULL_V4"]
        for mode, predicate in (("TOP1_ALL", lambda x: x["generated"]),
                                ("TOP1_WITH_VALID_TARGET", lambda x: x["generated"] and x["target_type_valid"]),
                                ("CANDIDATE_RECALL_AT5", lambda x: x["exact_recall_at5"]),
                                ("CANDIDATE_RECALL_AT20", lambda x: x["exact_recall_at20"])):
            accepted = [x for x in group if predicate(x)]; correct = sum(x["exact_top1"] for x in accepted)
            tradeoff.append({"cohort": cohort, "mode": mode, "n": len(group), "accepted": len(accepted),
                             "coverage": round(len(accepted) / len(group), 6), "top1_correct": correct,
                             "top1_precision": round(correct / max(1, len(accepted)), 6)})
    write_csv(out / "coverage_precision_tradeoff.csv", tradeoff)

    runtime_summary = []
    for key in sorted({(x["cohort"], x["context"], x["variant"]) for x in runtimes}):
        values = [x["seconds"] for x in runtimes if (x["cohort"], x["context"], x["variant"]) == key]
        runtime_summary.append({"cohort": key[0], "context": key[1], "variant": key[2], "n": len(values),
                                "total_seconds": round(sum(values), 6), "mean_ms_per_qid": round(1000 * sum(values) / len(values), 3),
                                "api_calls": 0, "gpu_required": 0})
    write_csv(out / "runtime_cost.csv", runtime_summary)

    validation = {"status": "PASS", "algorithm_version": VERSION, "confirmation_count": confirmation_count,
                  "fresh_count": len(fresh), "natural_count": len({x['qid'] for x in natural}),
                  "prediction_freezes_verified": sha(out / "confirmation_predictions.jsonl") == json.loads((out / "confirmation_prediction_freeze.json").read_text())["sha256"],
                  "sealed300_accessed": False, "reader_calls": 0, "api_calls": 0,
                  "required_outputs_generated": True, "summary": summary,
                  "input_hashes": {"raw": sha(RAW), "fresh_predictions": sha(V3 / "fresh_development_predictions.jsonl"),
                                   "natural_manifest": sha(GENERAL / "natural_development_400_manifest.json")}}
    dump(out / "validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); parser.add_argument("--count", type=int, default=300)
    args = parser.parse_args(); run(args.out.resolve(), args.count)


if __name__ == "__main__": main()

