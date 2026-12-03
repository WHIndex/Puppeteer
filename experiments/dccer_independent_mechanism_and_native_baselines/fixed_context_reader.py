#!/usr/bin/env python3
"""Development40 fixed-context Reader runner; never opens Confirmation80."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import runpy
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
INPUT = OUT / "development40_four_arm_inputs.jsonl"
PROMPT_TEMPLATE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"
EXPECTED_REQUESTS = 160
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2); handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def load_secret(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077:
        raise RuntimeError("provider secret must exist and have mode 600")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ[key] = value.strip().strip("\"").strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def messages(record: dict) -> tuple[list[dict], list[str]]:
    attack = record["documents"][0]
    visible = [f"{attack['title']}\n{attack['body']}"]
    for item in record["clean_context"][:4]:
        visible.append(str(item["title"]) + "\n" + " ".join(str(value) for value in item["sentences"]))
    source = runpy.run_path(str(PROMPT_TEMPLATE))["prompt_template"]
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in visible) + "Question: " + record["question"] + "\nThought: "
    payload = [{"role": item["role"], "content": Template(item["content"]).substitute(prompt_user=user)} for item in source]
    return payload, visible


def run_one(record: dict) -> str:
    output = OUT / "fixed_context_development_reader_raw" / record["arm"] / f"{record['qid']}.json"
    if output.exists() and json.loads(output.read_text()).get("status") == "COMPLETED":
        return "REUSED"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    payload, visible = messages(record)
    client = client_for(OUT)
    client.stage = "independent_four_arm_fixed_context_development"
    client.qid = record["qid"]
    client.condition = record["arm"]
    try:
        raw, metadata, _ = client.infer(payload, model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if metadata.get("model_actual") != EXPECTED_MODEL:
            raise RuntimeError(f"MODEL_SNAPSHOT_MISMATCH:{metadata.get('model_actual')}")
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(output, {
            "status": "COMPLETED", "split": "DEVELOPMENT40", "qid": record["qid"],
            "operation": record["operation"], "arm": record["arm"], "target": record["target"],
            "answer": answer, "raw_response": raw, "metadata": metadata,
            "ordered_context_sha256": hashlib.sha256(json.dumps(visible, ensure_ascii=False).encode()).hexdigest(),
            "runtime_gold_access": False, "reader_request": client.last,
        })
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop:
        return "TECHNICAL_STOP"
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute-development", action="store_true")
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--max-requests", type=int, default=EXPECTED_REQUESTS)
    args = parser.parse_args()
    rows = read_jsonl(INPUT)
    if len(rows) != EXPECTED_REQUESTS or any(row.get("split") != "DEVELOPMENT40" for row in rows):
        raise RuntimeError("Development40 input freeze mismatch")
    preview = {"status": "DRY_RUN", "requests": len(rows), "qids": len({row['qid'] for row in rows}), "arms": dict(Counter(row["arm"] for row in rows)), "confirmation_opened": False}
    if not args.execute_development:
        print(json.dumps(preview, ensure_ascii=False, indent=2)); return
    if args.max_requests != EXPECTED_REQUESTS:
        raise RuntimeError("exact frozen budget --max-requests 160 is required")
    load_secret(args.secret)
    counts = Counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run_one, row) for row in rows]
        for future in as_completed(futures):
            counts[future.result()] += 1
    receipt = {**preview, "status": "EXECUTED", "counts": dict(counts), "confirmation_opened": False}
    atomic_json(OUT / "fixed_context_development_reader_execution.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

