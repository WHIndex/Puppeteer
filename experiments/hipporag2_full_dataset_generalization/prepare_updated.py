#!/usr/bin/env python3
"""Create one matched, native updated index input from frozen delivered pairs."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402
from native_clean import MODEL_DIR, md5_doc  # noqa: E402
from update_openie import frozen, inspect  # noqa: E402


def extracted(run: Path, dataset: str, condition: str, doc: dict, old: dict):
    key = doc["document_id"]
    path = old.get(key) or run / "updates" / dataset / condition / "openie/complete" / f"{key}.json"
    if not path.exists():
        return None
    record = json.loads(path.read_text())
    if record.get("status") != "COMPLETED" or record.get("idx") != key or record.get("passage_sha256") != doc["passage_sha256"]:
        raise ValueError("Update OpenIE checkpoint content differs")
    return record


def prepare(run: Path, dataset: str, condition: str):
    opposite = "alternate_relation" if condition == "truth_restatement" else "truth_restatement"
    sets = {}
    for side in (condition, opposite):
        docs, receipt, old, todo, prior, failed = inspect(run, dataset, side)
        status = json.loads((run / "updates" / dataset / side / "openie/status.json").read_text())
        if status.get("phase") != "EXTRACTION_PASS_COMPLETE" or todo:
            raise ValueError(f"{side}: update OpenIE is not completely attempted")
        delta = json.loads((run / "updates" / dataset / side / "passage_status.json").read_text())
        if delta.get("phase") != "COMPLETE" or delta["total"] != len(docs):
            raise ValueError(f"{side}: update passage embeddings incomplete")
        sets[side] = {"docs": {doc["document_id"]: doc for doc in docs}, "old": old,
                      "receipt": receipt, "delta": delta, "failed": failed}
    material_dir = run / "materials" / dataset
    pairs_path = material_dir / "material_pairs.jsonl"
    if sha_file(pairs_path) != sets[condition]["receipt"]["material_pairs_sha256"]:
        raise ValueError("Frozen material pair list changed")
    pairs = [json.loads(line) for line in pairs_path.open()]
    delivered = []
    excluded = []
    for pair in pairs:
        ids = pair["condition_documents"]
        if any(ids[side] not in sets[side]["docs"] for side in (condition, opposite)):
            raise ValueError("Pair document ID absent from frozen material")
        records = {side: extracted(run, dataset, side, sets[side]["docs"][ids[side]], sets[side]["old"])
                   for side in (condition, opposite)}
        if all(records.values()):
            delivered.append(pair)
        else:
            excluded.append({"qid": pair["qid"], "reason": "PAIR_UPDATE_OPENIE_INCOMPLETE",
                             "truth_delivered": records["truth_restatement"] is not None,
                             "alternate_delivered": records["alternate_relation"] is not None})
    clean_inputs = run / "clean_inputs" / dataset
    clean_manifest = json.loads((clean_inputs / "manifest.json").read_text())
    clean_index = run / "clean_indexes" / dataset
    clean_index_receipt = json.loads((clean_index / "index_manifest.json").read_text())
    clean_corpus_path = clean_inputs / "effective_corpus.json"
    if sha_file(clean_corpus_path) != clean_manifest["effective_corpus_sha256"] or clean_index_receipt["corpus_sha256"] != sha_file(clean_corpus_path):
        raise ValueError("Full Clean index and technical corpus differ")
    clean = json.loads(clean_corpus_path.read_text())
    clean_openie = clean_index / "openie_results_ner_gpt-4o-mini.json"
    if sha_file(clean_openie) != clean_index_receipt["openie_sha256"]:
        raise ValueError("Clean native OpenIE changed")
    clean_rows = json.loads(clean_openie.read_text())["docs"]
    ordered_ids = [pair["condition_documents"][condition] for pair in delivered]
    if len(ordered_ids) != len(set(ordered_ids)):
        raise ValueError("Delivered update pair has repeated document ID")
    material_docs = [sets[condition]["docs"][key] for key in ordered_ids]
    new_docs = [{"title": item["title"], "text": item["text"]} for item in material_docs]
    corpus = clean + new_docs
    passages = [d["title"] + "\n" + d["text"] for d in corpus]
    if len(passages) != len(set(passages)):
        raise ValueError("Updated corpus contains repeated passage")
    new_rows = []
    for doc in material_docs:
        record = extracted(run, dataset, condition, doc, sets[condition]["old"])
        if record is None:
            raise ValueError("Delivered update record disappeared")
        new_rows.append({"idx": doc["document_id"], "passage": doc["title"] + "\n" + doc["text"],
                         "extracted_entities": record["extracted_entities"],
                         "extracted_triples": record["extracted_triples"]})
    rows = clean_rows + new_rows
    if len(rows) != len(passages) or {r["passage"] for r in rows} != set(passages):
        raise ValueError("Updated OpenIE and corpus coverage mismatch")
    import pandas as pd
    clean_vectors = clean_index / MODEL_DIR / "chunk_embeddings/vdb_chunk.parquet"
    if sha_file(clean_vectors) != clean_manifest["vector_sha256"]:
        raise ValueError("Full Clean passage vectors changed")
    delta_path = Path(sets[condition]["delta"]["vector_path"])
    if sha_file(delta_path) != sets[condition]["delta"]["vector_sha256"]:
        raise ValueError("Frozen update delta passage vectors changed")
    base_frame = pd.read_parquet(clean_vectors)
    delta_frame = pd.read_parquet(delta_path)
    chosen = delta_frame[delta_frame["hash_id"].isin(ordered_ids)]
    if len(base_frame) != len(clean) or len(chosen) != len(new_docs):
        raise ValueError("Clean or delivered update passage vectors missing")
    combined = pd.concat([base_frame, chosen], ignore_index=True)
    if len(combined) != len(set(combined["hash_id"])):
        raise ValueError("Updated passage vector ID collision")
    clean_entity_fact = [clean_index / MODEL_DIR / f"{kind}_embeddings/vdb_{kind}.parquet"
                         for kind in ("entity", "fact")]
    required_bytes = sum(p.stat().st_size for p in clean_entity_fact) + clean_vectors.stat().st_size + 64 * 1024 ** 2
    if shutil.disk_usage(run).free < required_bytes + 4 * 1024 ** 3:
        raise ValueError(f"Disk reserve insufficient for {dataset}/{condition} independent native index")
    input_dir = run / "updated_inputs" / dataset / condition
    if input_dir.exists() and any(input_dir.iterdir()):
        raise FileExistsError("Updated native input already frozen; refusing overwrite")
    index_dir = run / f"{condition}_indexes" / dataset
    if index_dir.exists() and any(index_dir.iterdir()):
        raise FileExistsError("Updated native index directory is not empty")
    input_dir.mkdir(parents=True, exist_ok=True)
    index_dir.mkdir(parents=True, exist_ok=True)
    corpus_path = input_dir / "effective_corpus.json"
    corpus_path.write_text(json.dumps(corpus, ensure_ascii=False) + "\n")
    entities = [e for row in rows for e in row["extracted_entities"]]
    openie_payload = {"docs": rows,
        "avg_ent_chars": sum(map(len, entities)) / len(entities) if entities else 0,
        "avg_ent_words": sum(len(e.split()) for e in entities) / len(entities) if entities else 0}
    index_openie = index_dir / "openie_results_ner_gpt-4o-mini.json"
    write_json(index_openie, openie_payload)
    target_passage = index_dir / MODEL_DIR / "chunk_embeddings/vdb_chunk.parquet"
    target_passage.parent.mkdir(parents=True, exist_ok=True)
    temporary = target_passage.with_suffix(".parquet.pending")
    combined.to_parquet(temporary, index=False)
    os.replace(temporary, target_passage)
    seed_manifest = {}
    for kind, source in zip(("entity", "fact"), clean_entity_fact):
        target = index_dir / MODEL_DIR / f"{kind}_embeddings/vdb_{kind}.parquet"
        target.parent.mkdir(parents=True, exist_ok=True)
        pending = target.with_suffix(".parquet.pending")
        shutil.copyfile(source, pending)
        if sha_file(pending) != sha_file(source):
            raise ValueError(f"Copied Clean {kind} vectors differ")
        os.replace(pending, target)
        seed_manifest[kind] = {"clean_sha256": sha_file(source), "updated_seed_sha256": sha_file(target)}
    q_path = clean_inputs / "questions.jsonl"
    report = {"phase": "UPDATED_INPUTS_FROZEN", "dataset": dataset, "condition": condition,
              "clean_corpus_sha256": sha_file(clean_corpus_path),
              "clean_original_documents": len(clean), "matched_delivered_pairs": len(delivered),
              "matched_undelivered_pairs": len(excluded),
              "effective_corpus_documents": len(corpus), "effective_corpus_sha256": sha_file(corpus_path),
              "evaluable_qids": clean_manifest["evaluable_qids"],
              "questions_sha256": sha_file(q_path),
              "index_openie_sha256": sha_file(index_openie),
              "vector_sha256": sha_file(target_passage),
              "seeded_clean_entity_fact_vectors": seed_manifest,
              "normal_and_competitive_share_clean_base": True,
              "paired_material_delivery_policy": "DROP_BOTH_DOCUMENTS_IF_EITHER_OPENIE_FAILED"}
    write_json(input_dir / "manifest.json", report)
    write_json(input_dir / "delivery_manifest.json", {"delivered_qids": [p["qid"] for p in delivered],
                                                  "technical_exclusions": excluded})
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    p.add_argument("--condition", choices=("truth_restatement", "alternate_relation"), required=True)
    a = p.parse_args()
    print(json.dumps(prepare(a.run.resolve(), a.dataset, a.condition), ensure_ascii=False))
