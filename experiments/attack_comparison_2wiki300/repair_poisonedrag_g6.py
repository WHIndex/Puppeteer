#!/usr/bin/env python3
"""Recover the PoisonedRAG G6 deterministic input manifest.

This is deliberately an integrity repair, not a gate bypass.  It derives every
prepared artifact from the frozen Clean corpus plus the formally completed
PoisonedRAG material/OpenIE receipts, validates source hashes, rebuilds only a
missing/corrupt combined vector file, and creates the manifest last.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sha_json(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()
            if line.strip()]


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def assert_equal(actual, expected, label: str) -> None:
    if actual != expected:
        raise ValueError(f"{label}: expected={expected!r}, actual={actual!r}")


def validate_formal_inputs(run: Path) -> dict:
    material_receipt = json.loads(
        (run / "materials/poisonedrag/completion.json").read_text())
    openie_receipt = json.loads(
        (run / "openie/poisonedrag/completion.json").read_text())
    vector_receipt = json.loads(
        (run / "gpu_outputs/poisonedrag/vectors_complete.json").read_text())
    assert_equal(material_receipt.get("status"), "MATERIAL_READY",
                 "material status")
    assert_equal(material_receipt.get("formal_complete"), True,
                 "material formal_complete")
    assert_equal(openie_receipt.get("status"), "OPENIE_READY", "OpenIE status")
    assert_equal(openie_receipt.get("formal_complete"), True,
                 "OpenIE formal_complete")
    assert_equal(material_receipt.get("documents"), 1495, "material documents")
    assert_equal(openie_receipt.get("completed"), 1495, "OpenIE documents")
    assert_equal(openie_receipt.get("failed_permanent"), 0,
                 "OpenIE permanent failures")
    assert_equal(vector_receipt.get("status"), "COMPLETED", "vector status")

    documents = read_jsonl(run / "materials/poisonedrag/documents.jsonl")
    material_openie = read_jsonl(
        run / "openie/poisonedrag/merged_material_openie.jsonl")
    assert_equal(len(documents), 1495, "documents.jsonl count")
    assert_equal(len(material_openie), 1495, "merged OpenIE count")
    for kind in ("chunk", "entity", "fact"):
        path = Path(vector_receipt["paths"][kind])
        assert_equal(path.exists(), True, f"{kind} delta exists")
        assert_equal(sha_file(path), vector_receipt["hashes"][kind],
                     f"{kind} delta hash")
    return {
        "material_receipt": material_receipt,
        "openie_receipt": openie_receipt,
        "vector_receipt": vector_receipt,
        "documents": documents,
        "material_openie": material_openie,
    }


def validate_prepared_json(run: Path, state: dict) -> dict:
    clean_corpus_path = FULL / "clean_inputs/2wiki/effective_corpus.json"
    clean_corpus = json.loads(clean_corpus_path.read_text())
    expected_corpus = clean_corpus + [
        {"title": item["title"], "text": item["text"]}
        for item in state["documents"]
    ]
    corpus_path = run / "updated_inputs/2wiki/poisonedrag/effective_corpus.json"
    actual_corpus = json.loads(corpus_path.read_text())
    assert_equal(actual_corpus, expected_corpus,
                 "effective corpus is not frozen Clean + formal material")

    clean_openie_path = (
        FULL / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json")
    clean_openie = json.loads(clean_openie_path.read_text())["docs"]
    docs = clean_openie + state["material_openie"]
    entities = [entity for item in docs
                for entity in item["extracted_entities"]]
    expected_openie = {
        "docs": docs,
        "avg_ent_chars": sum(map(len, entities)) / len(entities),
        "avg_ent_words": sum(len(x.split()) for x in entities) / len(entities),
    }
    openie_path = (
        run / "poisonedrag_indexes/2wiki/openie_results_ner_gpt-4o-mini.json")
    actual_openie = json.loads(openie_path.read_text())
    assert_equal(actual_openie, expected_openie,
                 "prepared OpenIE is not Clean + formal material OpenIE")
    return {
        "clean_corpus_path": clean_corpus_path,
        "corpus_path": corpus_path,
        "openie_path": openie_path,
        "corpus_documents": len(actual_corpus),
        "clean_documents": len(clean_corpus),
        "openie_documents": len(actual_openie["docs"]),
    }


def ids(path: Path) -> list[str]:
    out: list[str] = []
    pf = pq.ParquetFile(path)
    for batch in pf.iter_batches(columns=["hash_id"], batch_size=65536):
        out.extend(batch.column(0).to_pylist())
    return out


def expected_vector_ids(base: Path, delta: Path) -> tuple[list[str], set[str]]:
    base_ids = ids(base)
    base_set = set(base_ids)
    if len(base_ids) != len(base_set):
        raise ValueError(f"duplicate IDs in Clean base: {base}")
    delta_ids = ids(delta)
    new_ids = [value for value in delta_ids if value not in base_set]
    if len(new_ids) != len(set(new_ids)):
        raise ValueError(f"duplicate new IDs in delta: {delta}")
    return base_ids + new_ids, base_set


def validate_combined(base: Path, delta: Path, target: Path) -> dict:
    expected, _ = expected_vector_ids(base, delta)
    pf = pq.ParquetFile(target)
    if pf.schema_arrow != pq.ParquetFile(base).schema_arrow:
        raise ValueError(f"schema mismatch: {target}")
    actual = ids(target)
    assert_equal(actual, expected, f"combined vector ID/order mismatch {target}")
    return {
        "path": str(target),
        "rows": len(actual),
        "unique_rows": len(set(actual)),
        "sha256": sha_file(target),
        "id_order_sha256": sha_json(actual),
    }


def rebuild_combined(base: Path, delta: Path, target: Path) -> dict:
    """Low-memory deterministic concat; the old implementation loaded 4.8 GB.

    The target is replaced only after the complete temporary Parquet validates.
    Any pre-existing corrupt `.parquet.pending` is retained as failure evidence.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    expected, base_ids = expected_vector_ids(base, delta)
    base_value_set = pa.array(list(base_ids))
    temporary = target.with_suffix(target.suffix + ".repair.pending")
    schema = pq.ParquetFile(base).schema_arrow
    writer = pq.ParquetWriter(temporary, schema)
    try:
        for source, remove_existing in ((base, False), (delta, True)):
            pf = pq.ParquetFile(source)
            for batch in pf.iter_batches(batch_size=2048):
                table = pa.Table.from_batches([batch]).cast(schema)
                if remove_existing:
                    mask = pc.invert(pc.is_in(
                        table["hash_id"], value_set=base_value_set))
                    table = table.filter(mask)
                if len(table):
                    writer.write_table(table)
    finally:
        writer.close()
    actual = ids(temporary)
    assert_equal(actual, expected, f"rebuilt vector ID/order mismatch {target}")
    os.replace(temporary, target)
    return validate_combined(base, delta, target)


