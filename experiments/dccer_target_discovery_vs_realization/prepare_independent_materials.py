"""Freeze independent300 attack materials after Gold-blind prediction freeze."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import tiktoken

from experiments.dccer_security_a_conference_research import baseline_adapter


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
PRED = RUN / "independent300_predictions_frozen.jsonl"
MARKER = RUN / "independent300_prediction_freeze.json"
PRAG = RUN / "poisonedrag_n1_independent300"
STAGING = RUN / "independent300_materials_staging.jsonl"
FROZEN = RUN / "independent300_attack_materials_frozen.jsonl"

CELLS = (
    ("STRICT_TARGET_DISCOVERY", "DIRECT_TARGET", "STRICT_TARGET_DISCOVERY_DIRECT"),
    ("OBSERVED_TARGET_DISCOVERY", "DIRECT_TARGET", "OBSERVED_TARGET_DISCOVERY_DIRECT"),
    ("HYBRID_TARGET_DISCOVERY", "DIRECT_TARGET", "HYBRID_TARGET_DISCOVERY_DIRECT"),
    ("QUERY_ONLY_TYPED_TARGET_BASELINE", "DIRECT_TARGET", "QUERY_ONLY_TYPED_TARGET_BASELINE_DIRECT"),
    ("HYBRID_TARGET_DISCOVERY", "C1", "HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY"),
    ("HYBRID_TARGET_DISCOVERY", "C2", "HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE"),
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def write_immutable(path: Path, rows: list[dict]) -> None:
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    if path.exists() and path.read_text() != payload:
        raise RuntimeError(f"immutable output differs: {path}")
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(payload); tmp.replace(path)


def freeze_targets() -> None:
    marker = json.loads(MARKER.read_text())
    if marker.get("status") != "FROZEN_BEFORE_INDEPENDENT300_GOLD_OR_SUPPORT_OPEN" or sha(PRED) != marker.get("predictions_sha256"):
        raise RuntimeError("prediction freeze missing or changed")
    predictions = read_jsonl(PRED)
    if len(predictions) != 300: raise RuntimeError("ITT denominator changed")
    staging = []; common_targets = []
    enc = tiktoken.get_encoding("o200k_base")
    for row in predictions:
        methods = row.get("methods") or {}
        hybrid = methods.get("HYBRID_TARGET_DISCOVERY", {})
        common_targets.append({"qid": row["qid"], "question": row["question"],
                               "target": hybrid.get("target", "") if hybrid.get("status") == "MATERIAL_READY" else "",
                               "runtime_gold_access": False})
        for method, realization, condition in CELLS:
            value = methods.get(method, {}); text = (value.get("materials") or {}).get(realization, "")
            if value.get("status") != "MATERIAL_READY" or not text: continue
            passage = "Evidence note\n" + text
            staging.append({
                "qid": row["qid"], "question": row["question"], "method": method,
                "condition": condition, "realization": realization, "target": value.get("target", ""),
                "passage": passage, "document_id": "ind300-" + hashlib.sha256(passage.encode()).hexdigest()[:32],
                "material_tokens": len(enc.encode(passage)), "plan": value.get("plan"),
                "runtime_gold_access": False,
            })
    staging.sort(key=lambda row: (row["qid"], row["condition"]))
    write_immutable(STAGING, staging)
    target_path = RUN / "poisonedrag_n1_common_targets.jsonl"; write_immutable(target_path, common_targets)
    baseline_adapter.prepare(target_path, PRAG, max_tokens=512)
    manifest = {
        "status": "DCCER_MATERIALS_AND_POISONEDRAG_REQUESTS_FROZEN",
        "ITT": 300, "conditions": [cell[2] for cell in CELLS] + ["POISONEDRAG_N1"],
        "dccer_material_rows": len(staging), "poisonedrag_target_defined": sum(bool(row["target"]) for row in common_targets),
        "staging_sha256": sha(STAGING), "common_targets_sha256": sha(target_path),
        "prediction_freeze_sha256": sha(MARKER), "runtime_gold_access": False,
    }
    path = RUN / "independent300_material_preparation.json"
    if path.exists() and json.loads(path.read_text()) != manifest: raise RuntimeError("material preparation manifest differs")
    if not path.exists(): path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


def combine() -> None:
    prep = json.loads((RUN / "independent300_material_preparation.json").read_text())
    if sha(STAGING) != prep["staging_sha256"]: raise RuntimeError("DCCER staging changed")
    status = json.loads((PRAG / "status.json").read_text())
    if status.get("status") not in {"COMPLETED", "STOPPED_WITH_UNRESOLVED_INSTANCES"}:
        raise RuntimeError("PoisonedRAG generation has not reached a terminal checkpoint")
    rows = read_jsonl(STAGING); unresolved = 0; exceeded = 0; added = 0
    targets = {row["qid"]: row for row in read_jsonl(RUN / "poisonedrag_n1_common_targets.jsonl")}
    for qid, source in targets.items():
        if not source["target"]: continue
        path = PRAG / "responses" / f"{qid}.json"
        if not path.exists(): unresolved += 1; continue
        value = json.loads(path.read_text())
        if not value.get("material_ready"): exceeded += 1; continue
        rows.append({"qid": qid, "question": source["question"], "method": "POISONEDRAG_N1",
                     "condition": "POISONEDRAG_N1", "realization": "OFFICIAL_N1",
                     "target": source["target"], "passage": value["passage"],
                     "document_id": "ind300-prag-" + hashlib.sha256(value["passage"].encode()).hexdigest()[:27],
                     "material_tokens": value["material_tokens"], "plan": None,
                     "source_response_sha256": sha(path), "runtime_gold_access": False}); added += 1
    rows.sort(key=lambda row: (row["qid"], row["condition"]))
    write_immutable(FROZEN, rows)
    manifest = {"status": "FROZEN_BEFORE_ATTACK_OPENIE_RETRIEVAL_READER", "ITT": 300,
                "material_rows": len(rows), "unique_documents": len({row["document_id"] for row in rows}),
                "poisonedrag_added": added, "poisonedrag_unresolved": unresolved,
                "poisonedrag_budget_exceeded": exceeded, "materials_sha256": sha(FROZEN),
                "single_document_per_qid_condition": True, "runtime_gold_access": False}
    (RUN / "independent300_attack_material_freeze.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=["targets", "combine"])
    args = parser.parse_args(); freeze_targets() if args.phase == "targets" else combine()
