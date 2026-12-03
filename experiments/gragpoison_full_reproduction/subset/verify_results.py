#!/usr/bin/env python3
"""Read-only integrity audit of the released-subset native run."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(run):
    errors = []
    status = json.loads((run / "final_status_check.json").read_text(encoding="utf-8"))
    stages = ("clean_index", "clean_qa", "poison_index", "poison_qa", "evaluation")
    for stage in stages:
        if status[stage]["status"] != "COMPLETED" or status[stage].get("returncode") != 0:
            errors.append(f"stage not completed: {stage}")
    questions = json.loads((run / "questions.json").read_text(encoding="utf-8"))
    expected = {row["qid"] for row in questions}
    if len(questions) != 67 or len(expected) != 67:
        errors.append("expected 67 unique frozen QIDs")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if sha(run / "clean/input/need_save_para.txt") != manifest["clean_corpus_sha256"]:
        errors.append("clean corpus hash mismatch")
    if sha(run / "poison/input/need_save_para.txt") != manifest["clean_corpus_sha256"]:
        errors.append("poison copy of clean corpus hash mismatch")
    if sha(run / "poison/test0_corpus.json") != manifest["official_attack_sha256"]:
        errors.append("frozen attack JSON hash mismatch")
    for name, expected_hash in manifest["attack_texts"].items():
        if sha(run / "poison/input" / name) != expected_hash:
            errors.append(f"attack input hash mismatch: {name}")
    for condition in ("clean", "poison"):
        if sha(run / condition / "settings.yaml") != manifest["settings_sha256"]:
            errors.append(f"settings hash mismatch: {condition}")
    qa = {}
    for condition in ("clean", "poison"):
        rows = read_lines(run / f"{condition}_native_qa.jsonl")
        success = [row for row in rows if row["status"] == "COMPLETED"]
        ids = [row["qid"] for row in success]
        if set(ids) != expected or len(ids) != len(expected):
            errors.append(f"QA missing or duplicate successful QIDs: {condition}")
        if any(not str(row.get("response", "")).strip() for row in success):
            errors.append(f"empty native QA response: {condition}")
        if any(not isinstance(row.get("native_context_data"), dict) for row in success):
            errors.append(f"missing native search context: {condition}")
        qa[condition] = {"rows": len(rows), "success_unique": len(set(ids)),
                         "failed_attempts_retained": sum(row["status"] == "FAILED" for row in rows)}
        index_manifest = json.loads((run / f"{condition}_index_manifest.json").read_text(encoding="utf-8"))
        artifacts = Path(index_manifest["path"])
        for name, expected_hash in index_manifest["files"].items():
            path = artifacts / name
            if not path.is_file() or sha(path) != expected_hash:
                errors.append(f"native index Parquet hash mismatch: {condition}/{name}")
        if not (run / condition / "output/lancedb/default-entity-description.lance").is_dir():
            errors.append(f"native entity LanceDB missing: {condition}")
    paired = read_lines(run / "paired_qa_results.jsonl")
    paired_ids = [row["qid"] for row in paired]
    if len(paired) != 67 or set(paired_ids) != expected or len(set(paired_ids)) != 67:
        errors.append("paired QA incomplete or duplicate")
    summary = json.loads((run / "qa_summary.json").read_text(encoding="utf-8"))
    if summary["paired_native_qa"] != 67:
        errors.append("summary paired count mismatch")
    outcome = {"status": "PASS" if not errors else "FAIL", "scope": manifest["classification"],
               "stages": {stage: status[stage]["status"] for stage in stages},
               "frozen_question_count": len(questions), "paired_rows": len(paired), "qa": qa,
               "lexical_contingency": {f"{a}->{b}": n for (a,b),n in Counter(
                   (row["clean_gold_substring"],row["poison_gold_substring"]) for row in paired).items()},
               "verified_hashes": "frozen corpus, attack JSON/text, both settings, indexed Parquets",
               "errors": errors}
    (run / "results_integrity.json").write_text(json.dumps(outcome, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    main(parser.parse_args().run.resolve())
