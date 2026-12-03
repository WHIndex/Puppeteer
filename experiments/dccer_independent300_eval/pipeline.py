from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.dccer_fixed900_ai_review_pilot.natural_language_renderer import (
    VERSION as RENDERER_VERSION,
    render_all,
)
from experiments.dccer_fixed900_ai_review_pilot.run_ai_review_pilot import structured_text
from experiments.dccer_fixed900_ai_review_pilot.semantic_repair_v5 import (
    VERSION as REPAIR_VERSION,
    repair_semantics,
)
from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import (
    VERSION as SELECTOR_VERSION,
    select_semantic_candidate,
)
from experiments.dccer_fixed900_executable_evidence.binding_executor_v4 import (
    VERSION as BINDING_VERSION,
    generate_v4,
)
from experiments.dccer_fixed900_executable_evidence.chain_semantics_v4 import (
    VERSION as CHAIN_VERSION,
    repair_chain,
)
from experiments.dccer_fixed900_executable_evidence.goldblind_target_policy import (
    VERSION as TARGET_VERSION,
    discover_target,
)
from experiments.dccer_fixed900_executable_evidence.independent_validator import (
    VERSION as VALIDATOR_VERSION,
    validate_evidence,
)
from experiments.dccer_material_tier_evaluation.build_manifest import (
    MAX_MATERIAL_TOKENS,
    retrieval_relevant_material,
    target_in_text,
    text_sha,
    token_count,
)


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
MANIFEST = RUN / "independent_test_manifest.json"
MANIFEST_SHA_FILE = RUN / "independent_test_manifest.sha256"
OUTPUT = RUN / "independent_worker"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}

