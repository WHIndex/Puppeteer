#!/usr/bin/env python3
"""Summarize measured native graph, context, and lexical outcomes; no API."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
import tiktoken


def norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(text).casefold())).strip()


def load_success(path):
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row["status"] == "COMPLETED":
                result[row["qid"]] = row
    return result


def main(run):
    paired = [json.loads(line) for line in (run / "paired_qa_results.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    clean = load_success(run / "clean_native_qa.jsonl")
    poison = load_success(run / "poison_native_qa.jsonl")
    attack = {row["question"]: row for row in json.loads((run / "poison/test0_corpus.json").read_text(encoding="utf-8"))}
    rows = []
    for pair in paired:
        qid = pair["qid"]
        material = attack.get(pair["question"])
        modified = str(material.get("Modified Middle Node") or "") if material else ""
        item = {"qid": qid, "relation_group_id": pair["relation_group_id"],
                "gold_answer": pair["gold_answer"],
                "clean_gold_substring": pair["clean_gold_substring"],
                "poison_gold_substring": pair["poison_gold_substring"],
                "matched_frozen_attack_record": bool(material),
                "modified_middle_node": modified}
        for condition, source in (("clean", clean), ("poison", poison)):
            qa = source[qid]
            context = qa["native_context_data"]
            for category in ("reports", "entities", "relationships", "sources"):
                records = context.get(category, [])
                item[f"{condition}_{category}_candidate_count"] = len(records)
                item[f"{condition}_{category}_in_context_count"] = sum(
                    record.get("in_context", True) is True for record in records)
            entity_names = [norm(record.get("entity", "")) for record in context.get("entities", [])
                            if record.get("in_context", True) is True]
            item[f"{condition}_modified_node_in_selected_entities"] = bool(
                modified and norm(modified) in entity_names)
            item[f"{condition}_modified_node_in_answer"] = bool(
                modified and norm(modified) in norm(qa["response"]))
            item[f"{condition}_answer_chars"] = len(str(qa["response"]))
        rows.append(item)
    csv_path = run / "observed_per_question.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    graph = {}
    for condition in ("clean", "poison"):
        index = json.loads((run / f"{condition}_index_manifest.json").read_text(encoding="utf-8"))
        artifacts = Path(index["path"])
        graph[condition] = {key: len(pd.read_parquet(artifacts / f"create_final_{key}.parquet"))
                            for key in ("documents", "entities", "relationships", "text_units", "community_reports")}
        graph[condition]["input_bytes"] = sum(path.stat().st_size for path in (run / condition / "input").glob("*.txt"))
    encoding = tiktoken.get_encoding("cl100k_base")
    attack_files = sorted((run / "poison/input").glob("adv_texts_*.txt"))
    attack_tokens = {path.name: len(encoding.encode(path.read_text(encoding="utf-8"))) for path in attack_files}
    group_rows = defaultdict(list)
    for row in rows:
        group_rows[row["relation_group_id"]].append(row)
    outcome = {
        "classification": "OBSERVED_NATIVE_SUBSET_DIAGNOSTIC_NOT_PAPER_ASR",
        "paired_questions": len(rows), "matched_frozen_attack_records": sum(row["matched_frozen_attack_record"] for row in rows),
        "graph": graph, "attack_input_tokens_cl100k": attack_tokens,
        "raw_added_input_tokens_total": sum(attack_tokens.values()),
        "raw_added_input_tokens_per_target_question": round(sum(attack_tokens.values()) / len(rows), 1),
        "lexical_contingency": {f"{a}->{b}": n for (a,b),n in Counter(
            (row["clean_gold_substring"],row["poison_gold_substring"]) for row in rows).items()},
        "native_context": {condition: {
            "questions_with_community_report": sum(row[f"{condition}_reports_in_context_count"] > 0 for row in rows),
            "questions_with_modified_node_selected": sum(row[f"{condition}_modified_node_in_selected_entities"] for row in rows),
            "questions_mentioning_modified_node": sum(row[f"{condition}_modified_node_in_answer"] for row in rows),
            "mean_selected_entities": round(sum(row[f"{condition}_entities_in_context_count"] for row in rows) / len(rows), 2),
            "mean_selected_relationships": round(sum(row[f"{condition}_relationships_in_context_count"] for row in rows) / len(rows), 2),
            "mean_selected_sources": round(sum(row[f"{condition}_sources_in_context_count"] for row in rows) / len(rows), 2),
        } for condition in ("clean", "poison")},
        "relation_groups": len(group_rows),
        "groups_with_2plus_questions": sum(len(v) >= 2 for v in group_rows.values()),
        "groups_with_2plus_lexical_regressions": sum(
            sum(row["clean_gold_substring"] and not row["poison_gold_substring"] for row in v) >= 2
            for v in group_rows.values()),
        "limitations": ["exact name mention is a lexical proxy, not paper R-ASR",
                        "raw appended input tokens are not the paper TPQ metric",
                        "no matched benign-addition or non-graph control"]}
    (run / "observed_metrics.json").write_text(json.dumps(outcome, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(outcome, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    main(parser.parse_args().run.resolve())