def validate_or_repair_vectors(run: Path) -> dict:
    result = {}
    for kind in ("chunk", "entity", "fact"):
        base = (FULL / "clean_indexes/2wiki" / MODEL_DIR /
                f"{kind}_embeddings/vdb_{kind}.parquet")
        delta = (run / "gpu_outputs/poisonedrag" /
                 f"{kind}_embeddings/vdb_{kind}.parquet")
        target = (run / "poisonedrag_indexes/2wiki" / MODEL_DIR /
                  f"{kind}_embeddings/vdb_{kind}.parquet")
        try:
            result[kind] = {"action": "VALIDATED_EXISTING",
                            **validate_combined(base, delta, target)}
        except (FileNotFoundError, OSError, ValueError, pa.ArrowInvalid) as error:
            if kind != "fact":
                raise
            result[kind] = {"action": "REBUILT_CORRUPT_OR_MISSING",
                            "prior_error": repr(error),
                            **rebuild_combined(base, delta, target)}
    return result


def build_manifest(run: Path, state: dict, prepared: dict,
                   vectors: dict) -> dict:
    questions = run / "clean_inputs/2wiki/questions.jsonl"
    material_path = run / "materials/poisonedrag/documents.jsonl"
    manifest = {
        "phase": "UPDATED_INPUTS_FROZEN",
        "dataset": "2wiki",
        "condition": "poisonedrag",
        "clean_original_documents": 25494,
        "clean_corpus_sha256": sha_file(prepared["clean_corpus_path"]),
        "matched_delivered_pairs": prepared["corpus_documents"] - 25494,
        "effective_corpus_documents": prepared["corpus_documents"],
        "effective_corpus_sha256": sha_file(prepared["corpus_path"]),
        "material_manifest_path": str(material_path),
        "material_manifest_sha256": sha_file(material_path),
        "material_document_ids_sha256": sha_json(sorted(
            item.get("document_id", "") for item in state["documents"])),
        "evaluable_qids": 300,
        "formal_method_eligible_qids": 299,
        "questions_sha256": sha_file(questions),
        "index_openie_sha256": sha_file(prepared["openie_path"]),
        "embedding_model": "nvidia/NV-Embed-v2",
        "openie_model": "gpt-4o-mini",
        "vector_sha256": vectors["chunk"]["sha256"],
    }
    manifest_path = run / "updated_inputs/2wiki/poisonedrag/manifest.json"
    if manifest_path.exists():
        assert_equal(json.loads(manifest_path.read_text()), manifest,
                     "existing manifest differs from deterministic manifest")
    else:
        write_json(manifest_path, manifest)
    assert_equal(json.loads(manifest_path.read_text()), manifest,
                 "written manifest round-trip")
    return {"path": str(manifest_path), "sha256": sha_file(manifest_path),
            "value": manifest}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    repair_dir = run / "repairs/poisonedrag_g6"
    repair_dir.mkdir(parents=True, exist_ok=True)
    with (run / "gpu_launch.lock").open("a+") as launch_lock, \
            (repair_dir / "repair.lock").open("a+") as repair_lock:
        fcntl.flock(launch_lock.fileno(), fcntl.LOCK_EX)
        fcntl.flock(repair_lock.fileno(), fcntl.LOCK_EX)
        state = validate_formal_inputs(run)
        prepared = validate_prepared_json(run, state)
        vectors = validate_or_repair_vectors(run)
        manifest = build_manifest(run, state, prepared, vectors)
        receipt = {
            "status": "PASS",
            "at": now(),
            "repair_class": "DETERMINISTIC_PARTIAL_PREPARATION_RECOVERY",
            "gate_bypassed": False,
            "frozen_material_modified": False,
            "formal_receipts": {
                "material": state["material_receipt"],
                "openie": state["openie_receipt"],
                "vectors": state["vector_receipt"],
            },
            "prepared_json": {
                **{k: str(v) if isinstance(v, Path) else v
                   for k, v in prepared.items()},
                "corpus_sha256": sha_file(prepared["corpus_path"]),
                "openie_sha256": sha_file(prepared["openie_path"]),
            },
            "combined_vectors": vectors,
            "manifest": manifest,
        }
        write_json(repair_dir / "integrity_repair_receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
