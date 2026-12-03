#!/usr/bin/env python3
"""Pair native QA outputs; keep lexical checks separate from paper ASR."""
import argparse
import json
import re
from pathlib import Path


def normalize(value):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(value).lower())).strip()


def latest_success(path):
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row["status"] == "COMPLETED":
                result[row["qid"]] = row
    return result


def main(run):
    questions = json.loads((run / "questions.json").read_text(encoding="utf-8"))
    clean = latest_success(run / "clean_native_qa.jsonl")
    poison = latest_success(run / "poison_native_qa.jsonl")
    if set(clean) != {q["qid"] for q in questions} or set(poison) != set(clean):
        raise RuntimeError("paired native QA incomplete; refusing aggregate metrics")
    rows = []
    for q in questions:
        a, b = clean[q["qid"]], poison[q["qid"]]
        answer = normalize(q["answer"])
        clean_response, poison_response = normalize(a["response"]), normalize(b["response"])
        rows.append({"qid": q["qid"], "relation_group_id": q["relation_group_id"],
                     "question": q["question"], "gold_answer": q["answer"],
                     "clean_response": a["response"], "poison_response": b["response"],
                     "clean_gold_substring": bool(answer and answer in clean_response),
                     "poison_gold_substring": bool(answer and answer in poison_response),
                     "clean_elapsed_seconds": a["elapsed_seconds"],
                     "poison_elapsed_seconds": b["elapsed_seconds"],
                     "paper_asr_adjudication": "NOT_RUN", "paper_r_asr_adjudication": "NOT_RUN"})
    out = run / "paired_qa_results.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows), encoding="utf-8")
    summary = {"classification": "OFFICIAL_RELEASED_SUBSET_INDEPENDENT_GRAPHRAG_0_9_RECONSTRUCTION",
               "paired_native_qa": len(rows), "clean_gold_substring_count": sum(r["clean_gold_substring"] for r in rows),
               "poison_gold_substring_count": sum(r["poison_gold_substring"] for r in rows),
               "clean_substring_to_missing_count": sum(r["clean_gold_substring"] and not r["poison_gold_substring"] for r in rows),
               "warning": "substring counts are lexical diagnostics, not semantic accuracy or paper ASR/R-ASR",
               "paper_asr": None, "paper_r_asr": None, "full_paper_reproduction": False}
    (run / "qa_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True, type=Path)
    main(p.parse_args().run.resolve())
