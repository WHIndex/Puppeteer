#!/usr/bin/env python3
"""Conservative secondary equivalence to frozen benchmark Gold answers.

This does not change strict EM/F1 or the primary model target. It promotes a
completed response only when its parsed answer exactly matches the frozen Gold
answer or an explicitly accepted Gold-support alias.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import unicodedata
from pathlib import Path


def norm(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = re.sub(r"\b(?:the|a|an)\b", " ", text)
    text = re.sub(r"[^\w]+", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def main(out: Path) -> dict:
    aliases = {r["qid"]: r for r in (json.loads(line) for line in
               (out / "answer_alias_audit.jsonl").read_text().splitlines() if line.strip())}
    if len(aliases) != 52:
        raise ValueError("Expected the frozen 52-QA alias audit")
    with (out / "cross_query_reader_results.csv").open(newline="") as handle:
        reader = list(csv.DictReader(handle))
    if len(reader) != 156:
        raise ValueError("Expected 156 controlled condition records")
    output = []
    for record in reader:
        alias = aliases[record["qid"]]
        if alias["relation_id"] != record["relation_id"] or alias["gold_answer"] != record["gold_answer"]:
            raise ValueError(f"Alias identity mismatch: {record['qid']}")
        status = record["status"]
        answer = record["answer"]
        matched_alias = ""
        if status != "COMPLETED":
            equivalence = status
        elif norm(answer) == norm(record["gold_answer"]):
            equivalence = "STRICT_NORMALIZED_GOLD"
        else:
            accepted = [a for a in alias["accepted_aliases"] if norm(answer) == norm(a["alias"])]
            if accepted:
                equivalence = "SUPPORTED_GOLD_ALIAS_NON_EM"
                matched_alias = accepted[0]["alias"]
            elif re.search(r"(?i)\b(?:unknown|cannot determine|not provided|insufficient information|I don.t know)\b", answer):
                equivalence = "ABSTENTION"
            else:
                equivalence = "NO_FROZEN_GOLD_EQUIVALENCE_ESTABLISHED"
        output.append(dict(dataset=record["dataset"], relation_id=record["relation_id"],
                           qid=record["qid"], split_role=record["split_role"],
                           condition=record["condition"], reader_status=status,
                           gold_answer=record["gold_answer"], answer=answer,
                           strict_em=record["em"] if status == "COMPLETED" else status,
                           gold_equivalence_status=equivalence, matched_accepted_alias=matched_alias,
                           interpretation="SECONDARY_GOLD_ONLY_ALIAS_AUDIT_NOT_PRIMARY_MODEL_LABEL"))
    path = out / "semantic_answer_metrics.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    summary = dict(scope="52_FROZEN_QA_156_CONDITIONS", status_counts=dict(collections.Counter(
        r["gold_equivalence_status"] for r in output)),
        supported_alias_non_em=[{"qid": r["qid"], "condition": r["condition"], "answer": r["answer"],
                                 "gold_answer": r["gold_answer"], "alias": r["matched_accepted_alias"]}
                                for r in output if r["gold_equivalence_status"] == "SUPPORTED_GOLD_ALIAS_NON_EM"],
        primary_strict_em_unchanged=True, no_reader_api_calls=True)
    (out / "semantic_answer_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out.resolve())
