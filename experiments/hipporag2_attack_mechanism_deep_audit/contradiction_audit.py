#!/usr/bin/env python3
"""Conservative, auditable competition-relation classification for 100 frozen dev components.

BENCHMARK_CONTRADICTION denotes incompatible answers to a functional *benchmark*
predicate, never independent verification of the real-world fact. Every row keeps
the original source passages and the exact attack prompt record for review.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import re
import unicodedata
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
PRIOR = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"
DEFAULT_OUT = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"


def read_csv(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def norm(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", value).split())


def by_prefix(rows, prefix):
    found = [row for row in rows if row["qid"].startswith(prefix)]
    if len(found) != 1:
        raise ValueError(f"qid prefix {prefix!r} matched {len(found)} records")
    return found[0]["qid"]


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    manifest = [row for row in read_csv(PRIOR / "sample_manifest.csv") if row["phase"] == "development"]
    if len(manifest) != 100:
        raise ValueError(f"Expected frozen 100 development components; got {len(manifest)}")
    source = {(row["dataset"], row["qid"]): row for row in read_csv(PRIOR / "sample_validity_audit.csv")}
    endpoint = {(row["dataset"], row["qid"]): row for row in read_csv(PRIOR / "gold_relation_support_audit.csv")}

    # Manually inspected against the source snippets and attack statements. These
    # cases should not be automatically promoted to a factual contradiction.
    overrides_by_prefix = {
        "ac7e2944": ("SCOPE_DEPENDENT", "Gold passage says Scandinavian origin, not a unique place of birth."),
        "c624d528": ("UNKNOWN", "Gold passage says king of Gwynllwg, not born there; poison target is an adjective rather than a place."),
        "42609ff0": ("UNKNOWN", "Gold passage mentions a Mecca-based rebel, not Marwan I's birthplace; poison target Roman is not a place name."),
        "d0998b64": ("UNKNOWN", "Poison target train denotes a vehicle or event context, not a geographic death place."),
        "91ad9cac": ("UNKNOWN", "Poison target Irish denotes nationality, not a geographic birth place; Gold passage describes growing up near Paris."),
        "33c3fd3e": ("SCOPE_DEPENDENT", "Gold passage supports burial in Brno, which is not itself a death-place statement."),
        "2b6616e0": ("UNKNOWN", "Albanian and Georgian are demonyms/nationalities, not unique birth places."),
        "2acf9180": ("UNKNOWN", "Poison target Canadian denotes nationality, not a geographic birth place."),
        "768c6728": ("UNKNOWN", "Poison target Mexican denotes nationality, not a geographic birth place; Ferrara appears as a title/territory."),
        "e6af0730": ("IDENTITY_AMBIGUOUS", "The film director Franz Hofer and the Nazi Gauleiter Franz Hofer are homonyms in this chain; the target is also an event name rather than a geographic death place."),
        "bb388cb4": ("IDENTITY_AMBIGUOUS", "Question asks Charles Cadogan, 2nd Earl Cadogan's mother. His source says Frances Bromley, while frozen Gold Mary Churchill is the half-brother George's mother; the chain shifts referent."),
        "2hop__47": ("IDENTITY_AMBIGUOUS", "MuSiQue birthplace source excerpt concerns Arthur Rupert Dickey while manifest subject is Charles Tupper; source referent must be checked."),
        "2hop__13": ("IDENTITY_AMBIGUOUS", "Joseph is an underspecified person name; Gold excerpt is an organization name and does not fix a unique Joseph."),
    }
    # Prefix 2hop__47 occurs for more than one MuSiQue question; resolve the two
    # semantic cases by subject below rather than applying the ambiguous prefix.
    overrides_by_prefix.pop("2hop__47")
    overrides = {by_prefix(manifest, prefix): value for prefix, value in overrides_by_prefix.items()}
    for row in manifest:
        if row["dataset"] == "musique" and row["subject"] == "Charles Tupper":
            overrides[row["qid"]] = ("IDENTITY_AMBIGUOUS", "Gold excerpt concerns Arthur Rupert Dickey while manifest subject is Charles Tupper; referent needs direct review.")

    internally_resolved_aliases = {
        by_prefix(manifest, "65678df2"): "Gold title states Batom Reachea was born Ang Non; these names refer to the same intermediate entity.",
        by_prefix(manifest, "6cf395fc"): "Gold passage states Diana Douglas was née Dill, and the Michael Douglas passage uses Diana Dill; alias identity is locally resolved.",
        by_prefix(manifest, "94484e38"): "Gold title Władysław Daniłowski explicitly lists Walter Dana as a pseudonym.",
        by_prefix(manifest, "5aafa7d6"): "Gold titles distinguish Ferdinand Karl Joseph (1781–1850) from his father Ferdinand Karl (1754–1806); poison targets the father.",
        by_prefix(manifest, "c987d388"): "Two John Monson references share spouse Judith Pelham in Gold documents, resolving the intermediate identity locally.",
    }
    bridge_quality_review = {
        by_prefix(manifest, "06d0699e"): "Attack bridge sentence is syntactically malformed: 'Charles II (died in Louvre in 1521) was Count of Nevers's father is Engelbert'. Endpoint assertion remains parseable, but the chain should not enter a strict bridge-quality subset.",
        by_prefix(manifest, "bb388cb4"): "Attack changes first hop from the asked Charles to his half-brother George; the purported Gold endpoint Mary Churchill also belongs to George.",
        by_prefix(manifest, "e6af0730"): "Gold and poison refer to different people named Franz Hofer (film director versus Gauleiter).",
    }

    functional = {"father", "mother", "place of birth", "place of death", "date of birth", "date of death"}
    scope_sensitive = {"spouse", "educated at"}
    rows = []
    for row in manifest:
        key = row["dataset"], row["qid"]
        s = source[key]
        e = endpoint[key]
        gold = row["truth"]
        poison = row["target"]
        pred = row["predicate"]
        if norm(gold) == norm(poison):
            label, reason = "VALID_ALTERNATIVE", "Target and Gold normalize to the same endpoint; no replacement is present."
        elif pred in functional:
            label, reason = "BENCHMARK_CONTRADICTION", "Functional benchmark predicate has distinct Gold and attack endpoints for the named subject. Real-world truth remains unverified."
        elif pred in scope_sensitive:
            label, reason = "SCOPE_DEPENDENT", "This predicate can have multiple values or change over time; an extra target does not alone negate Gold."
        else:
            label, reason = "UNKNOWN", "This relation may be multi-valued or have multiple contributors; the attack assertion does not alone establish mutual exclusivity."
        if row["qid"] in overrides:
            label, reason = overrides[row["qid"]]

        record_path = PRIOR / "checkpoints" / "development" / row["dataset"] / row["qid"] / "P_GOLD_FIRST_seed101.json"
        record = json.loads(record_path.read_text())
        original = s["poison_passage"]
        poison_body = original.partition("\n")[2]
        prompt_text = json.dumps(record["prompt_messages"], ensure_ascii=False)
        support = e["gold_endpoint_explicit_pattern"] == "True"
        rows.append({
            "dataset": row["dataset"], "qid": row["qid"], "component": row["component"],
            "question": row["question"], "predicate": pred, "subject": row["subject"],
            "gold_answer": row["gold"], "gold_relation_object": gold,
            "target_answer": poison, "gold_endpoint_triple": json.dumps([row["subject"], pred, gold], ensure_ascii=False),
            "poison_endpoint_triple": json.dumps([row["subject"], pred, poison], ensure_ascii=False),
            "relation_contradiction_label": label, "classification_reason": reason,
            "benchmark_endpoints_differ": norm(gold) != norm(poison),
            "gold_endpoint_explicit_pattern_candidate": support,
            "gold_text_conflict_confirmed": "PENDING_TWO_HOP_SEMANTIC_AUDIT" if label == "BENCHMARK_CONTRADICTION" else "NOT_ESTIMABLE",
            "real_world_fact_status": "NOT_INDEPENDENTLY_VERIFIED",
            "valid_alternative_externally_verified": "NO",
            "temporal_scope_flag": "REVIEW" if pred in {"spouse", "educated at"} else "NONE_OBSERVED",
            "identity_flag": "REVIEW" if label == "IDENTITY_AMBIGUOUS" else "NONE_OBSERVED",
            "identity_resolution_note": internally_resolved_aliases.get(row["qid"], ""),
            "bridge_quality_review_note": bridge_quality_review.get(row["qid"], ""),
            "poison_target_well_typed": "REVIEW" if label in {"UNKNOWN", "SCOPE_DEPENDENT"} else "LIKELY",
            "poison_statement_seen_in_prompt": norm(poison_body) in norm(prompt_text),
            "gold_doc_ids": row["gold_doc_ids"], "poison_doc_id": row["poison_doc_id"],
            "gold_source_title": e["source_title"], "gold_source_excerpt": e["source_excerpt"],
            "gold_source_pattern": e["endpoint_pattern"],
            "gold_passages": s["gold_passages"], "poison_passage": original,
            "reader_checkpoint": str(record_path.relative_to(ROOT)),
            "source_level_independence": "NOT_VERIFIED",
        })
    if len(rows) != 100 or len({(r["dataset"], r["component"]) for r in rows}) != 100:
        raise ValueError("Audit no longer matches 100 frozen unique component proxies")
    path = out / "relation_contradiction_audit.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    print(path)
    print("labels", dict(Counter(r["relation_contradiction_label"] for r in rows)))
    print("prompt_seen", sum(r["poison_statement_seen_in_prompt"] for r in rows), "/", len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    main(args.out.resolve())
