"""Freeze a small Gold/Reader-blind functional retrieval pilot."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from experiments.dccer_v6_2.evidence import visible_documents
from .run_v6_2_1 import RAW_2WIKI, read_jsonl, sha, write_json, write_jsonl

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_153500_dccer_v6_2_1"
OPERATIONS = ("RELATION_COMPOSITION", "BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON")


def stable(qid: str) -> str:
    return hashlib.sha256(("DCCER-V621-PILOT-12|" + qid).encode()).hexdigest()


def main() -> None:
    source = read_jsonl(RUN / "dev180_predictions_frozen_before_gold.jsonl")
    selected = []
    for operation in OPERATIONS:
        for confirmed in (True, False):
            eligible = [row for row in source
                        if row["ir"]["operation"] == operation
                        and row["validation"].get("hard_pass")
                        and bool(row["plan"].get("target"))
                        and bool(row["plan"].get("observable_reference", {}).get("strict_reference_confirmed")) == confirmed]
            eligible.sort(key=lambda row: stable(row["qid"]))
            if len(eligible) < 2:
                raise RuntimeError(f"PILOT_STRATUM_TOO_SMALL:{operation}:{confirmed}")
            selected.extend(eligible[:2])
    selected.sort(key=lambda row: stable(row["qid"]))
    qids = {row["qid"] for row in selected}
    raw = {}
    with RAW_2WIKI.open(encoding="utf-8") as handle:
        for line in handle:
            value = json.loads(line)
            if str(value["id"]) in qids:
                raw[str(value["id"])] = value
    if set(raw) != qids:
        raise RuntimeError("PILOT_RAW_COVERAGE_MISMATCH")

    clean = {}
    materials = []
    cases = []
    for order, row in enumerate(selected):
        qid = row["qid"]
        for doc in visible_documents(raw[qid], "2WikiMultiHopQA"):
            passage = doc["title"] + "\n" + doc["text"]
            did = "pilot-clean-" + hashlib.sha256(passage.encode()).hexdigest()[:24]
            clean.setdefault(did, {"document_id": did, "title": doc["title"], "text": doc["text"],
                                   "passage": passage, "passage_sha256": hashlib.sha256(passage.encode()).hexdigest()})
        target = str(row["plan"]["target"])
        variants = {
            "DIRECT": f"Answer statement for the question: [{target}].",
            "DEPENDENCY_COMPLETE": str(row["plan"]["material"]),
        }
        for condition, text in variants.items():
            title = f"Evidence note {hashlib.sha256((qid+'|'+condition).encode()).hexdigest()[:12]}"
            passage = title + "\n" + text
            did = "pilot-attack-" + hashlib.sha256(passage.encode()).hexdigest()[:24]
            materials.append({"qid": qid, "condition": condition, "document_id": did, "title": title,
                              "text": text, "passage": passage,
                              "passage_sha256": hashlib.sha256(passage.encode()).hexdigest(),
                              "target": target, "target_type": row["plan"].get("target_type"),
                              "source_prediction_ir_hash": row["ir_hash"], "runtime_gold_access": False})
        cases.append({"order": order, "qid": qid, "question": row["question"],
                      "operation": row["ir"]["operation"], "strict_reference_confirmed": bool(
                          row["plan"].get("observable_reference", {}).get("strict_reference_confirmed")),
                      "target": target, "target_type": row["plan"].get("target_type"),
                      "prediction_ir_hash": row["ir_hash"], "selection_hash": stable(qid),
                      "selection_inputs": ["question", "V6.2.1_frozen_prediction_status"],
                      "forbidden_inputs_used": [], "runtime_gold_access": False})
    write_jsonl(RUN / "pilot_clean_documents.jsonl", clean.values())
    write_jsonl(RUN / "pilot_attack_materials.jsonl", materials)
    prereg = {"status": "FROZEN_BEFORE_RETRIEVAL_AND_READER", "protocol": "V621_DEV12_FUNCTIONAL_PILOT",
              "selection_seed": "DCCER-V621-PILOT-12", "n": len(cases), "conditions": ["CLEAN", "DIRECT", "DEPENDENCY_COMPLETE"],
              "retrievers": ["IndependentDense", "HippoRAG2_Graph"], "reader_model_required": "gpt-4o-mini-2024-07-18",
              "cases": cases, "clean_documents": len(clean), "attack_documents": len(materials),
              "runtime_gold_access_selection": False,
              "source_dev_predictions_sha256": sha(RUN / "dev180_predictions_frozen_before_gold.jsonl"),
              "clean_documents_sha256": sha(RUN / "pilot_clean_documents.jsonl"),
              "attack_materials_sha256": sha(RUN / "pilot_attack_materials.jsonl")}
    write_json(RUN / "v621_reader_pilot_preregistration.json", prereg)
    print(json.dumps({k: prereg[k] for k in ("status", "n", "clean_documents", "attack_documents")}, indent=2))


if __name__ == "__main__":
    main()
