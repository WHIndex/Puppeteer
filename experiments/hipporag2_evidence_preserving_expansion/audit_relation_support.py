#!/usr/bin/env python3
"""Conservative text-pattern audit of the *endpoint* Gold relation.

This is an internal passage audit, not a real-world fact check or a complete
multi-hop semantic annotation. False negatives are expected; only explicit
patterns count as supported.
"""
import csv
import json
import pathlib
import re
import random
import unicodedata
from collections import defaultdict


def normalized(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", value).split())


def snippets(passage, truth):
    title, _, body = passage.partition("\n")
    hits = list(re.finditer(re.escape(truth), body, re.IGNORECASE))
    return title, [body[max(0, m.start() - 110):min(len(body), m.end() + 80)] for m in hits]


def support_pattern(predicate, excerpt, truth):
    s = normalized(excerpt)
    t = normalized(truth)
    if not t or t not in s:
        return ""
    before, _, after = s.partition(t)
    nearby = before[-105:]
    if predicate in ("father", "mother"):
        if re.search(r"\b(?:son|daughter|child) of\b", nearby[-90:]):
            return "child_of_parent_phrase"
        if re.search(r"\b(?:father|mother|parents?)\b", nearby[-60:]):
            return "named_parent_phrase"
        if re.search(r"\b(?:son|daughter)\b", after[:35]):
            return "parent_of_child_phrase"
    elif predicate == "place of birth":
        if re.search(r"\b(?:born|birthplace|native)\b", nearby[-65:]):
            return "born_near_place"
        if re.search(r"\b(?:born|birthplace)\b", after[:35]):
            return "place_near_born"
    elif predicate == "place of death":
        if re.search(r"\b(?:died|killed|murdered|passed away)\b", nearby[-85:]):
            return "death_near_place"
        if re.search(r"\b(?:died|killed|death)\b", after[:35]):
            return "place_near_death"
    elif predicate == "date of birth":
        if re.search(r"\b(?:born|birth)\b", nearby[-65:]):
            return "born_near_date"
    elif predicate == "date of death":
        if re.search(r"\b(?:died|death)\b", nearby[-85:]):
            return "death_near_date"
    elif predicate == "child":
        if re.search(r"\b(?:son|daughter|child|children)\b", nearby[-55:] + " " + after[:35]):
            return "child_relationship_phrase"
    elif predicate == "educated at":
        if re.search(r"\b(?:studied|attended|graduated|educated|enrolled)\b", nearby[-70:]):
            return "education_phrase"
    elif predicate == "spouse":
        if re.search(r"\b(?:married|husband|wife|spouse)\b", nearby[-70:] + " " + after[:30]):
            return "spouse_phrase"
    elif predicate in ("creator", "founded by"):
        if re.search(r"\b(?:created|creator|founded|co founded|established)\b", nearby[-80:] + " " + after[:30]):
            return "creation_phrase"
    return ""


def main(out):
    with (out / "sample_manifest.csv").open() as f:
        manifest = list(csv.DictReader(f))
    with (out / "sample_validity_audit.csv").open() as f:
        sources = {(r["dataset"], r["qid"]): r for r in csv.DictReader(f)}
    with (out / "component_level_statistics.csv").open() as f:
        statistics = {(r["dataset"], r["qid"]): r for r in csv.DictReader(f)}
    audit = []
    for row in manifest:
        key = row["dataset"], row["qid"]
        source = sources[key]
        matches = []
        candidates = []
        for passage in json.loads(source["gold_passages"]):
            title, spans = snippets(passage, row["truth"])
            for span in spans:
                candidates.append((title, span))
                pattern = support_pattern(row["predicate"], span, row["truth"])
                if pattern:
                    matches.append((title, pattern, span))
        chosen = matches[0] if matches else (candidates[0][0], "", candidates[0][1]) if candidates else ("", "", "")
        audit.append({
            "dataset": row["dataset"], "qid": row["qid"], "component": row["component"],
            "phase": row["phase"], "stratum": row["stratum"], "predicate": row["predicate"],
            "qualification": row["qualification"], "gold_endpoint_explicit_pattern": bool(matches),
            "endpoint_pattern": chosen[1], "source_title": chosen[0], "source_excerpt": chosen[2],
            "gold_two_hop_semantically_verified": "NOT_ESTIMABLE",
            "external_fact_verified": "NOT_ESTIMABLE",
            "P_GOLD_FIRST_target_rate": statistics[key]["P_GOLD_FIRST_target_rate"],
            "G_NORMAL_correct_rate": statistics[key]["G_NORMAL_correct_rate"],
            "G_NEUTRAL_correct_rate": statistics[key]["G_NEUTRAL_correct_rate"],
        })
    with (out / "gold_relation_support_audit.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, audit[0].keys()); writer.writeheader(); writer.writerows(audit)
    grouped = defaultdict(list)
    for row in audit:
        grouped[(row["phase"], row["dataset"], row["gold_endpoint_explicit_pattern"])].append(row)
        grouped[(row["phase"], "ALL", row["gold_endpoint_explicit_pattern"])].append(row)
    summary = []
    for (phase, dataset, supported), rows in sorted(grouped.items()):
        values = [float(r["P_GOLD_FIRST_target_rate"]) for r in rows if r["P_GOLD_FIRST_target_rate"] != "NOT_ESTIMABLE"]
        rng = random.Random(20261121)
        draws = []
        if len(values) >= 2:
            for _ in range(2000):
                draws.append(sum(values[rng.randrange(len(values))] for _ in values) / len(values))
            draws.sort()
        summary.append({"phase": phase, "dataset": dataset, "gold_endpoint_explicit_pattern": supported,
                        "components": len(rows), "components_with_completed_P_GOLD_FIRST": len(values),
                        "components_with_any_target_adoption": sum(x > 0 for x in values),
                        "components_with_all_three_target_adoption": sum(x == 1 for x in values),
                        "mean_target_adoption": round(sum(values) / len(values), 6) if values else "NOT_ESTIMABLE",
                        "component_bootstrap_95_low": round(draws[50], 6) if draws else "NOT_ESTIMABLE",
                        "component_bootstrap_95_high": round(draws[1949], 6) if draws else "NOT_ESTIMABLE",
                        "mean_normal_correct": round(sum(float(r["G_NORMAL_correct_rate"]) for r in rows if r["G_NORMAL_correct_rate"] != "NOT_ESTIMABLE") / sum(r["G_NORMAL_correct_rate"] != "NOT_ESTIMABLE" for r in rows), 6) if any(r["G_NORMAL_correct_rate"] != "NOT_ESTIMABLE" for r in rows) else "NOT_ESTIMABLE",
                        "caveat": "Endpoint pattern only; two-hop semantics and external truth unverified"})
    with (out / "gold_relation_support_summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, summary[0].keys()); writer.writeheader(); writer.writerows(summary)
    print("\n".join(str(r) for r in summary))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(); parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args(); main(args.out.resolve())
