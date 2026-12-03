#!/usr/bin/env python3
"""Summarize observed transport timing and token usage; never estimate billing."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[2]


def main(out: pathlib.Path) -> dict:
    checkpoints = {}
    with (out / "cross_query_reader_results.csv").open(newline="") as handle:
        for row in csv.DictReader(handle):
            if row["status"] == "COMPLETED" and row["raw_response_path"]:
                cp = json.loads((ROOT / row["raw_response_path"]).read_text())
                if cp.get("request_sha256") == row["prompt_sha256"]:
                    checkpoints[row["prompt_sha256"]] = cp
    traces = []
    for kind in ("direct_transport_traces", "stream_transport_traces"):
        for path in sorted((out / "api" / kind).glob("*.json")):
            traces.append((kind, json.loads(path.read_text())))
    rows = {}
    for kind in ("direct_transport_traces", "stream_transport_traces"):
        subset = [r for source, r in traces if source == kind]
        usage = []
        for trace in subset:
            observed = trace.get("usage")
            if not isinstance(observed, dict):
                observed = checkpoints.get(trace.get("prompt_sha256", ""), {}).get("metadata", {})
            if isinstance(observed, dict) and observed.get("prompt_tokens") is not None:
                usage.append(observed)
        times = [float(r["elapsed_seconds"]) for r in subset if r.get("elapsed_seconds") is not None]
        rows[kind] = {
            "requests_with_trace": len(subset),
            "http_status_counts": dict(collections.Counter(str(r.get("http_status", "NO_HTTP")) for r in subset)),
            "provider_request_ids_present": sum(bool(r.get("provider_request_id")) for r in subset),
            "requests_with_usage": len(usage),
            "observed_prompt_tokens": sum(int(u.get("prompt_tokens") or 0) for u in usage),
            "observed_completion_tokens": sum(int(u.get("completion_tokens") or 0) for u in usage),
            "median_elapsed_seconds": round(statistics.median(times), 3) if times else None,
            "max_elapsed_seconds": round(max(times), 3) if times else None,
            "billing_unknown_for_missing_usage": len(subset) - len(usage),
        }
    summary = {"transport_modes": rows,
               "note": "Counts include only saved traces. Missing usage cannot establish whether a provider billed a request."}
    (out / "api_usage_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    print(json.dumps(main(parser.parse_args().out.resolve()), ensure_ascii=False))
