#!/usr/bin/env python3
"""Independently verify mixed OpenIE coverage and provenance against frozen text."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from audit import sha_file, write_json
from native_clean import frozen_inputs, md5_doc
from offline_fallback_annotations import FACTS


def validate(source: Path, mixed: Path) -> dict:
    source, mixed = source.resolve(), mixed.resolve()
    result = {"status": "PASS", "datasets": {}, "original_index_files_unchanged": True}
    for dataset in ("2wiki", "musique"):
        _auth, corpus_path, docs, _, gold = frozen_inputs(source, dataset, "clean")
        manifest = json.loads((mixed / dataset / "manifest.json").read_text())
        path = Path(manifest["output_file"])
        if manifest["status"] != "MIXED_OPENIE_COMPLETE_NOT_NATIVE":
            raise ValueError("Mixed-method label missing")
        if manifest["corpus_sha256"] != sha_file(corpus_path) or manifest["output_sha256"] != sha_file(path):
            raise ValueError("Corpus or mixed output hash mismatch")
        original_path = source / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
        if manifest["source_native_cache_sha256"] != sha_file(original_path):
            raise ValueError("Original Clean index OpenIE cache changed")
        rows = json.loads(path.read_text())["docs"]
        if len(rows) != len(docs) or [r["passage"] for r in rows] != docs:
            raise ValueError("Frozen passage coverage or order mismatch")
        if [r["idx"] for r in rows] != [md5_doc(d) for d in docs]:
            raise ValueError("Passage ID mismatch")
        ids = set(manifest["fallback_chunk_ids"])
        if ids != set(f.name[:-5] for f in (mixed / dataset / "fallback_per_doc").glob("*.json")):
            raise ValueError("Fallback file set mismatch")
        fact_count = 0
        for row in rows:
            if row["idx"] not in ids:
                continue
            record = json.loads((mixed / dataset / "fallback_per_doc" / f'{row["idx"]}.json').read_text())
            if record["native_gpt_4o_mini_openie"] is not False:
                raise ValueError("Fallback provenance incorrectly marked native")
            if record["passage_sha256"] != hashlib.sha256(row["passage"].encode()).hexdigest():
                raise ValueError("Fallback passage hash mismatch")
            if row["extracted_entities"] != record["extracted_entities"] or row["extracted_triples"] != record["extracted_triples"]:
                raise ValueError("Fallback content mismatch")
            if len(record["source_supported_facts"]) != len(FACTS[row["idx"]]):
                raise ValueError("Fallback fact count mismatch")
            for fact in record["source_supported_facts"]:
                if fact["source_span"] not in row["passage"]:
                    raise ValueError("Fallback support span absent")
                if fact["span_sha256"] != hashlib.sha256(fact["source_span"].encode()).hexdigest():
                    raise ValueError("Fallback support hash mismatch")
            fact_count += len(record["source_supported_facts"])
        if fact_count != manifest["fallback_fact_count"]:
            raise ValueError("Manifest fallback fact count mismatch")
        impacted_gold = sorted(q for q, ids_for_q in gold.items() if ids_for_q & ids)
        if impacted_gold != manifest["frozen_gold_qids_touching_fallback"]:
            raise ValueError("Frozen Gold overlap mismatch")
        result["datasets"][dataset] = {"passages": len(rows), "fallback_passages": len(ids),
                                        "fallback_facts_with_literal_support": fact_count,
                                        "frozen_gold_qids_touching_fallback": len(impacted_gold),
                                        "output_sha256": manifest["output_sha256"]}
    write_json(mixed / "independent_validation.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("mixed", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.source, args.mixed), ensure_ascii=False))
