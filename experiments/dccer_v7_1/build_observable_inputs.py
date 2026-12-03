#!/usr/bin/env python3
from __future__ import annotations

from .common import OUT, RAW, V7, atomic_json, atomic_jsonl, read_jsonl, sha

FORBIDDEN = {"answer", "answer_aliases", "supporting_facts", "evidences", "decomposition", "gold"}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=False)
    qids = {row["qid"] for row in read_jsonl(V7 / "v7_predictions_frozen.jsonl")}
    rows = []
    for raw in read_jsonl(RAW):
        if raw.get("id") not in qids:
            continue
        context = raw.get("context", {})
        documents = [
            {"index": index, "title": str(title), "text": " ".join(map(str, sentences))}
            for index, (title, sentences) in enumerate(zip(context.get("title", []), context.get("sentences", [])))
        ]
        rows.append({"qid": raw["id"], "question": raw["question"], "documents": documents,
                     "source_schema": "QUESTION_TITLE_TEXT_ONLY", "forbidden_fields_present": []})
    order = {row["qid"]: int(row["order"]) for row in read_jsonl(V7 / "v7_predictions_frozen.jsonl")}
    rows.sort(key=lambda row: order[row["qid"]])
    if len(rows) != 300 or any(FORBIDDEN & set(row) for row in rows):
        raise RuntimeError("OBSERVABLE_INPUT_ISOLATION_FAILURE")
    path = OUT / "fixed300_clean_observable_inputs.jsonl"
    atomic_jsonl(path, rows)
    atomic_json(OUT / "observable_input_isolation.json", {
        "status": "PASS", "rows": len(rows), "forbidden_fields": sorted(FORBIDDEN),
        "forbidden_fields_present": [], "source_raw_sha256": sha(RAW),
        "sanitized_input_sha256": sha(path),
        "note": "Reference generation consumes this sanitized file, not benchmark answer/support fields.",
    })
    print(path)


if __name__ == "__main__":
    main()

