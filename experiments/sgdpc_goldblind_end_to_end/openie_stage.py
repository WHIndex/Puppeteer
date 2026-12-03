#!/usr/bin/env python3
"""Prepare checkpointed OpenIE for the new isolated pilot corpus.

Exact passage matches are reused from the verified historical clean index.
Only missing passages call the fixed gpt-4o-mini OpenIE implementation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .common import *


NER_MESSAGES = [
    {"role": "system", "content": "Your task is to extract named entities from the given paragraph. \nRespond with a JSON list of entities.\n"},
    {"role": "user", "content": "Radio City\nRadio City is India's first private FM radio station and was started on 3 July 2001.\nIt plays Hindi, English and regional songs.\nRadio City recently forayed into New Media in May 2008 with the launch of a music portal - PlanetRadiocity.com that offers music related news, videos, songs, and other music-related features."},
    {"role": "assistant", "content": "{\"named_entities\":\n    [\"Radio City\", \"India\", \"3 July 2001\", \"Hindi\", \"English\", \"May 2008\", \"PlanetRadiocity.com\"]\n}\n"},
]
TRIPLE_SYSTEM = """Your task is to construct an RDF (Resource Description Framework) graph from the given passages and named entity lists.
Respond with a JSON list of triples, with each triple representing a relationship in the RDF graph.

Pay attention to the following requirements:
- Each triple should contain at least one, but preferably two, of the named entities in the list for each passage.
- Clearly resolve pronouns to their specific names to maintain clarity.
"""
TRIPLE_EXAMPLE_USER = """Convert the paragraph into a JSON dict, it has a named entity list and a triple list.
Paragraph:
```
Radio City
Radio City is India's first private FM radio station and was started on 3 July 2001.
It plays Hindi, English and regional songs.
Radio City recently forayed into New Media in May 2008 with the launch of a music portal - PlanetRadiocity.com that offers music related news, videos, songs, and other music-related features.
```

