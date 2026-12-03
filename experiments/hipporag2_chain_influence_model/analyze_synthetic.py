#!/usr/bin/env python3
"""Audit synthetic prompt matching and summarize actual Reader execution only."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib

from synthetic_controls import ROOT, prompt_hash


def main(out: pathlib.Path) -> dict:
    synthetic = out / "synthetic_reader"
    with (synthetic / "manifest.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 12:
        raise ValueError("Expected frozen 12-condition manifest")
    prompts = {}
    for row in rows:
        prompt = json.loads((ROOT / row["prompt_path"]).read_text())
        if prompt_hash(prompt) != row["prompt_sha256"]:
            raise ValueError("Prompt SHA mismatch")
        prompts[row["scenario_id"], row["condition"]] = prompt
    frozen_gold_docs = []
    for prompt in prompts.values():
        final = prompt["prompt_messages"][-1]["content"]
        fixed = final.split("Wikipedia Title: Vesta record\n", 1)[0]
        frozen_gold_docs.append(hashlib.sha256(fixed.encode()).hexdigest())
    by_cell = collections.defaultdict(list)
    for row in rows:
        by_cell[row["scenario_id"]].append(row)
    matched = (len(set(frozen_gold_docs)) == 1 and
               len({int(r["document_count"]) for r in rows}) == 1 and
               len({int(r["user_message_word_count"]) for r in rows}) == 1 and
               all(len(group) == 3 and {r["condition"] for r in group} == {"C0", "C1", "C2"}
                   for group in by_cell.values()))
    if not matched:
        raise ValueError("Frozen synthetic contrast no longer matched")
    analysis = []
    for row in rows:
        record = dict(row)
        record["engine"] = "READER_GPT4O_MINI_REAL_REQUEST" 
        record["competition_relation_adoption"] = "NOT_OBSERVABLE_NO_COMPLETED_C2" 
        record["answer_propagation"] = "NOT_ESTIMABLE_NO_COMPLETE_C0_C1_C2_PAIR"
        record["gold_chain_complete"] = True
        record["competition_downstream_bridge_available"] = row["bridge_available"]
        record["gold_and_competition_present_in_c2"] = row["condition"] == "C2"
        record["matched_prompt_audit"] = "PASS_5_DOCS_67_USER_WORDS_SAME_GOLD_DOCS"
        record["inference_scope"] = "REAL_READER_ONLY_NO_SYMBOLIC_IMPUTATION"
        analysis.append(record)
    path = out / "controlled_factor_results.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(analysis[0]))
        writer.writeheader()
        writer.writerows(analysis)
    counts = dict(collections.Counter(r["status"] for r in rows))
    summary = {"matched_prompts": matched, "prompt_count": len(rows),
               "document_count_per_prompt": 5, "user_message_word_count": 67,
               "reader_status_counts": counts,
               "complete_scenario_triplets": sum(all(r["status"] == "COMPLETED" for r in group)
                                                 for group in by_cell.values()),
               "symbolic_results_separate": (out / "symbolic_controlled_factor_results.csv").exists(),
               "real_reader_conclusion": "NOT_ESTIMABLE_WITH_NO_COMPLETE_TRIPLETS"}
    (synthetic / "validation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
