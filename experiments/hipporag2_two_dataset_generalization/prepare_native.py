#!/usr/bin/env python3
"""Offline native Clean index preparation, with exact-text OpenIE reuse only."""
import argparse
import json
from pathlib import Path

from audit import DATASETS, ROOT, digest, sha_file, write_json


OLD_OPENIE = {
    "musique": ROOT / "runs/20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index/openie_results_ner_gpt-4o-mini.json",
    "2wiki": ROOT / "outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json",
}


def run(run_dir):
    frozen = json.loads((run_dir / "clean_prebaseline_manifest.json").read_text())
    if sha_file(run_dir / "clean_prebaseline_pool.jsonl") != frozen["pool_file_sha256"]:
        raise ValueError("frozen prebaseline pool changed")
    corpus_manifest = json.loads((run_dir / "materialized_clean_corpus_manifest.json").read_text())
    known = json.loads((run_dir / "known_openie_cache_text_audit.json").read_text())
    prepared = {}
    for name in DATASETS:
        source = OLD_OPENIE[name]
        if sha_file(source) != known[name]["sha256"]:
            raise ValueError(f"historical OpenIE source changed: {name}")
        corpus_path = Path(corpus_manifest[name]["corpus_path"])
        if sha_file(corpus_path) != corpus_manifest[name]["corpus_sha256"]:
            raise ValueError(f"materialized corpus changed: {name}")
        corpus = json.loads(corpus_path.read_text())
        passages = {doc["title"] + "\n" + doc["text"] for doc in corpus}
        original = json.loads(source.read_text())
        reused = [d for d in original["docs"] if d["passage"] in passages]
        if len(reused) != len({d["passage"] for d in reused}):
            raise ValueError("historical OpenIE contains duplicate passage")
        outdir = run_dir / "clean_indexes" / name
        outdir.mkdir(parents=True, exist_ok=True)
        output = outdir / "openie_results_ner_gpt-4o-mini.json"
        payload = {"docs": reused, "avg_ent_chars": original.get("avg_ent_chars"), "avg_ent_words": original.get("avg_ent_words")}
        if output.exists():
            prior = json.loads(output.read_text())
            # A resumed native build may have appended newly extracted documents.
            old_by_text = {d["passage"]: d for d in prior["docs"]}
            if not all(old_by_text.get(d["passage"]) == d for d in reused):
                raise ValueError("existing native OpenIE file changed historical records")
            already = True
        else:
            output.write_text(json.dumps(payload, ensure_ascii=False) + "\n")
            already = False
        prepared[name] = {"source_path": str(source), "source_sha256": sha_file(source),
                          "target_path": str(output), "target_sha256_before_native_index": sha_file(output) if not already else "RESUMED_FILE_MAY_HAVE_NEW_DOCS",
                          "reused_exact_passage_records": len(reused), "planned_corpus_documents": len(passages),
                          "remaining_new_documents": len(passages) - len(reused),
                          "reused_passage_sha256_merkle": digest("\n".join(sorted(digest(d["passage"].encode()) for d in reused)).encode()),
                          "old_cache_prompt_revision": "NOT_RECORDED_IN_HISTORICAL_OPENIE_FILE",
                          "model": "gpt-4o-mini", "index_status": "PREPARED_NOT_BUILT"}
    write_json(run_dir / "native_clean_preparation.json", prepared)
    print(json.dumps({name: {"reused": r["reused_exact_passage_records"], "new": r["remaining_new_documents"]} for name, r in prepared.items()}))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    a = p.parse_args()
    run(a.run.resolve())
