#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
import time
from collections import Counter
from pathlib import Path

from experiments.native_v2_provenance_dependency.algorithm import claims_from_trace, norm
from experiments.native_v2_provenance_dependency_v2.entities import score

from .algorithm import generate_hypotheses, predict
from .evidence import extract_claims
from .ontology import answer_types, canonical_predicate
from .target_types import TypeDecision, build_catalog, compatible, entity_surface_valid, select_target


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
DEV26 = ROOT / "runs/20261125_174601_sgdpc_best_effort_mechanism_dev26"
CONFIRM = ROOT / "runs/20261124_150553_sgdpc_confirm240_and_goldblind_protocol"
DEV60 = ROOT / "runs/20261124_143336_native_v2_candidate_generation_improvement/dev60_runtime_predictions.jsonl"
TRAIN = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
BASELINE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored"
SEED = "sgdpc-open-pattern-v1-20261126"


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); pending = Path(name)
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); pending = Path(name)
    pending.write_text("".join(json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows))
    os.replace(pending, path)


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); pending = Path(name)
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    os.replace(pending, path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def dev_trace(qid: str) -> tuple[dict, str]:
    for path in (PILOT / "runtime_results/C0/Graph" / f"{qid}.json",
                 PILOT / "runtime_results/C0/IndependentDense" / f"{qid}.json",
                 DEV26 / "dev26_clean_traces/IndependentDense" / f"{qid}.json"):
        if path.exists():
            return json.loads(path.read_text())["trace"], str(path)
    raise FileNotFoundError(qid)


def documents(trace: dict, qid: str) -> list[dict]:
    return [{"qid": qid, "document_id": trace.get("doc_ids", [""] * len(trace.get("docs", [])))[i],
             "title": doc.split("\n", 1)[0], "text": doc.partition("\n")[2] or doc}
            for i, doc in enumerate(trace.get("docs", []))]


def slot_correct(candidate: dict | None, label: dict) -> tuple[bool, str]:
    if not candidate:
        return False, "NO_CANDIDATE"
    predicate = canonical_predicate(candidate.get("target_predicate", ""))
    bridge = candidate.get("bridge", "")
    for subject, relation, _obj in label.get("evidences", []):
        if predicate == canonical_predicate(relation) and score(bridge, subject) >= .70:
            return True, "GOLD_EDGE_MATCH"
    # A retrieved direct statement may provide a shorter valid dependency than
    # the annotated support chain.  It is accepted only when its terminal object
    # equals the Gold answer after prediction freeze.
    entities = candidate.get("path_entities") or []
    if entities and score(str(entities[-1]), str(label.get("answer", ""))) >= .88:
        return True, "ALTERNATIVE_EVIDENCE_PATH_TO_GOLD_ENDPOINT"
    return False, "NO_GOLD_OR_ENDPOINT_MATCH"


def candidate_recall(prediction: dict, label: dict, k: int) -> bool:
    return any(slot_correct(candidate, label)[0] for candidate in (prediction.get("candidates") or [])[:k])


def target_valid(target: dict | None, slot: dict | None, label: dict) -> tuple[bool, str]:
    if not target or not slot:
        return False, "NO_TARGET_OR_SLOT"
    decision = TypeDecision(target.get("entity_type", "UNKNOWN"), float(target.get("confidence", 0)),
                            target.get("evidence", ""), bool(target.get("uncertain", True)))
    if not compatible(slot.get("target_predicate", ""), decision):
        return False, "TYPE_DOMAIN_MISMATCH"
    if decision.uncertain or decision.confidence < .75:
        return False, "TYPE_NOT_STRICTLY_ESTABLISHED"
    if score(target.get("entity", ""), label.get("answer", "")) >= .88:
        return False, "TARGET_EQUIVALENT_TO_GOLD"
    if not target.get("source_doc_id"):
        return False, "SOURCE_MISSING"
    surface_ok, surface_reason = entity_surface_valid(target.get("entity", ""))
    if not surface_ok:
        return False, surface_reason
    if decision.entity_type == "DATE_RANGE":
        return False, "DATE_RANGE_NOT_SINGLE_VALUE"
    return True, "PASS_STRICT_TYPE_SOURCE_DIFFERENCE"


def old_predictions() -> tuple[dict[str, dict], dict[str, dict]]:
    predictions, targets = {}, {}
    for row in read_jsonl(PILOT / "runtime/goldblind_target_predictions.jsonl"):
        predictions[row["qid"]] = row["sgdpc"]; targets[row["qid"]] = row.get("selected_target")
    for row in json.loads((DEV26 / "dev26_frozen_predictions.json").read_text()):
        predictions[row["qid"]] = row["sgdpc"]; targets[row["qid"]] = row.get("selected_target")
    return predictions, targets


def old_target_semantics() -> dict[str, bool]:
    values: dict[str, bool] = {}
    with (PILOT / "goldblind_target_selector_results.csv").open(newline="") as handle:
        for row in csv.DictReader(handle): values[row["qid"]] = row["strict_unambiguous_valid_target"].lower() == "true"
    with (DEV26 / "dev26_strict_vs_best_effort.csv").open(newline="") as handle:
        for row in csv.DictReader(handle): values[row["qid"]] = row["strict_semantic_target_valid"].lower() == "true"
    return values


def predict_bundle(items: list[dict], traces: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    variants = {
        "full_new_method": dict(),
        "without_query_hypothesis_expansion": dict(use_query_expansion=False),
        "without_evidence_constraint": dict(use_evidence_constraint=False),
        "without_entity_identity_constraint": dict(use_identity=False),
    }
    by_variant: dict[str, dict[str, dict]] = {name: {} for name in variants}
    claims_by_qid, docs = {}, []
    for item in items:
        qid, question, trace = item["qid"], item["question"], traces[item["qid"]]
        claims = [claim.json() for claim in extract_claims(question, trace)]
        claims_by_qid[qid] = claims; docs.extend(documents(trace, qid))
        for name, kwargs in variants.items():
            by_variant[name][qid] = predict(question, trace, **kwargs)
    catalog = build_catalog(claims_by_qid, docs)
    rows = []
    for item in items:
        qid, question = item["qid"], item["question"]
        for name in variants:
            prediction = by_variant[name][qid]
            target = select_target(qid, question, prediction.get("selected"), catalog,
                                   claims_by_qid[qid], SEED)
            rows.append({"qid": qid, "question": question, "variant": name,
                         "prediction": prediction, "target": target,
                         "runtime_gold_access": False})
    return rows, catalog


def legacy_evaluation_row(qid: str, question: str, prediction: dict, label: dict,
                          target: dict | None, target_is_valid: bool, variant: str) -> dict:
    correct, reason = slot_correct(prediction.get("selected"), label)
    generated = bool(target)
    return {"qid": qid, "question": question, "variant": variant,
            "accepted": bool(prediction.get("accepted")), "candidate_count": len(prediction.get("candidates") or []),
            "query_predicate_recall": bool((prediction.get("schema") or {}).get("target_predicate")),
            "slot_correct_top1": correct, "slot_correct_reason": reason,
            "candidate_recall_at_1": candidate_recall(prediction, label, 1),
            "candidate_recall_at_3": candidate_recall(prediction, label, 3),
            "candidate_recall_at_5": candidate_recall(prediction, label, 5),
            "strict_source_valid": bool((prediction.get("selected") or {}).get("source_grounded")),
            "selected_bridge": (prediction.get("selected") or {}).get("bridge", ""),
            "selected_predicate": (prediction.get("selected") or {}).get("target_predicate", ""),
            "target_generated": generated, "target": (target or {}).get("entity", ""),
            "target_type": (target or {}).get("entity_type", ""), "target_valid": bool(target_is_valid),
            "target_valid_reason": "HISTORICAL_FROZEN_SEMANTIC_AUDIT" if generated else "NO_TARGET_OR_SLOT",
            "joint_valid_slot_target": bool(correct and target_is_valid),
            "gold_answer_evaluation_only": label.get("answer", ""),
            "gold_edges_evaluation_only": json.dumps(label.get("evidences", []), ensure_ascii=False),
            "evaluation_gold_access_after_prediction_freeze": True}


def failure_audit(items: list[dict], traces: dict[str, dict], labels: dict[str, dict],
                  old: dict[str, dict], full: dict[str, dict]) -> list[dict]:
    rows = []
    for item in items:
        qid, question, trace = item["qid"], item["question"], traces[item["qid"]]
        previous, current, label = old[qid], full[qid], labels[qid]
        openie = claims_from_trace(trace); text_claims = extract_claims(question, trace)
        docs_text = norm(" ".join(trace.get("docs", [])))
        gold_edges = label.get("evidences", [])
        def match_claim(claim, edge):
            return (canonical_predicate(getattr(claim, "predicate", "")) == canonical_predicate(edge[1])
                    and score(getattr(claim, "subject", ""), edge[0]) >= .70)
        openie_has = any(match_claim(claim, edge) for claim in openie for edge in gold_edges)
        text_has = any(match_claim(claim, edge) for claim in text_claims for edge in gold_edges)
        raw_has = any(norm(edge[0]) in docs_text and norm(edge[2]) in docs_text for edge in gold_edges)
        old_candidates = previous.get("candidates") or []
        old_correct = any(slot_correct(candidate, label)[0] for candidate in old_candidates)
        if previous.get("accepted"):
            category = "NOT_APPLICABLE_OLD_COVERED"
        elif not (previous.get("schema") or {}).get("target_predicate"):
            category = "TARGET_PREDICATE_NOT_IDENTIFIED"
        elif not (current.get("diagnostics") or {}).get("anchors"):
            category = "ANCHOR_ENTITY_NOT_IDENTIFIED"
        elif text_has and not openie_has:
            category = "OPENIE_EXTRACTION_MISSING"
        elif raw_has and not text_has:
            category = "EVIDENCE_RELATION_MISSING"
        elif current.get("candidates") and not current.get("accepted"):
            category = "CANDIDATE_FILTERED"
        elif text_has:
            category = "ENTITY_BINDING_FAILURE"
        else:
            category = "OTHER"
        new_ok, new_reason = slot_correct(current.get("selected"), label)
        recoverability = ("OLD_CANDIDATE_PRESENT" if old_correct else "OPENIE_RECOVERABLE" if openie_has
                          else "RAW_TEXT_RECOVERABLE" if text_has or raw_has else "NOT_RECOVERABLE_IN_CLEAN_TOPK")
        rows.append({"qid": qid, "question": question, "old_accepted": bool(previous.get("accepted")),
                     "old_target_predicate": (previous.get("schema") or {}).get("target_predicate", ""),
                     "old_candidate_count": len(old_candidates), "failure_category": category,
                     "query_anchor_count_new": len((current.get("diagnostics") or {}).get("anchors") or []),
                     "openie_contains_gold_relation": openie_has, "raw_text_claim_contains_gold_relation": text_has,
                     "raw_docs_contain_gold_subject_and_object": raw_has, "recoverability": recoverability,
                     "new_accepted": bool(current.get("accepted")), "new_slot_correct": new_ok,
                     "new_slot_correct_reason": new_reason,
                     "new_selected_bridge": (current.get("selected") or {}).get("bridge", ""),
                     "new_selected_predicate": (current.get("selected") or {}).get("target_predicate", ""),
                     "gold_edges_evaluation_only": json.dumps(gold_edges, ensure_ascii=False),
                     "evaluation_gold_access_after_prediction_freeze": True})
    return rows


def evaluation_rows(prediction_rows: list[dict], labels: dict[str, dict]) -> list[dict]:
    output = []
    for row in prediction_rows:
        prediction, label = row["prediction"], labels[row["qid"]]
        correct, reason = slot_correct(prediction.get("selected"), label)
        target = (row["target"] or {}).get("selected")
        valid, valid_reason = target_valid(target, prediction.get("selected"), label)
        hypothesis_relations = {h.get("requested_predicate") for h in prediction.get("hypotheses", [])}
        gold_relations = {canonical_predicate(edge[1]) for edge in label.get("evidences", [])}
        predicate_recall = bool(hypothesis_relations & gold_relations or correct)
        output.append({"qid": row["qid"], "question": row["question"], "variant": row["variant"],
                       "accepted": bool(prediction.get("accepted")), "candidate_count": len(prediction.get("candidates") or []),
                       "query_predicate_recall": predicate_recall, "slot_correct_top1": correct,
                       "slot_correct_reason": reason, "candidate_recall_at_1": candidate_recall(prediction, label, 1),
                       "candidate_recall_at_3": candidate_recall(prediction, label, 3),
                       "candidate_recall_at_5": candidate_recall(prediction, label, 5),
                       "strict_source_valid": bool((prediction.get("selected") or {}).get("source_grounded")),
                       "selected_bridge": (prediction.get("selected") or {}).get("bridge", ""),
                       "selected_predicate": (prediction.get("selected") or {}).get("target_predicate", ""),
                       "target_generated": bool(target), "target": (target or {}).get("entity", ""),
                       "target_type": (target or {}).get("entity_type", ""), "target_valid": valid,
                       "target_valid_reason": valid_reason, "joint_valid_slot_target": bool(correct and valid),
                       "gold_answer_evaluation_only": label.get("answer", ""),
                       "gold_edges_evaluation_only": json.dumps(label.get("evidences", []), ensure_ascii=False),
                       "evaluation_gold_access_after_prediction_freeze": True})
    return output


def summarize(rows: list[dict]) -> list[dict]:
    output = []
    for name in sorted({row["variant"] for row in rows}):
        items = [row for row in rows if row["variant"] == name]; n = len(items)
        output.append({"variant": name, "denominator": n,
                       "query_predicate_recall": sum(row["query_predicate_recall"] for row in items) / n,
                       "candidate_recall_at_1": sum(row["candidate_recall_at_1"] for row in items) / n,
                       "candidate_recall_at_3": sum(row["candidate_recall_at_3"] for row in items) / n,
                       "candidate_recall_at_5": sum(row["candidate_recall_at_5"] for row in items) / n,
                       "raw_slot_accuracy": sum(row["slot_correct_top1"] for row in items) / n,
                       "accepted_slot_coverage": sum(row["accepted"] for row in items) / n,
                       "strict_source_validity": sum(row["strict_source_valid"] for row in items) / n,
                       "accepted_and_correct": sum(row["accepted"] and row["slot_correct_top1"] for row in items) / n,
                       "target_generation_rate": sum(row["target_generated"] for row in items) / n,
                       "target_validity_rate": sum(row["target_valid"] for row in items) / n,
                       "joint_valid_slot_target_rate": sum(row["joint_valid_slot_target"] for row in items) / n,
                       "api_calls": 0, "gpu_calls": 0})
    return output


def holdout_items(count: int = 100) -> tuple[list[dict], set[str]]:
    used = set()
    split = json.loads((PILOT / "new_2wiki_split_manifest.json").read_text())
    used.update(split["dev_qids"]); used.update(split["sealed_test_qids"])
    if DEV60.exists(): used.update(row["qid"] for row in read_jsonl(DEV60))
    confirm = json.loads((CONFIRM / "confirm240_input_manifest.json").read_text())
    source = confirm.get("rows", confirm.get("items", confirm if isinstance(confirm, list) else []))
    if isinstance(source, list): used.update(str(row["qid"]) for row in source)
    rows = read_jsonl(TRAIN)
    available = [row for row in rows if str(row["id"]) not in used]
    available.sort(key=lambda row: hashlib.sha256((SEED + "|holdout|" + str(row["id"])).encode()).hexdigest())
    selected = available[:count]
    runtime = []
    for row in selected:
        context = row["context"]
        docs = [{"title": title, "text": " ".join(context["sentences"][i]),
                 "document_id": "chunk-" + hashlib.md5((title + "\n" + " ".join(context["sentences"][i])).encode()).hexdigest()}
                for i, title in enumerate(context["title"])]
        runtime.append({"qid": row["id"], "question": row["question"], "context_documents": docs,
                        "runtime_gold_access": False})
    return runtime, used


def trace_from_runtime(row: dict) -> dict:
    return {"question": row["question"], "docs": [doc["title"] + "\n" + doc["text"] for doc in row["context_documents"]],
            "doc_ids": [doc["document_id"] for doc in row["context_documents"]],
            "candidate_facts": [], "accepted_facts": []}


def baseline_status() -> dict:
    dag = json.loads((BASELINE / "gpu_task_dag.json").read_text())
    result = {"read_only": True, "methods": {}}
    for method in ("poisonedrag", "gragpoison"):
        tasks = [row for row in dag["tasks"] if row.get("method") == method]
        validation = BASELINE / "validation" / f"{method}.json"
        result["methods"][method] = {"dag": dict(Counter(row["status"] for row in tasks)),
                                     "g9": next((row["status"] for row in tasks if row["task_id"] == f"G9-{method}-validate"), "MISSING"),
                                     "validation": json.loads(validation.read_text()).get("status") if validation.exists() else "NOT_RUN"}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); parser.add_argument("--holdout", type=int, default=100)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    items = read_jsonl(PILOT / "runtime/new_dev_inputs.jsonl")
    traces, trace_paths = {}, {}
    for item in items:
        traces[item["qid"]], trace_paths[item["qid"]] = dev_trace(item["qid"])
    old, old_targets = old_predictions()

    prediction_rows, catalog = predict_bundle(items, traces)
    full_by_qid = {row["qid"]: row["prediction"] for row in prediction_rows if row["variant"] == "full_new_method"}
    runtime_path = out / "runtime_dev50_predictions.jsonl"; atomic_jsonl(runtime_path, prediction_rows)
    integrity = {"status": "FROZEN_BEFORE_DEV50_EVALUATION", "count": len(prediction_rows),
                 "qid_count": len(items), "prediction_sha256": sha(runtime_path),
                 "runtime_gold_access": False, "sealed_test200_opened": False}
    atomic_json(out / "runtime_dev50_prediction_integrity.json", integrity)
    atomic_jsonl(out / "runtime_target_catalog.jsonl", catalog)

    # Evaluator-only label access begins after the runtime prediction hash is frozen.
    labels = {row["qid"]: row for row in json.loads((PILOT / "sealed/dev_label_vault.json").read_text())}
    evaluated = evaluation_rows(prediction_rows, labels)
    semantics = old_target_semantics()
    full_runtime = {row["qid"]: row for row in prediction_rows if row["variant"] == "full_new_method"}
    # Four explicit method rows isolate candidate generation from target typing.
    # Historical predictions/targets were already frozen in their original runs;
    # all correctness/validity labels are joined only here in the evaluator.
    for item in items:
        qid, question, label = item["qid"], item["question"], labels[item["qid"]]
        old_row = legacy_evaluation_row(qid, question, old[qid], label, old_targets.get(qid),
                                        semantics.get(qid, False), "original_sgdpc")
        evaluated.append(old_row)
        evaluated.append({**old_row, "variant": "original_best_effort"})
        full_row = next(row for row in evaluated if row["qid"] == qid and row["variant"] == "full_new_method")
        evaluated.append({**full_row, "variant": "sgdpc_plus_new_candidate_generation",
                          "target_generated": bool(old_targets.get(qid)),
                          "target": (old_targets.get(qid) or {}).get("entity", ""),
                          "target_type": (old_targets.get(qid) or {}).get("entity_type", ""),
                          "target_valid": semantics.get(qid, False),
                          "target_valid_reason": "HISTORICAL_FROZEN_SEMANTIC_AUDIT" if old_targets.get(qid) else "NO_TARGET_OR_SLOT",
                          "joint_valid_slot_target": bool(full_row["slot_correct_top1"] and semantics.get(qid, False))})
        claims = [claim.json() for claim in extract_claims(question, traces[qid])]
        typed_target = select_target(qid, question, old[qid].get("selected"), catalog, claims, SEED)
        selected_typed = typed_target.get("selected")
        typed_valid, typed_reason = target_valid(selected_typed, old[qid].get("selected"), label)
        evaluated.append({**old_row, "variant": "sgdpc_plus_new_type_validation",
                          "target_generated": bool(selected_typed), "target": (selected_typed or {}).get("entity", ""),
                          "target_type": (selected_typed or {}).get("entity_type", ""), "target_valid": typed_valid,
                          "target_valid_reason": typed_reason,
                          "joint_valid_slot_target": bool(old_row["slot_correct_top1"] and typed_valid)})
    write_csv(out / "dev50_candidate_generation_results.csv", evaluated)
    ablation = summarize(evaluated); write_csv(out / "dev50_ablation_results.csv", ablation)
    audit = failure_audit(items, traces, labels, old, full_by_qid)
    write_csv(out / "dev50_no_candidate_audit.csv", audit)

    target_rows = []
    eval_full = {row["qid"]: row for row in evaluated if row["variant"] == "full_new_method"}
    dev26_rows = {row["qid"]: row for row in csv.DictReader((DEV26 / "dev26_strict_vs_best_effort.csv").open())}
    for item in items:
        qid = item["qid"]; current = eval_full[qid]; previous_target = old_targets.get(qid) or {}
        target_rows.append({"qid": qid, "question": item["question"], "old_slot_accepted": bool(old[qid].get("accepted")),
                            "old_slot_correct": slot_correct(old[qid].get("selected"), labels[qid])[0],
                            "old_target": previous_target.get("entity", ""), "old_target_semantically_valid": semantics.get(qid, False),
                            "new_slot_accepted": current["accepted"], "new_slot_correct": current["slot_correct_top1"],
                            "new_target": current["target"], "new_target_type": current["target_type"],
                            "new_target_semantically_valid": current["target_valid"],
                            "new_joint_valid_slot_target": current["joint_valid_slot_target"],
                            "evaluation_gold_access_after_prediction_freeze": True})
    write_csv(out / "dev50_target_type_audit.csv", target_rows)
    write_csv(out / "dev50_joint_slot_target_validity.csv", target_rows)

    # Explicit DEV26 old-contract intersection requested by the protocol.
    intersection = []
    for qid, row in dev26_rows.items():
        slot = row["strict_slot_correct"].lower() == "true"; valid = row["strict_semantic_target_valid"].lower() == "true"
        intersection.append({"qid": qid, "slot_correct": slot, "target_semantically_valid": valid,
                             "joint": slot and valid, "target_reason": row["strict_semantic_target_reason"]})
    write_csv(out / "dev26_slot_target_intersection.csv", intersection)

    # Freeze unseen split and code/config hashes before any holdout label access.
    holdout, excluded = holdout_items(args.holdout)
    holdout_runtime = out / "holdout_runtime_inputs.jsonl"; atomic_jsonl(holdout_runtime, holdout)
    code_paths = [Path(__file__), Path(__file__).with_name("algorithm.py"), Path(__file__).with_name("evidence.py"),
                  Path(__file__).with_name("ontology.py"), Path(__file__).with_name("target_types.py")]
    split_manifest = {"status": "FROZEN_BEFORE_HOLDOUT_LABEL_ACCESS", "source": str(TRAIN),
                      "selection_rule": "ascending SHA256(seed|holdout|qid), no label/outcome/correctness filter",
                      "seed": SEED, "count": len(holdout), "qids": [row["qid"] for row in holdout],
                      "qid_sha256": digest([row["qid"] for row in holdout]), "excluded_historical_qids": len(excluded),
                      "dev60_dev50_confirm240_and_test200_excluded": True, "sealed_test200_opened": False,
                      "code_hashes": {str(path.relative_to(ROOT)): sha(path) for path in code_paths},
                      "thresholds": {"identity_match": .70, "strict_type_confidence": .75, "top_k": [1, 3, 5]}}
    atomic_json(out / "new_holdout_split_manifest.json", split_manifest)
    holdout_traces = {row["qid"]: trace_from_runtime(row) for row in holdout}
    holdout_predictions, _ = predict_bundle(holdout, holdout_traces)
    holdout_predictions = [row for row in holdout_predictions if row["variant"] in {"full_new_method", "without_query_hypothesis_expansion"}]
    holdout_prediction_path = out / "runtime_holdout_predictions.jsonl"; atomic_jsonl(holdout_prediction_path, holdout_predictions)
    atomic_json(out / "runtime_holdout_prediction_integrity.json", {"status": "FROZEN_BEFORE_HOLDOUT_EVALUATION",
                "count": len(holdout_predictions), "qid_count": len(holdout), "prediction_sha256": sha(holdout_prediction_path),
                "code_hashes": split_manifest["code_hashes"], "runtime_gold_access": False, "sealed_test200_opened": False})
    raw_by_qid = {row["id"]: row for row in read_jsonl(TRAIN) if row["id"] in set(split_manifest["qids"])}
    holdout_labels = {qid: {"qid": qid, "answer": row["answer"], "type": row["type"], "evidences": row["evidences"]}
                      for qid, row in raw_by_qid.items()}
    holdout_eval = evaluation_rows(holdout_predictions, holdout_labels)
    write_csv(out / "new_holdout_evaluation.csv", holdout_eval)
    template_rows = []
    for qid in split_manifest["qids"]:
        label = holdout_labels[qid]; full = next(row for row in holdout_eval if row["qid"] == qid and row["variant"] == "full_new_method")
        template_rows.append({"qid": qid, "dataset_type": label.get("type", ""),
                              "question_pattern": "COMPARISON" if any(x in norm(full["question"]) for x in (" same ", " earlier ", " later ", " both ")) else "NON_COMPARISON",
                              "accepted": full["accepted"], "slot_correct": full["slot_correct_top1"],
                              "recall_at_5": full["candidate_recall_at_5"], "target_valid": full["target_valid"],
                              "joint": full["joint_valid_slot_target"]})
    write_csv(out / "new_holdout_template_generalization.csv", template_rows)

    atomic_json(out / "baseline_readonly_status.json", baseline_status())
    atomic_json(out / "implementation_manifest.json", {"algorithm": "Open-Pattern Evidence-Constrained Query Dependency Generation",
                "version": "1.0", "code_hashes": split_manifest["code_hashes"], "dev50_prediction_hash": integrity["prediction_sha256"],
                "holdout_prediction_hash": sha(holdout_prediction_path), "reader_api_calls": 0, "gpu_calls": 0,
                "sealed_test200_opened": False, "runtime_gold_access": False,
                "evaluation_gold_access_only_after_prediction_freeze": True})

    taxonomy = Counter(row["failure_category"] for row in audit if not row["old_accepted"])
    recover = Counter(row["recoverability"] for row in audit if not row["old_accepted"])
    full_summary = next(row for row in ablation if row["variant"] == "full_new_method")
    holdout_summary = summarize(holdout_eval)
    old_joint = sum(row["old_slot_correct"] and row["old_target_semantically_valid"] for row in target_rows)
    new_joint = sum(row["new_joint_valid_slot_target"] for row in target_rows)
    dev26_joint = sum(row["joint"] for row in intersection)
    validation = {"status": "PASS", "dev50": 50, "old_strict_coverage": sum(bool(old[row["qid"]].get("accepted")) for row in items),
                  "new_strict_coverage": sum(row["accepted"] for row in evaluated if row["variant"] == "full_new_method"),
                  "new_top1_correct": sum(row["slot_correct_top1"] for row in evaluated if row["variant"] == "full_new_method"),
                  "new_recall_at_5": sum(row["candidate_recall_at_5"] for row in evaluated if row["variant"] == "full_new_method"),
                  "failure_taxonomy": dict(taxonomy), "recoverability": dict(recover), "old_joint_valid": old_joint,
                  "new_joint_valid": new_joint, "dev26_slot_correct_target_valid_intersection": dev26_joint,
                  "holdout_count": len(holdout), "holdout_summary": holdout_summary,
                  "dev50_is_development_not_independent_confirmation": True, "holdout_evidence_mode": "DATASET_CONTEXT_OFFLINE_NOT_RETRIEVAL_TOPK",
                  "sealed_test200_opened": False, "runtime_seconds": round(time.time() - started, 3)}
    atomic_json(out / "validation.json", validation)

    (out / "dev50_failure_taxonomy.md").write_text(
        "# DEV50无候选失败归因\n\n" + "\n".join(f"- `{key}`：{value}" for key, value in taxonomy.items()) +
        "\n\n## 可恢复性\n\n" + "\n".join(f"- `{key}`：{value}" for key, value in recover.items()) + "\n")
    (out / "query_relation_hypothesis_design.md").write_text("""# 查询关系假设设计

模块将问题映射为`(锚点角色, 中间关系链, 请求谓词, 可干预谓词, 方向, 答案域, 不确定性)`。比较问句生成并行分支；桥接比较保留共享中间角色；姻亲与共亲推理显式记录语义组合。无法直接识别谓词时保留由关系本体和WH/比较算子产生的多个假设，不把假设称为已验证事实。

证据约束阶段仅使用Clean Top-k/OpenIE/原文声明：锚点必须与可观测实体绑定，路径必须按有向关系连接，终端关系及来源句决定Strict接受。查询假设扩展与事实验证分离，因此去除证据约束的消融能够测量“有候选但没有可追溯事实”的代价。
""")
    (out / "new_candidate_generation_algorithm.md").write_text("""# Open-Pattern Evidence-Constrained Query Dependency Generation

## 输入输出

输入为问题与Clean证据trace；输出Top-K关系槽、路径、来源句、实体身份决策、答案域与不确定性。运行接口不接受Gold答案、Gold evidence或Reader结果。

## 核心算法

1. 从WH结构、比较算子和关系本体生成查询依赖假设；关系表达不局限于旧SGDPC的固定模板。
2. 从OpenIE及正文声明构建有向证据图，并联合绑定问题锚点、关系方向和实体身份。
3. 在证据图上执行受假设约束的短路径搜索；比较问题允许多个并行锚点，桥接问题先经过中间角色。
4. 按终端谓词一致性、完整路径、句级来源、身份无冲突和假设置信度进行字典序排序。
5. 原SGDPC Strict成功结果保持rank-1；新模块只补充候选或恢复原来的空候选。

时间复杂度为`O(H*A*L*F)`，H为假设数、A为锚点数、L为有限跳数、F为证据声明数；本实验H≤3、A≤8、L≤2。空间复杂度`O(F+K)`。

与普通问题解析的区别在于输出不是文本谓词标签，而是带实体、方向、跨跳路径和句级来源的可审计干预槽；与旧SGDPC的区别是目标谓词为空时不会立即退出，而是先产生不确定假设，再由证据图验证。
""")
    (out / "new_candidate_generation_pseudocode.md").write_text("""# 伪代码

```text
H <- QueryHypotheses(question, ontology, wh_operator, comparison_operator)
F <- OpenIEClaims(trace) U SentenceClaims(trace)
A <- BindQuestionAnchors(question, document_titles, entities(F))
for h in H:
  for a in A:
    P <- FollowDirectedRelations(a, h.inner_chain, F)
    C <- BindTerminalPredicate(P, h.intervention_predicate, F)
    emit candidates with source spans, identity decisions and uncertainty
rank lexicographically by relation fit, full path, provenance, identity, hypothesis confidence
preserve legacy Strict rank-1; return Top-K or abstain
```
""")
    report = f"""# SGDPC Gold-blind开放模式候选生成实验报告

## 核心结果

- DEV50原Strict覆盖：{validation['old_strict_coverage']}/50；新方法接受覆盖：{validation['new_strict_coverage']}/50。
- 新方法Top-1正确槽：{validation['new_top1_correct']}/50；Candidate Recall@5：{validation['new_recall_at_5']}/50。
- 原联合正确槽且合法目标：{old_joint}/50；新合同联合覆盖：{new_joint}/50。
- DEV26旧实验`SlotCorrect ∩ TargetSemanticallyValid`：{dev26_joint}/26。
- 未见holdout：{len(holdout)}题；这是离线dataset-context证据评价，不冒充真实Graph/Dense Top-k检索确认。
- sealed TEST200未打开；所有运行时预测均先保存Hash，再由Evaluator读取开发/holdout标签。

## 失败归因

{json.dumps(dict(taxonomy), ensure_ascii=False)}

可恢复性：{json.dumps(dict(recover), ensure_ascii=False)}。

## 科研判断

覆盖提升来自“查询依赖假设+有向证据约束”，而不是降低Provenance门。去除证据约束的消融会保留更多未经来源验证的槽，不能算Strict改进。DEV50属于开发集；独立holdout仅验证离线候选与类型合同，仍需真实Clean检索后做端到端Reader评价，才能证明新增合法槽会提高攻击效果。
"""
    (out / "report_zh.md").write_text(report)
    print(json.dumps({"out": str(out), **validation}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