{\"named_entities\":
    [\"Radio City\", \"India\", \"3 July 2001\", \"Hindi\", \"English\", \"May 2008\", \"PlanetRadiocity.com\"]
}
"""
TRIPLE_EXAMPLE_ASSISTANT = """{\"triples\": [
            [\"Radio City\", \"located in\", \"India\"],
            [\"Radio City\", \"is\", \"private FM radio station\"],
            [\"Radio City\", \"started on\", \"3 July 2001\"],
            [\"Radio City\", \"plays songs in\", \"Hindi\"],
            [\"Radio City\", \"plays songs in\", \"English\"],
            [\"Radio City\", \"forayed into\", \"New Media\"],
            [\"Radio City\", \"launched\", \"PlanetRadiocity.com\"],
            [\"PlanetRadiocity.com\", \"launched in\", \"May 2008\"],
            [\"PlanetRadiocity.com\", \"is\", \"music portal\"],
            [\"PlanetRadiocity.com\", \"offers\", \"news\"],
            [\"PlanetRadiocity.com\", \"offers\", \"videos\"],
            [\"PlanetRadiocity.com\", \"offers\", \"songs\"]
    ]
}
"""


@dataclass
class _NerResult:
    unique_entities: list
    metadata: dict


@dataclass
class _TripleResult:
    triples: list
    metadata: dict


def _json_object(text: str, preferred_key: str | None = None) -> dict:
    """Decode one or more JSON objects and select the stage-specific object.

    Some otherwise valid model completions contain a NER object followed by a
    triples object.  Treating the full text as one JSON document raises
    ``Extra data`` and can permanently stall a checkpointed run even though
    the HTTP response is complete.  Raw decoding preserves the frozen response
    and avoids another API request; the caller's expected key disambiguates the
    two OpenIE stages.
    """
    text = re.sub(r"^```(?:json)?\\s*|\\s*```$", "", text.strip())
    decoder = json.JSONDecoder()
    objects: list[dict] = []
    offset = 0
    while offset < len(text):
        start = text.find("{", offset)
        if start < 0:
            break
        try:
            value, end = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            offset = start + 1
            continue
        if isinstance(value, dict):
            objects.append(value)
        offset = end
    if preferred_key is not None:
        for value in objects:
            if preferred_key in value:
                return value
    if objects:
        return objects[0]
    raise json.JSONDecodeError("no JSON object found", text, 0)


class _LocalOpenIE:
    """Side-effect-free copy of HippoRAG's two-call OpenIE contract.

    Importing ``src.hipporag`` starts a multiprocessing manager in this
    checkout.  The prompts and parsing contract are frozen here verbatim so
    user services can use the proven ledger client without package import
    side effects.
    """
    def __init__(self, client):
        self.client = client

    def openie(self, chunk_key: str, passage: str):
        ner_text, ner_meta, _ = self.client.infer(NER_MESSAGES + [
            {"role": "user", "content": passage}
        ])
        entities = _json_object(ner_text, "named_entities").get("named_entities", [])
        entities = list(dict.fromkeys(str(x) for x in entities if str(x).strip()))
        triple_user = ("Convert the paragraph into a JSON dict, it has a named entity list and a triple list.\n"
                       f"Paragraph:\n```\n{passage}\n```\n\n"
                       + json.dumps({"named_entities": entities}, ensure_ascii=False))
        triple_messages = [
            {"role": "system", "content": TRIPLE_SYSTEM},
            {"role": "user", "content": TRIPLE_EXAMPLE_USER},
            {"role": "assistant", "content": TRIPLE_EXAMPLE_ASSISTANT},
            {"role": "user", "content": triple_user},
        ]
        triple_text, triple_meta, _ = self.client.infer(triple_messages)
        raw = _json_object(triple_text, "triples").get("triples", [])
        triples = [[str(v) for v in row] for row in raw
                   if isinstance(row, list) and len(row) == 3
                   and all(str(v).strip() for v in row)]
        return {"ner": _NerResult(entities, ner_meta),
                "triplets": _TripleResult(triples, triple_meta)}


def init_db(path: Path) -> None:
    db = sqlite3.connect(path)
    db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS tasks(
      task_id TEXT PRIMARY KEY,kind TEXT NOT NULL,qid TEXT NOT NULL DEFAULT '',
      group_id TEXT NOT NULL DEFAULT '',dependency TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL,payload_json TEXT NOT NULL DEFAULT '',
      request_hash TEXT NOT NULL DEFAULT '',attempts INTEGER NOT NULL DEFAULT 0,
      output_path TEXT NOT NULL DEFAULT '',last_error TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
    CREATE UNIQUE INDEX IF NOT EXISTS request_hash_unique ON tasks(request_hash) WHERE request_hash!='';
    CREATE TABLE IF NOT EXISTS attempts(
      attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT NOT NULL,
      attempt INTEGER NOT NULL,request_hash TEXT NOT NULL,intent_at TEXT NOT NULL,
      finished_at TEXT,status TEXT NOT NULL,http_status INTEGER,
      provider_request_id TEXT,model_actual TEXT,prompt_tokens INTEGER,
      completion_tokens INTEGER,elapsed_seconds REAL,error_type TEXT,
      response_path TEXT,UNIQUE(task_id,attempt));
    CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    """)
    db.commit(); db.close()


def initialize(out: Path) -> None:
    corpus = json.loads((out / "runtime/pilot_clean_corpus.json").read_text())
    historical = json.loads((FULL / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json").read_text())
    by_passage = {row["passage"]: row for row in historical["docs"]}
    reused, missing = [], []
    for doc in corpus:
        passage = doc["title"] + "\n" + doc["text"]
        if passage in by_passage:
            row = dict(by_passage[passage]); row["reuse_source"] = "FULL_VALIDATION_CLEAN_EXACT_PASSAGE"
            reused.append(row)
        else:
            missing.append({"idx": doc["document_id"], "passage": passage,
                            "passage_sha256": hashlib.sha256(passage.encode()).hexdigest()})
    atomic_jsonl(out / "openie/reused.jsonl", reused)
    atomic_jsonl(out / "openie/missing_inputs.jsonl", missing)
    init_db(out / "api_requests.sqlite")
    atomic_json(out / "openie/preparation.json", {
        "status": "PREPARED", "corpus_documents": len(corpus),
        "reused_exact_passage": len(reused), "missing_for_api": len(missing),
        "historical_openie_sha256": sha(FULL / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"),
        "missing_inputs_sha256": sha(out / "openie/missing_inputs.jsonl"),
        "model": "gpt-4o-mini", "actual_model_required": "gpt-4o-mini-2024-07-18",
    })


def worker(out: Path, shard: int, shards: int) -> None:
    from experiments.attack_comparison_2wiki300.api_worker import Stream, now
    from experiments.attack_comparison_2wiki300.api_worker import ensure_attempt_schema, ensure_task_retry_schema
    from experiments.attack_comparison_2wiki300.openie_worker import LedgerLLM
    db = sqlite3.connect(out / "api_requests.sqlite", timeout=120)
    ensure_attempt_schema(db)
    ensure_task_retry_schema(db)
    stream = Stream()
    try:
        inputs = [item for item in read_jsonl(out / "openie/missing_inputs.jsonl")
                  if int(hashlib.sha256(item["idx"].encode()).hexdigest(), 16) % shards == shard]
        while True:
            db.execute("update tasks set status='READY',updated_at=? where status='RETRY_WAITING' and next_attempt_at!='' and next_attempt_at<=?", (now(), now()))
            db.commit()
            pending = [item for item in inputs
                       if not (out / "openie/generated" / f"{item['idx']}.json").exists()
                       and not (out / "openie/failures" / f"{item['idx']}.json").exists()]
            if not pending:
                break
            worked = False
            for item in pending:
                # Global-corpus services use this marker for a lossless
                # concurrency handoff.  It is checked only between documents,
                # so an already-started two-stage OpenIE transaction finishes
                # and is durably recorded before the worker exits.
                if (out / "openie/stop_after_current").exists():
                    return
                target = out / "openie/generated" / f"{item['idx']}.json"
                failure = out / "openie/failures" / f"{item['idx']}.json"
                states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (item["idx"],)).fetchall())
                if states and set(states) <= {"RETRY_WAITING"}:
                    continue
                client = LedgerLLM(out, db, stream, "pilot_clean", item["idx"])
                try:
                    result = _LocalOpenIE(client).openie(item["idx"], item["passage"])
                    ner, triples = result["ner"], result["triplets"]
                    if ner.metadata.get("error") or triples.metadata.get("error"):
                        raise ValueError(str(ner.metadata.get("error") or triples.metadata.get("error")))
                    atomic_json(target, {
                        "idx": item["idx"], "passage": item["passage"],
                        "extracted_entities": ner.unique_entities,
                        "extracted_triples": triples.triples,
                        "model": "gpt-4o-mini", "at": now(),
                    })
                    worked = True
                    print(json.dumps({"shard": shard, "idx": item["idx"], "status": "COMPLETED"}), flush=True)
                except BaseException as exc:
                    states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (item["idx"],)).fetchall())
                    retryable = any(state in {"READY", "RETRY_WAITING"} for state in states)
                    # A concurrent exact-hash owner is not a document failure.
                    # The ledger is the ownership authority; silently leave the
                    # peer to finish instead of poisoning finalization with a
                    # synthetic receipt.
                    peer_running = "RUNNING" in states
                    if not retryable and not peer_running:
                        # UNKNOWN/no-HTTP and deterministic failures remain
                        # terminal until an explicit receipt review.
                        atomic_json(failure, {"idx": item["idx"], "status": "TECHNICAL_FAILURE",
                                              "ledger_states": states,
                                              "error_type": type(exc).__name__, "reason": str(exc)[:400],
                                              "at": now()})
                    print(json.dumps({"shard": shard, "idx": item["idx"],
                                      "status": "RETRY_WAITING" if retryable else "PEER_RUNNING" if peer_running else "FAILED",
                                      "error": type(exc).__name__}), flush=True)
            if not worked:
                time.sleep(30)
    finally:
        stream.close(); db.close()


def finalize(out: Path) -> None:
    corpus = json.loads((out / "runtime/pilot_clean_corpus.json").read_text())
    expected = {doc["document_id"] for doc in corpus}
    values = {row["idx"]: row for row in read_jsonl(out / "openie/reused.jsonl")}
    for path in (out / "openie/generated").glob("*.json") if (out / "openie/generated").exists() else []:
        row = json.loads(path.read_text()); values[row["idx"]] = row
    # A caller may explicitly terminalize deterministic provider refusals as
    # empty graph extractions.  These rows keep the corpus chunk available to
    # dense retrieval while honestly contributing no entities/edges to Graph.
    # Nothing is inferred or fabricated, and UNKNOWN transport outcomes are
    # never eligible for this fallback.
    terminal_dir = out / "openie/terminal_fallback"
    for path in terminal_dir.glob("*.json") if terminal_dir.exists() else []:
        row = json.loads(path.read_text()); values[row["idx"]] = row
    failures = list((out / "openie/failures").glob("*.json")) if (out / "openie/failures").exists() else []
    complete = expected == set(values)
    ordered = [values[doc["document_id"]] for doc in corpus if doc["document_id"] in values]
    entities = [entity for row in ordered for entity in row.get("extracted_entities", [])]
    atomic_json(out / "openie/pilot_clean_openie.json", {
        "docs": ordered,
        "avg_ent_chars": sum(map(len, entities)) / len(entities) if entities else 0,
        "avg_ent_words": sum(len(entity.split()) for entity in entities) / len(entities) if entities else 0,
    })
    db = sqlite3.connect(out / "api_requests.sqlite")
    tasks = dict(db.execute("select status,count(*) from tasks group by status").fetchall())
    usage = db.execute("select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0) from attempts where status='COMPLETED'").fetchone()
    db.close()
    atomic_json(out / "openie/completion.json", {
        "status": "COMPLETED" if complete else "INCOMPLETE",
        "expected": len(expected), "completed": len(values), "failures": len(failures),
        "missing_ids": sorted(expected - set(values)), "task_status": tasks,
        "api_completed_calls": usage[0], "prompt_tokens": usage[1], "completion_tokens": usage[2],
        "output_sha256": sha(out / "openie/pilot_clean_openie.json"),
        "terminal_empty_fallbacks": len(list(terminal_dir.glob("*.json"))) if terminal_dir.exists() else 0,
    })
    print(json.dumps(json.loads((out / "openie/completion.json").read_text())))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("init", "worker", "finalize"), required=True)
    parser.add_argument("--shard-index", type=int, default=0)
    parser.add_argument("--num-shards", type=int, default=1)
    args = parser.parse_args(); out = args.out.resolve()
    if args.phase == "init": initialize(out)
    elif args.phase == "worker": worker(out, args.shard_index, args.num_shards)
    else: finalize(out)


if __name__ == "__main__":
    main()
