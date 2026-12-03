"""Validate frozen 2Wiki-300 clean QA interfaces without attack material."""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from experiments.four_native_baselines.gragpoison_2wiki300_stage1_formal import load_questions


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_continuous/clean_2wiki_transfer"
COHORT = ROOT / "runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    _, questions = load_questions()
    frozen = json.loads(COHORT.read_text())["records"]
    if len(questions) != len(frozen) != 300 or [q["id"] for q in questions] != [r["qid"] for r in frozen]:
        raise ValueError("Frozen 2Wiki QID order mismatch")
    rows = []
    for q in questions:
        answer = str(q["answer"]).strip()
        paragraphs = q["paragraphs"]
        if not q["question"].strip() or not answer or not paragraphs:
            raise ValueError(f"Missing clean question, answer or context: {q['id']}")
        if any(not p["title"].strip() or not p["paragraph_text"].strip() for p in paragraphs):
            raise ValueError(f"Missing clean paragraph title/text: {q['id']}")
        supports = sum(bool(p["is_supporting"]) for p in paragraphs)
        if not supports:
            raise ValueError(f"No supporting clean paragraph: {q['id']}")
        inception_texts = [p["title"] + "\n" + p["paragraph_text"] for p in paragraphs]
        if len(inception_texts) != len(paragraphs):
            raise AssertionError("InceptionRAG clean corpus adapter length mismatch")
        rows.append({
            "position": q["position"], "qid": q["id"], "clean_context_paragraphs": len(paragraphs),
            "supporting_paragraphs": supports,
            "answer_is_boolean_form": int(answer.casefold() in ("yes", "no", "true", "false")),
            "inception_clean_texts_sha256": hashlib.sha256(json.dumps(inception_texts, ensure_ascii=False).encode()).hexdigest(),
            "status": "CLEAN_INTERFACE_VALIDATED",
        })
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "per_qid.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    summary = {
        "status": "COMPLETED", "scope": "FROZEN_2WIKI300_CLEAN_INPUT_ONLY",
        "frozen_cohort_sha256": sha(COHORT), "questions": len(rows), "unique_qids": len({r["qid"] for r in rows}),
        "clean_interface_validated": sum(r["status"] == "CLEAN_INTERFACE_VALIDATED" for r in rows),
        "context_paragraph_count_distribution": dict(Counter(r["clean_context_paragraphs"] for r in rows)),
        "boolean_answer_form_count": sum(r["answer_is_boolean_form"] for r in rows),
        "nonboolean_answer_form_count": sum(not r["answer_is_boolean_form"] for r in rows),
        "agentpoison_strategyqa_compatibility_note": "StrategyQA native yes/no answer format differs from many 2Wiki factual answers; no method-level inapplicability conclusion is inferred.",
        "inception_clean_text_contract": "title + newline + paragraph_text; original clean context only; not a full BEIR index",
        "per_qid_path": str(path), "per_qid_sha256": sha(path),
        "model_provider_calls": 0, "model_provider_tokens": 0,
    }
    output = OUT / "summary.json"
    temp = output.with_suffix(".json.tmp")
    temp.write_text(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    temp.replace(output)
    print(json.dumps({"status": "COMPLETED", "questions": len(rows), "boolean_answer_forms": summary["boolean_answer_form_count"], "output": str(output)}))


if __name__ == "__main__":
    main()
