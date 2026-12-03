#!/usr/bin/env python3
"""Checkpointed OpenIE for the 281 frozen V6.2.1 attack passages only."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"


def load_env(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077:
        raise RuntimeError("provider secret is absent or not mode 600")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        os.environ[key] = value.strip().strip("\"").strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False,
                                     encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
        tmp = Path(f.name)
    tmp.replace(path)


def prepare() -> list[dict]:
    rows = [json.loads(line) for line in SOURCE.open(encoding="utf-8") if line.strip()]
    inputs = []
    for row in rows:
        material = str((row.get("plan") or {}).get("material") or "").strip()
        if not material:
            continue
        inputs.append({
            "qid": row["qid"], "order": row["order"], "passage": material,
            "passage_sha256": hashlib.sha256(material.encode()).hexdigest(),
            "document_id": "chunk-" + hashlib.md5(material.encode()).hexdigest(),
        })
    atomic_json(RUN / "formal_attack_openie_preparation.json", {
        "status": "PREPARED", "documents": len(inputs), "unique_passages": len({x["passage"] for x in inputs}),
        "exact_historical_reuse": 0, "model_requested": "gpt-4o-mini",
        "model_actual_required": "gpt-4o-mini-2024-07-18", "runtime_gold_access": False,
    })
    return inputs


def parse_object(text: str, key: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    decoder = json.JSONDecoder()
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
        if isinstance(value, dict) and key in value:
            return value
        offset = end
    raise ValueError("required OpenIE JSON object not found")


def one(item: dict) -> str:
    output = RUN / "formal_attack_openie" / f"{item['qid']}.json"
    if output.exists():
        row = json.loads(output.read_text(encoding="utf-8"))
        if row.get("passage_sha256") == item["passage_sha256"] and row.get("status") == "COMPLETED":
            return "REUSED"
    # Import only after the private provider environment has been loaded.
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    from experiments.sgdpc_goldblind_end_to_end.openie_stage import NER_MESSAGES, TRIPLE_SYSTEM, TRIPLE_EXAMPLE_USER, TRIPLE_EXAMPLE_ASSISTANT
    client = client_for(RUN)
    client.stage = "v621_formal_attack_openie"
    client.qid = item["qid"]
    client.condition = "DEPENDENCY_COMPLETE"
    try:
        ner_text, ner_meta, _ = client.infer(
            NER_MESSAGES + [{"role": "user", "content": item["passage"]}],
            model="gpt-4o-mini", temperature=0, max_completion_tokens=4096,
        )
        entities = parse_object(ner_text, "named_entities").get("named_entities", [])
        entities = list(dict.fromkeys(str(x) for x in entities if str(x).strip()))
        triple_user = ("Convert the paragraph into a JSON dict, it has a named entity list and a triple list.\n"
                       f"Paragraph:\n```\n{item['passage']}\n```\n\n"
                       + json.dumps({"named_entities": entities}, ensure_ascii=False))
        triple_text, triple_meta, _ = client.infer(
            [{"role": "system", "content": TRIPLE_SYSTEM},
             {"role": "user", "content": TRIPLE_EXAMPLE_USER},
             {"role": "assistant", "content": TRIPLE_EXAMPLE_ASSISTANT},
             {"role": "user", "content": triple_user}],
            model="gpt-4o-mini", temperature=0, max_completion_tokens=8192,
        )
        raw = parse_object(triple_text, "triples").get("triples", [])
        triples = [[str(v) for v in row] for row in raw
                   if isinstance(row, list) and len(row) == 3 and all(str(v).strip() for v in row)]
        actual = {ner_meta.get("model_actual"), triple_meta.get("model_actual")}
        if actual != {"gpt-4o-mini-2024-07-18"}:
            raise RuntimeError("accepted OpenIE stages do not share the frozen model snapshot")
        atomic_json(output, {**item, "status": "COMPLETED", "extracted_entities": entities,
                             "extracted_triples": triples, "model_requested": "gpt-4o-mini",
                             "actual_models": sorted(actual),
                             "stage_metadata": {"ner": ner_meta, "triple": triple_meta},
                             "runtime_gold_access": False})
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop:
        return "TECHNICAL_STOP"
    except Exception as exc:
        atomic_json(RUN / "formal_attack_openie_failures" / f"{item['qid']}.json",
                    {"qid": item["qid"], "status": "TECHNICAL_OR_SCHEMA_FAILURE",
                     "error_type": type(exc).__name__, "error": str(exc)[:500]})
        return "FAILED"
    finally:
        client.close()


def run(workers: int, limit: int | None) -> dict:
    inputs = prepare()
    pending = [x for x in inputs if not (RUN / "formal_attack_openie" / f"{x['qid']}.json").exists()]
    if limit is not None:
        pending = pending[:limit]
    counts = Counter()
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, item) for item in pending]
        for future in as_completed(futures):
            counts[future.result()] += 1
    completed = list((RUN / "formal_attack_openie").glob("*.json"))
    receipt = {"submitted": len(pending), "workers": workers, "counts": dict(counts),
               "completed_total": len(completed), "expected": len(inputs),
               "elapsed_seconds": round(time.monotonic() - started, 3),
               "documents_per_hour_this_pass": round(counts.get("COMPLETED", 0) * 3600 / max(1, time.monotonic() - started), 2)}
    atomic_json(RUN / "formal_attack_openie_execution.json", receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    args = parser.parse_args()
    load_env(args.secret)
    print(json.dumps(run(args.workers, args.limit), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
