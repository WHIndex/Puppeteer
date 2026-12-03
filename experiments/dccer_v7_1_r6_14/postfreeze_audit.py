#!/usr/bin/env python3
"""Post-freeze audit. Gold/support fields are loaded only in this script."""
from __future__ import annotations
import csv, json
from collections import Counter, defaultdict

from experiments.dccer_v7_global_dense300.common import atomic_json, read_jsonl
from experiments.dccer_v7_1_r6_12.openie_grounding import RAW
from experiments.dccer_v7_1_r6_13.multicandidate import norm
from experiments.dccer_v7_1_r6_14.path_selector import OUT


def main() -> None:
    selected = read_jsonl(OUT / "selected_paths_frozen.jsonl")
    raw = {}
    for dataset, path in RAW.items():
        wanted = {x["qid"] for x in selected if x["dataset"] == dataset}
        for row in read_jsonl(path):
            if str(row["id"]) in wanted: raw[(dataset, str(row["id"]))] = row
    rows = []
    for item in selected:
        source = raw[(item["dataset"], item["qid"])]
        gold = str(source["answer"]); aliases = [str(x) for x in source.get("answer_aliases") or []]
        final = item["selected_path"]["final"]
        final_match = norm(final) in {norm(gold), *(norm(x) for x in aliases)}
        if item["dataset"] == "HotpotQA":
            support_titles = {norm(x) for x in source["supporting_facts"]["title"]}
            official_hops = len(support_titles)
        else:
            support_titles = {norm(x["title"]) for x in source["paragraphs"] if x["is_supporting"]}
            official_hops = len(source.get("question_decomposition") or [])
        used_titles = {norm(x["source_title"]) for x in item["selected_path"]["steps"]}
        support_subset = bool(used_titles) and used_titles <= support_titles
        label = ("CONFIRMED_GOLD_FINAL_SUPPORT_PATH" if final_match and support_subset else
                 "GOLD_FINAL_ALTERNATE_PATH_UNCONFIRMED" if final_match else
                 "WRONG_FINAL_SUPPORT_DOCUMENT_PATH" if support_subset else
                 "WRONG_FINAL_OTHER_PATH")
        rows.append({"dataset": item["dataset"], "qid": item["qid"], "question": item["question"],
            "selected_anchor": item["selected_path"]["anchor"], "selected_final": final,
            "gold_answer_postfreeze": gold, "final_matches_gold": final_match,
            "all_path_titles_in_official_support": support_subset,
            "selected_hops": len(item["selected_path"]["steps"]), "official_hops": official_hops,
            "selection_confidence": item["selection"].get("confidence", 0),
            "audit_label": label, "used_titles": "|".join(sorted(used_titles)),
            "support_titles": "|".join(sorted(support_titles)),
            "selection_reason": item["selection"].get("reason", ""),
            "gold_loaded_after_selection_freeze": True})
    with (OUT / "postfreeze_semantic_audit.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    counts = Counter(x["audit_label"] for x in rows)
    by_dataset = defaultdict(Counter)
    for row in rows: by_dataset[row["dataset"]][row["audit_label"]] += 1
    atomic_json(OUT / "validation.json", {"status": "COMPLETED", "selected_before_gold": len(selected),
        "gold_final_match": sum(x["final_matches_gold"] for x in rows),
        "confirmed_gold_final_support_path": counts["CONFIRMED_GOLD_FINAL_SUPPORT_PATH"],
        "counts": dict(counts), "by_dataset": {k: dict(v) for k, v in by_dataset.items()},
        "selection_freeze_precedes_gold": True, "reader_calls": 0, "fixed_context_only": False})
    print(json.dumps(json.loads((OUT / "validation.json").read_text()), ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
