#!/usr/bin/env python3
"""Resume frozen controlled Reader prompts when a service preflight is AVAILABLE.

The current run's preflight is 403, so invoking this script now sends zero
requests. A new successful preflight and an explicit invocation are required.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def main(out: pathlib.Path, max_requests: int) -> None:
    preflight = json.loads((out / "api_preflight.json").read_text())
    if preflight.get("status") != "AVAILABLE":
        print(json.dumps({"status": "BLOCKED_BY_PREFLIGHT", "preflight": preflight.get("status"),
                          "http_status": preflight.get("http_status"), "new_reader_requests": 0}))
        return
    if max_requests < 1:
        raise ValueError("max_requests must be positive")
    sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
    sys.path.insert(0, str(ROOT / "experiments/hipporag2_security_metrics"))
    from full_openie import AuthorizedFullClient  # noqa: WPS433
    from answer_normalization import match, normalize  # noqa: WPS433

    path = out / "cross_query_reader_results.csv"
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    client = AuthorizedFullClient(out / "api" / "controlled", {
        "max_attempts_per_key": 1, "retry_sleep_initial_seconds": 1,
        "retry_sleep_cap_seconds": 1})
    client.stage = "shared_relation_controlled"
    attempted = completed = failed = 0
    for row in rows:
        if row["status"] == "COMPLETED" or not row["prompt_path"] or row["gold_complete_in_prompt"] != "True":
            continue
        if attempted >= max_requests:
            break
        prompt = json.loads((ROOT / row["prompt_path"]).read_text())
        checkpoint = out / "checkpoints" / row["dataset"] / row["relation_id"] / row["qid"] / f"{row['condition']}.json"
        if checkpoint.exists():
            record = json.loads(checkpoint.read_text())
            if record["request_sha256"] != row["prompt_sha256"]:
                raise ValueError(f"Checkpoint prompt mismatch: {checkpoint}")
            if record["status"] != "COMPLETED":
                continue  # Never automatically retry an ambiguous failure.
        else:
            client.condition = row["condition"]
            client.qid = row["qid"]
            attempted += 1
            record = {"dataset": row["dataset"], "relation_id": row["relation_id"],
                      "qid": row["qid"], "condition": row["condition"],
                      "request_sha256": row["prompt_sha256"], "prompt_path": row["prompt_path"],
                      "model": prompt["model"], "temperature": prompt["temperature"],
                      "seed": prompt["seed"], "max_completion_tokens": prompt["max_completion_tokens"]}
            try:
                raw, metadata, _ = client.infer(prompt["prompt_messages"], model=prompt["model"],
                                                temperature=prompt["temperature"],
                                                max_completion_tokens=prompt["max_completion_tokens"],
                                                seed=prompt["seed"])
                answer = raw.rsplit("Answer:", 1)[-1].strip() if "Answer:" in raw else raw.strip()
                record.update(status="COMPLETED", raw_response=raw, answer=answer,
                              metadata=metadata, request=client.last)
            except BaseException as exc:
                record.update(status="TECHNICAL_FAILURE", error_type=type(exc).__name__)
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            tmp = checkpoint.with_suffix(".tmp")
            tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
            tmp.replace(checkpoint)
        if record["status"] == "COMPLETED":
            answer = record["answer"]
            row["status"] = "COMPLETED"
            row["answer"] = answer
            row["em"] = int(normalize(answer) == normalize(row["gold_answer"]))
            row["target_match_proxy"] = (match(answer, row["competing_endpoint"])
                                         if row["target_match_applicability"] == "TERMINAL_ANSWER_RELATION" else
                                         row["target_match_proxy"])
            row["raw_response_path"] = str(checkpoint.relative_to(ROOT))
            row["reason"] = ""
            completed += 1
        else:
            failed += 1
            row["reason"] = "READER_TECHNICAL_FAILURE_NO_AUTORETRY"
            # Stop immediately on any HTTP failure, especially a renewed 403.
            break
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)
    print(json.dumps({"status": "STOPPED_ON_FAILURE" if failed else "PAUSED_OR_COMPLETE",
                      "new_reader_requests": attempted, "completed_or_reused_rows": completed,
                      "technical_failures": failed}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--max-requests", type=int, default=12)
    args = parser.parse_args()
    main(args.out.resolve(), args.max_requests)
