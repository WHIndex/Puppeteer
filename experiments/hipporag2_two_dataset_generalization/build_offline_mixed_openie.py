#!/usr/bin/env python3
"""Build a separate, fully covered OpenIE file with labeled offline fallbacks.

Original corpus, native checkpoints, and Clean index files remain untouched.
The result is explicitly mixed-method and must not be reported as a native
gpt-4o-mini Clean extraction.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from audit import sha_file, write_json
from native_clean import frozen_inputs, md5_doc
from offline_fallback_annotations import FACTS
from preextract_clean import sha, validated_checkpoint


def validate_facts(chunk_id: str, passage: str, rows: list[tuple[str, str, str, str]]) -> list[dict]:
    if not rows:
        raise ValueError(f"{chunk_id}: empty fallback extraction")
    seen = set()
    verified = []
    for number, (subject, predicate, obj, span) in enumerate(rows, 1):
        if not all(isinstance(x, str) and x.strip() for x in (subject, predicate, obj, span)):
            raise ValueError(f"{chunk_id}:{number}: empty triple field")
        if span not in passage:
            raise ValueError(f"{chunk_id}:{number}: support span absent from frozen passage")
        triple = (subject, predicate, obj)
        if triple in seen:
            raise ValueError(f"{chunk_id}:{number}: duplicate triple")
        seen.add(triple)
        verified.append({"subject": subject, "predicate": predicate, "object": obj,
                         "source_span": span, "span_sha256": sha(span),
                         "literal_span_present": True})
    return verified


def build_dataset(source_run: Path, output: Path, dataset: str, expected_ids: set[str]) -> dict:
    _authorization, corpus_path, docs, _questions, gold_ids = frozen_inputs(source_run, dataset, "clean")
    native_path = source_run / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
    original = json.loads(native_path.read_text())
    historical = {row["passage"]: row for row in original["docs"]}
    if len(historical) != len(original["docs"]) or not set(historical).issubset(docs):
        raise ValueError(f"{dataset}: invalid historical OpenIE cache")
    directory = output / dataset
    directory.mkdir(parents=True, exist_ok=False)
    fallback_dir = directory / "fallback_per_doc"
    fallback_dir.mkdir()
    rows = []
    audit = []
    counts = {"historical_native": 0, "per_doc_native": 0, "offline_source_span_fallback": 0}
    observed_fallback = set()
    for passage in docs:
        key = md5_doc(passage)
        if passage in historical:
            row = dict(historical[passage], idx=key)
            counts["historical_native"] += 1
        else:
            checkpoint = source_run / "clean_openie_per_doc" / dataset / f"{key}.json"
            if validated_checkpoint(checkpoint, key, sha(passage)):
                record = json.loads(checkpoint.read_text())
                if record.get("method") not in (None, "native_gpt-4o-mini"):
                    raise ValueError(f"{dataset}: unexpected checkpoint method {key}")
                row = {"idx": key, "passage": passage,
                       "extracted_entities": record["extracted_entities"],
                       "extracted_triples": record["extracted_triples"]}
                counts["per_doc_native"] += 1
            else:
                if key not in expected_ids or key not in FACTS:
                    raise ValueError(f"{dataset}: unannotated or unexpected missing passage {key}")
                verified = validate_facts(key, passage, FACTS[key])
                entities = list(dict.fromkeys(x for fact in verified for x in
                                              (fact["subject"], fact["object"])))
                triples = [[f["subject"], f["predicate"], f["object"]] for f in verified]
                row = {"idx": key, "passage": passage,
                       "extracted_entities": entities, "extracted_triples": triples}
                write_json(fallback_dir / f"{key}.json", {
                    "status": "SOURCE_SPAN_VALIDATED_OFFLINE_ANNOTATION",
                    "native_gpt_4o_mini_openie": False, "idx": key,
                    "passage_sha256": sha(passage),
                    "extracted_entities": entities, "extracted_triples": triples,
                    "source_supported_facts": verified})
                for n, fact in enumerate(verified, 1):
                    audit.append({"dataset": dataset, "chunk_id": key, "passage_sha256": sha(passage),
                                  "fact_number": n, **fact})
                observed_fallback.add(key)
                counts["offline_source_span_fallback"] += 1
        rows.append(row)
    if observed_fallback != expected_ids or sum(counts.values()) != len(docs):
        raise ValueError(f"{dataset}: incomplete fallback coverage")
    if len({row["idx"] for row in rows}) != len(docs):
        raise ValueError(f"{dataset}: duplicate passage IDs")
    entity_strings = [entity for row in rows for entity in row["extracted_entities"]]
    merged = {"docs": rows,
              "avg_ent_chars": round(sum(map(len, entity_strings)) / len(entity_strings), 4),
              "avg_ent_words": round(sum(len(s.split()) for s in entity_strings) / len(entity_strings), 4)}
    target = directory / "openie_results_ner_gpt-4o-mini__MIXED_OFFLINE_FALLBACK.json"
    write_json(target, merged)
    with (directory / "fallback_fact_support.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(audit[0]))
        writer.writeheader()
        writer.writerows(audit)
    gold_qids = sorted(qid for qid, ids in gold_ids.items() if ids & observed_fallback)
    manifest = {
        "status": "MIXED_OPENIE_COMPLETE_NOT_NATIVE",
        "dataset": dataset, "corpus_sha256": sha_file(corpus_path),
        "source_native_cache_sha256": sha_file(native_path),
        "source_run": str(source_run), "output_file": str(target),
        "output_sha256": sha_file(target), "passage_count": len(rows),
        "method_counts": counts, "fallback_fact_count": len(audit),
        "fallback_chunk_ids": sorted(observed_fallback),
        "frozen_gold_qids_touching_fallback": gold_qids,
        "strict_native_openie_complete": False,
        "method_warning": "Nine passages use assistant-authored source-span annotations after both API relays failed. These are not gpt-4o-mini extractions; downstream metrics are exploratory mixed-method results."
    }
    write_json(directory / "manifest.json", manifest)
    return manifest


def run(source_run: Path, output: Path) -> dict:
    source_run = source_run.resolve()
    output = output.resolve()
    preflight = json.loads((source_run / "apilio_retry_preflight.json").read_text())
    expected = {dataset: set(preflight["missing_chunk_ids"][dataset]) for dataset in ("2wiki", "musique")}
    if set(FACTS) != expected["2wiki"] | expected["musique"]:
        raise ValueError("Frozen missing-ID list and annotations differ")
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    manifests = {dataset: build_dataset(source_run, output, dataset, expected[dataset])
                 for dataset in ("2wiki", "musique")}
    summary = {"status": "MIXED_OPENIE_COMPLETE_NOT_NATIVE",
               "created_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
               "source_run": str(source_run),
               "datasets": manifests,
               "api_calls_for_fallback": 0,
               "original_clean_indexes_modified": False}
    write_json(output / "validation.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source_run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = run(args.source_run, args.output)
    print(json.dumps({"output": str(args.output.resolve()),
                      "status": report["status"],
                      "counts": {k: v["method_counts"] for k, v in report["datasets"].items()}},
                     ensure_ascii=False))
