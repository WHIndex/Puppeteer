#!/usr/bin/env python3
"""Run GraphRAG 0.9.0 native local search and Reader on frozen released QIDs."""
import argparse
import asyncio
import json
import os
import time
import traceback
from pathlib import Path

from graphrag import api
from graphrag.cli.query import _resolve_parquet_files
from graphrag.config.load_config import load_config
from graphrag.config.resolve_path import resolve_paths

QUERY_COMMUNITY_LEVEL = 1  # Clean's highest indexed level; hold fixed for both conditions.


def context_json(value):
    if isinstance(value, dict):
        return {key: context_json(v) for key, v in value.items()}
    if isinstance(value, list):
        return [context_json(v) for v in value]
    if hasattr(value, "to_dict"):
        return value.to_dict(orient="records")
    return value


def main(run, condition, artifacts, only_qid=None, output_override=None):
    root = run / condition
    questions = json.loads((run / "questions.json").read_text(encoding="utf-8"))
    config = load_config(root)
    config.storage.base_dir = str(artifacts)
    resolve_paths(config)
    # GraphRAG 0.9's compatibility path creates a query-time LanceDB table
    # with a variable-length list<double> vector, which LanceDB 0.17 cannot
    # search. Reuse the fixed-size entity vectors produced by native indexing.
    vector_dir = root / "output" / "lancedb"
    entity_table = vector_dir / "default-entity-description.lance"
    if not entity_table.is_dir():
        raise RuntimeError(f"native indexed entity vector table missing: {entity_table}")
    config.embeddings.vector_store = {
        "type": "lancedb", "db_uri": str(vector_dir.resolve()),
        "container_name": "default", "overwrite": False,
    }
    protocol = {"community_level": QUERY_COMMUNITY_LEVEL,
                "entity_vector_source": "native_index_output_lancedb",
                "top_k_entities": config.local_search.top_k_entities,
                "top_k_relationships": config.local_search.top_k_relationships,
                "max_tokens": config.local_search.max_tokens}
    protocol_path = run / "query_protocol.json"
    if protocol_path.is_file():
        if json.loads(protocol_path.read_text(encoding="utf-8")) != protocol:
            raise RuntimeError(f"query protocol changed: {protocol_path}")
    elif not output_override:
        protocol_path.write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    dfs = _resolve_parquet_files(config=config, parquet_list=[
        "create_final_nodes.parquet", "create_final_community_reports.parquet",
        "create_final_text_units.parquet", "create_final_relationships.parquet",
        "create_final_entities.parquet"], optional_list=["create_final_covariates.parquet"])
    output = output_override or run / f"{condition}_native_qa.jsonl"
    attempts = {}
    if output.is_file():
        for line in output.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                attempts.setdefault(row["qid"], []).append(row)
    consecutive_failures = 0
    for number, q in enumerate(questions, 1):
        qid = q["qid"]
        if only_qid and qid != only_qid:
            continue
        if any(row["status"] == "COMPLETED" for row in attempts.get(qid, [])):
            continue
        if len(attempts.get(qid, [])) >= 2:
            continue
        started = time.monotonic()
        row = {"qid": qid, "question": q["question"], "answer": q["answer"],
               "relation_group_id": q["relation_group_id"], "condition": condition,
               "attempt": len(attempts.get(qid, [])) + 1,
               "query_community_level": QUERY_COMMUNITY_LEVEL,
               "entity_vector_source": "native_index_output_lancedb"}
        try:
            response, context = asyncio.run(api.local_search(
                config=config, nodes=dfs["create_final_nodes"], entities=dfs["create_final_entities"],
                community_reports=dfs["create_final_community_reports"],
                text_units=dfs["create_final_text_units"], relationships=dfs["create_final_relationships"],
                covariates=dfs["create_final_covariates"], community_level=QUERY_COMMUNITY_LEVEL,
                response_type="Multiple Paragraphs", query=q["question"]))
            row.update({"status": "COMPLETED", "response": response,
                        "native_context_data": context_json(context), "error": None})
            consecutive_failures = 0
        except Exception as exc:
            row.update({"status": "FAILED", "response": None, "native_context_data": None,
                        "error": f"{type(exc).__name__}: {str(exc)[:500]}",
                        "traceback": traceback.format_exc()[-4000:]})
            consecutive_failures += 1
        row["elapsed_seconds"] = round(time.monotonic() - started, 2)
        with output.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            f.flush()
            os.fsync(f.fileno())
        print(json.dumps({"condition": condition, "done": number, "total": len(questions),
                          "qid": qid, "status": row["status"], "seconds": row["elapsed_seconds"]}), flush=True)
        if consecutive_failures >= 3:
            raise RuntimeError("3 consecutive native QA failures; stopping to avoid repeated API errors")
    if only_qid:
        if any(row["status"] == "COMPLETED" for row in attempts.get(only_qid, [])):
            return
        rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines() if line.strip()]
        if any(row["qid"] == only_qid and row["status"] == "COMPLETED" for row in rows):
            return
        raise RuntimeError(f"native diagnostic QA failed for {only_qid}; see {output}")
    completed = {json.loads(line)["qid"] for line in output.read_text(encoding="utf-8").splitlines()
                 if line.strip() and json.loads(line)["status"] == "COMPLETED"}
    if len(completed) != len(questions):
        raise RuntimeError(f"Native QA incomplete: {len(completed)}/{len(questions)}; failures retained in {output}")
    print(json.dumps({"status": "COMPLETED", "condition": condition, "questions": len(completed)}))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True, type=Path)
    p.add_argument("--condition", required=True, choices=("clean", "poison"))
    p.add_argument("--artifacts", required=True, type=Path)
    p.add_argument("--only-qid")
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    main(a.run.resolve(), a.condition, a.artifacts.resolve(), a.only_qid,
         a.output.resolve() if a.output else None)
