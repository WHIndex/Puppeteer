#!/usr/bin/env python3
"""Check native entity/fact input derivation against completed dev indexes."""
import json
import sys
from pathlib import Path

from audit import ROOT
from native_clean import md5_doc

sys.path.insert(0, str(ROOT))
from src.hipporag.utils.misc_utils import (compute_mdhash_id, extract_entity_nodes,
                                           flatten_facts, reformat_openie_results, text_processing)


def strings(rows):
    clean_rows = [dict(row, idx=md5_doc(row["passage"])) for row in rows]
    _ner, triples = reformat_openie_results(clean_rows)
    chunks = [[text_processing(t) for t in triples[row["idx"]].triples] for row in clean_rows]
    entities, _ = extract_entity_nodes(chunks)
    facts = [str(fact) for fact in flatten_facts(chunks)]
    return entities, facts


def validate(run: Path):
    import pandas as pd
    results = {}
    for name in ("musique", "2wiki"):
        index = run / "dev_indexes" / name
        rows = json.loads((index / "openie_results_ner_gpt-4o-mini.json").read_text())["docs"]
        entities, facts = strings(rows)
        base = index / "gpt-4o-mini_nvidia_NV-Embed-v2"
        actual_entities = set(pd.read_parquet(base / "entity_embeddings/vdb_entity.parquet")["hash_id"])
        actual_facts = set(pd.read_parquet(base / "fact_embeddings/vdb_fact.parquet")["hash_id"])
        expected_entities = {compute_mdhash_id(x, "entity-") for x in entities}
        expected_facts = {compute_mdhash_id(x, "fact-") for x in facts}
        results[name] = {"expected_entity_ids": len(expected_entities), "actual_entity_ids": len(actual_entities),
                         "entity_exact_match": expected_entities == actual_entities,
                         "expected_fact_ids": len(expected_facts), "actual_fact_ids": len(actual_facts),
                         "fact_exact_match": expected_facts == actual_facts}
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not all(x["entity_exact_match"] and x["fact_exact_match"] for x in results.values()):
        raise SystemExit(2)


if __name__ == "__main__":
    validate(Path(sys.argv[1]).resolve())