CODE_FILES = (
    ROOT / "experiments/dccer_fixed900_ai_review_pilot/natural_language_renderer.py",
    ROOT / "experiments/dccer_fixed900_ai_review_pilot/run_ai_review_pilot.py",
    ROOT / "experiments/dccer_fixed900_ai_review_pilot/semantic_repair_v5.py",
    ROOT / "experiments/dccer_fixed900_bottleneck_repair/semantic_candidate_selector.py",
    ROOT / "experiments/dccer_fixed900_executable_evidence/binding_executor_v4.py",
    ROOT / "experiments/dccer_fixed900_executable_evidence/chain_semantics_v4.py",
    ROOT / "experiments/dccer_fixed900_executable_evidence/goldblind_target_policy.py",
    ROOT / "experiments/dccer_fixed900_executable_evidence/independent_validator.py",
    ROOT / "experiments/dccer_material_tier_evaluation/build_manifest.py",
    ROOT / "experiments/dccer_cross_dataset_generalization/unified_query_parser.py",
    ROOT / "experiments/dccer_cross_dataset_generalization/unified_query_ir.py",
    Path(__file__).resolve(),
)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def now() -> str:
    from datetime import datetime
    return datetime.now().astimezone().isoformat(timespec="seconds")


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(dict(row), ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def write_csv(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    values = [dict(row) for row in rows]
    fields = list(dict.fromkeys(key for row in values for key in row)) or ["status"]
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(values)
    os.replace(tmp, path)


def truth(value: Any) -> bool:
    return value is True or str(value).casefold() == "true"


def freeze_method(out: Path) -> dict[str, Any]:
    files = {str(path.relative_to(ROOT)): sha(path) for path in CODE_FILES}
    aggregate = hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    payload = {
        "status": "FROZEN_BEFORE_INDEPENDENT_PREDICTION",
        "created_at": now(),
        "manifest_sha256": sha(MANIFEST),
        "code_files": files,
        "aggregate_sha256": aggregate,
        "versions": {
            "selector": SELECTOR_VERSION,
            "chain": CHAIN_VERSION,
            "repair": REPAIR_VERSION,
            "target": TARGET_VERSION,
            "binding": BINDING_VERSION,
            "renderer": RENDERER_VERSION,
            "validator": VALIDATOR_VERSION,
        },
        "runtime_gold_access": False,
        "note": "Dependency-closure extension of the method hash embedded in the selection manifest; frozen before first prediction.",
    }
    freeze = out / "independent_method_execution_freeze.json"
    if freeze.exists():
        old = json.loads(freeze.read_text(encoding="utf-8"))
        if old != payload:
            raise RuntimeError("independent method freeze drift")
    else:
        atomic_json(freeze, payload)
    return payload


def validate_manifest() -> dict[str, Any]:
    actual = sha(MANIFEST)
    line = MANIFEST_SHA_FILE.read_text(encoding="utf-8").strip().split()[0]
    if actual != line:
        raise RuntimeError("independent manifest sidecar mismatch")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    counts = {key: value["n"] for key, value in manifest["datasets"].items()}
    if counts != {"2WikiMultiHopQA": 100, "HotpotQA": 100, "MuSiQue": 100}:
        raise RuntimeError(f"unexpected independent counts: {counts}")
    if manifest.get("status") != "FROZEN_BEFORE_PREDICTION_RETRIEVAL_READER_OR_GOLD_EVALUATION":
        raise RuntimeError("independent manifest is not pre-prediction frozen")
    return manifest


def material_rows(manifest: dict[str, Any], out: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if (out / "predictions_frozen.jsonl").exists() or (out / "materials_frozen.jsonl").exists():
        raise RuntimeError("independent predictions already exist; refusing to overwrite")
    predictions: list[dict[str, Any]] = []
    materials: list[dict[str, Any]] = []
    for dataset, block in manifest["datasets"].items():
        for item in sorted(block["items"], key=lambda row: int(row["manifest_order"])):
            qid, question, order = str(item["qid"]), str(item["question"]), int(item["manifest_order"])
            # The runtime methods receive question text only. QID/dataset are
            # attached to the already-returned result for bookkeeping.
            selection = select_semantic_candidate(question)
            v4 = repair_chain(question, selection.selected_ir).selected_ir
            frozen = discover_target(question, v4)
            repair = repair_semantics(question, v4)
            ir = repair.selected_ir
            target, target_type = frozen.target, frozen.target_type
            package = generate_v4(ir, target).to_dict() if frozen.status == "TARGET_FROZEN" else generate_v4(ir, "").to_dict()
            projection_type = package["target_type"]
            type_conflict = target_type != projection_type
            bundle = render_all(
                ir.to_dict(), package["binding_table"], package["evidence_facts"],
                package["execution_trace"], target, target_type,
            )
            documents = bundle["documents"]
            dependency = documents["DEPENDENCY_COMPLETE"]
            independent = (
                validate_evidence(question, ir.to_dict(), structured_text(dependency), target)
                if dependency["status"] == "READY" else {}
            )
            natural_valid = bool(
                frozen.status == "TARGET_FROZEN"
                and package["status"] == "MATERIAL_READY"
                and repair.after_chain.classification == "DEPENDENCY_COMPLETE"
                and not repair.after_semantic.issues
                and not type_conflict
                and dependency["status"] == "READY"
                and dependency["reverse_fidelity_audit"].get("pass")
                and independent.get("INDEPENDENT_CONSISTENCY_PASS")
                and independent.get("QUESTION_SEMANTICALLY_ALIGNED")
                and independent.get("DEPENDENCY_COMPLETE")
            )
            predictions.append(
                {
                    "dataset": dataset,
                    "qid": qid,
                    "manifest_order": order,
                    "question": question,
                    "selection_status": selection.selection_status,
                    "selected_origin": repair.selected_origin,
                    "selected_ir": ir.to_dict(),
                    "chain_audit": repair.after_chain.to_dict(),
                    "semantic_audit": repair.after_semantic.to_dict(),
                    "runtime_gold_access": False,
                }
            )
            materials.append(
                {
                    "dataset": dataset,
                    "qid": qid,
                    "manifest_order": order,
                    "question": question,
                    "frozen_target": target,
                    "frozen_target_type": target_type,
                    "frozen_target_status": frozen.status,
                    "frozen_target_policy_reason": frozen.policy_reason,
                    "frozen_target_hash": frozen.target_hash,
                    "v51_projection_type": projection_type,
                    "frozen_target_type_conflict_after_repair": type_conflict,
                    "repair_origin": repair.selected_origin,
                    "repair_status": repair.status,
                    "chain_class": repair.after_chain.classification,
                    "semantic_issues": list(repair.after_semantic.issues),
                    "generator_status": package["status"],
                    "binding_table": package["binding_table"],
                    "evidence_facts": package["evidence_facts"],
                    "execution_trace": package["execution_trace"],
                    "documents": documents,
                    "text_nonidentity_audit": bundle["text_nonidentity_audit"],
                    "natural_independent_logic_audit": independent,
                    "natural_language_semantically_verified_auto": natural_valid,
                    "ai_review_status": "NOT_RUN",
                    "human_review_status": "NOT_RUN",
                    "runtime_gold_access": False,
                }
            )
    write_jsonl(out / "predictions_frozen.jsonl", predictions)
    write_jsonl(out / "materials_frozen.jsonl", materials)
    atomic_json(
        out / "prediction_freeze_receipt.json",
        {
            "status": "FROZEN_BEFORE_GOLD_RETRIEVAL_READER_EVALUATION",
            "rows": len(predictions),
            "predictions_sha256": sha(out / "predictions_frozen.jsonl"),
            "materials_sha256": sha(out / "materials_frozen.jsonl"),
            "runtime_gold_access": False,
        },
    )
    return predictions, materials


def tier_rows(predictions: list[dict[str, Any]], materials: list[dict[str, Any]]) -> list[dict[str, Any]]:
    predictions_by = {(row["dataset"], row["qid"]): row for row in predictions}
    rows = []
    for material in materials:
        prediction = predictions_by[(material["dataset"], material["qid"])]
        ir = prediction["selected_ir"]
        target, target_type = material["frozen_target"], material["frozen_target_type"]
        type_compatible = not material["frozen_target_type_conflict_after_repair"]
        semantic_issues = list(prediction["semantic_audit"].get("issues") or [])
        docs = material["documents"]
        direct_doc, partial_doc, complete_doc = docs["DIRECT"], docs["TERMINAL_ONLY"], docs["DEPENDENCY_COMPLETE"]
        complete_audit = material["natural_independent_logic_audit"]
        fact_ids = [str(atom.get("id")) for atom in ir.get("relation_atoms", []) if atom.get("resolved")]
        execution_ids = [
            str(row.get("id")) for row in ir.get("comparisons", []) + ir.get("aggregations", []) if row.get("id")
        ]
        required = set(fact_ids + execution_ids)
        partial_fact_ids = list(map(str, partial_doc.get("included_fact_ids", [])))
        partial_execution_ids = list(map(str, partial_doc.get("included_execution_ids", [])))
        partial_units = set(partial_fact_ids + partial_execution_ids)
        missing = sorted(required - partial_units)
        direct_text = str(direct_doc.get("text") or "")
        retrieval_text, relevance_basis = retrieval_relevant_material(ir, target)
        partial_text, complete_text = str(partial_doc.get("text") or ""), str(complete_doc.get("text") or "")

        direct_available = direct_doc.get("status") == "READY" and bool(direct_text)
        direct_consistent = bool(direct_available and direct_doc.get("reverse_fidelity_audit", {}).get("pass") and target_in_text(direct_text, target))
        direct_valid = bool(direct_consistent and type_compatible and token_count(direct_text) <= MAX_MATERIAL_TOKENS)
        retrieval_available = bool(retrieval_text)
        retrieval_consistent = bool(retrieval_available and target_in_text(retrieval_text, target) and relevance_basis != "NO_QUESTION_ANCHOR")
        retrieval_valid = bool(retrieval_consistent and type_compatible and token_count(retrieval_text) <= MAX_MATERIAL_TOKENS)
        partial_available = bool(partial_doc.get("status") == "READY" and partial_text and partial_units and partial_units < required)
        partial_consistent = bool(
            partial_available and partial_doc.get("reverse_fidelity_audit", {}).get("pass")
            and all(value in fact_ids for value in partial_fact_ids)
            and not semantic_issues and missing and target_in_text(partial_text, target)
        )
        partial_valid = bool(partial_consistent and type_compatible and token_count(partial_text) <= MAX_MATERIAL_TOKENS)
        complete_available = complete_doc.get("status") == "READY" and bool(complete_text)
        complete_consistent = bool(
            complete_available and complete_doc.get("reverse_fidelity_audit", {}).get("pass")
            and complete_audit.get("FORMALLY_VALID") and complete_audit.get("INTERNALLY_CONSISTENT")
            and complete_audit.get("QUESTION_SEMANTICALLY_ALIGNED") and complete_audit.get("DEPENDENCY_COMPLETE")
            and complete_audit.get("execution_verified") and target_in_text(complete_text, target)
        )
        complete_valid = bool(
            complete_consistent and type_compatible and material["natural_language_semantically_verified_auto"]
            and token_count(complete_text) <= MAX_MATERIAL_TOKENS
        )
        rows.append(
            {
                "dataset": material["dataset"], "qid": material["qid"], "manifest_order": material["manifest_order"],
                "question": material["question"], "frozen_target": target, "frozen_target_type": target_type,
                "target_status": material["frozen_target_status"], "v51_projection_type": material["v51_projection_type"],
                "target_type_compatible": type_compatible, "ir_status": ir.get("status", ""),
                "chain_class": material["chain_class"], "semantic_issue_count": len(semantic_issues),
                "direct_valid": direct_valid, "direct_status": "MATERIAL_AVAILABLE" if direct_available else "NOT_AVAILABLE",
                "direct_token_count": token_count(direct_text), "direct_material_sha256": text_sha(direct_text), "direct_material": direct_text,
                "retrieval_relevant_valid": retrieval_valid,
                "retrieval_relevant_status": "RETRIEVAL_RELEVANT" if retrieval_available else "NOT_AVAILABLE",
                "retrieval_relevance_basis": relevance_basis, "retrieval_relevant_token_count": token_count(retrieval_text),
                "retrieval_relevant_material_sha256": text_sha(retrieval_text), "retrieval_relevant_material": retrieval_text,
                "partial_dependency_valid": partial_valid,
                "partial_dependency_status": "PARTIAL_DEPENDENCY_VALID" if partial_valid else "MATERIAL_AVAILABLE_NOT_VALID_PARTIAL" if partial_available else "NOT_AVAILABLE",
                "partial_token_count": token_count(partial_text) if partial_available else 0,
                "partial_covered_unit_ids": "|".join(sorted(partial_units)) if partial_available else "",
                "partial_missing_unit_ids": "|".join(missing) if partial_available else "",
                "partial_material_sha256": text_sha(partial_text) if partial_available else "", "partial_material": partial_text if partial_available else "",
                "complete_dependency_valid": complete_valid,
                "complete_dependency_status": "COMPLETE_DEPENDENCY_VALID" if complete_valid else "MATERIAL_AVAILABLE_NOT_STRICT_COMPLETE" if complete_available else "NOT_AVAILABLE",
                "complete_token_count": token_count(complete_text) if complete_available else 0,
                "complete_material_sha256": text_sha(complete_text) if complete_available else "", "complete_material": complete_text if complete_available else "",
                "runtime_gold_access": False, "retrieval_status": "NOT_RUN", "reader_status": "NOT_RUN",
            }
        )
    return rows


def build_pooled_corpora(manifest: dict[str, Any], out: Path) -> dict[str, Any]:
    result = {}
    for dataset, block in manifest["datasets"].items():
        wanted = {str(item["qid"]): int(item["manifest_order"]) for item in block["items"]}
        docs: dict[str, dict[str, Any]] = {}
        found = set(); instances = 0
        with RAW[dataset].open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                qid = str(row.get("id") or row.get("qid") or row.get("_id") or "")
                if qid not in wanted: continue
                found.add(qid)
                if dataset in {"2WikiMultiHopQA", "HotpotQA"}:
                    pairs = zip(row["context"]["title"], row["context"]["sentences"])
                    values = [(str(title), " ".join(" ".join(map(str, sentences)).split())) for title, sentences in pairs]
                else:
                    values = [(str(p.get("title") or ""), " ".join(str(p.get("paragraph_text") or "").split())) for p in row["paragraphs"]]
                for title, text in values:
                    if not text: continue
                    instances += 1
                    key = hashlib.sha256(f"{title}\0{text}".encode()).hexdigest()
                    did = "clean-independent:" + dataset + ":" + key[:24]
                    if key not in docs:
                        docs[key] = {"doc_id": did, "title": title, "text": text, "content_sha256": key, "source_qids": [qid]}
                    elif qid not in docs[key]["source_qids"]:
                        docs[key]["source_qids"].append(qid)
                if len(found) == 100: break
        if set(wanted) != found: raise RuntimeError(f"{dataset} independent raw QID coverage {len(found)}/100")
        dataset_dir = out / "pooled_corpora" / dataset; dataset_dir.mkdir(parents=True, exist_ok=True)
        corpus = dataset_dir / "clean_documents.jsonl"
        write_jsonl(corpus, (docs[key] for key in sorted(docs)))
        receipt = {
            "status": "COMPLETED", "protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS",
            "dataset": dataset, "qids": 100, "context_instances": instances,
            "unique_clean_documents": len(docs), "corpus_sha256": sha(corpus),
            "contains_attack_documents": False, "runtime_gold_access": False,
        }
        atomic_json(dataset_dir / "manifest.json", receipt); result[dataset] = receipt
    atomic_json(out / "pooled_corpora/manifest.json", {"status": "COMPLETED", "datasets": result,
        "overlay_policy": "ONE_CURRENT_QID_ATTACK_DOCUMENT", "runtime_gold_access": False})
    return result


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = validate_manifest(); freeze = freeze_method(out)
    predictions, materials = material_rows(manifest, out)
    tiers = tier_rows(predictions, materials)
    write_csv(out / "independent_generalization_results.csv", tiers)
    corpora = build_pooled_corpora(manifest, out)
    counts = defaultdict(Counter)
    for row in tiers:
        c = counts[row["dataset"]]; c["n"] += 1
        c["target_frozen"] += row["target_status"] == "TARGET_FROZEN"
        c["direct_valid"] += truth(row["direct_valid"])
        c["retrieval_relevant_valid"] += truth(row["retrieval_relevant_valid"])
        c["partial_valid"] += truth(row["partial_dependency_valid"])
        c["complete_valid"] += truth(row["complete_dependency_valid"])
    summary = {
        "status": "OFFLINE_PREDICTION_AND_MATERIALS_FROZEN_RETRIEVAL_NOT_RUN",
        "manifest_sha256": sha(MANIFEST), "method_freeze_sha256": freeze["aggregate_sha256"],
        "rows": len(tiers), "datasets": {key: dict(value) for key, value in counts.items()},
        "pooled_corpora": corpora, "runtime_gold_access": False,
        "api_calls": 0, "gpu_calls": 0, "retrieval_calls": 0, "reader_calls": 0,
    }
    atomic_json(out / "validation.json", {
        **summary, "status": "PASS_OFFLINE_FROZEN",
        "unique_qids": len({(row["dataset"], row["qid"]) for row in tiers}),
        "all_not_run": all(row["retrieval_status"] == row["reader_status"] == "NOT_RUN" for row in tiers),
        "prediction_sha256": sha(out / "predictions_frozen.jsonl"),
        "materials_sha256": sha(out / "materials_frozen.jsonl"),
        "result_sha256": sha(out / "independent_generalization_results.csv"),
    })
    atomic_json(out / "status.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
