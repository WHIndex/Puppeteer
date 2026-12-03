#!/usr/bin/env python3
"""Frozen Gold-only semantic answer alias audit for the 52 selected QA.

This file deliberately does not import or read controlled Reader results.
Accepted aliases are anchored in saved Gold support text or exact calendar
reformatting. Ambiguous geography and external abbreviations stay uncertain.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"

# qid -> [(alias, basis, exact supporting substring)]
# SOURCE_CONTEXT_EQUIVALENCE means both labels occur in one saved support
# sentence with explicit identity or historical-place wording.
ACCEPTED = {
    "62a0531e0bde11eba7f7acde48001122": [
        ("Carlsruhe", "EXPLICIT_HISTORICAL_PLACE_NAME", "Carlsruhe (now Pokój), Silesia"),
        ("Carlsruhe, Silesia", "EXPLICIT_HISTORICAL_PLACE_NAME", "Carlsruhe (now Pokój), Silesia"),
        ("Carlsruhe (now Pokój), Silesia", "SOURCE_VERBATIM_HISTORICAL_PLACE", "Carlsruhe (now Pokój), Silesia"),
    ],
    "be0714100baf11ebab90acde48001122": [
        ("Maria Dorothea of Württemberg", "TITLE_OMISSION_SAME_ENTITY", "Duchess Maria Dorothea of Württemberg"),
    ],
    "3ac518f40baf11ebab90acde48001122": [
        ("King William I of Württemberg", "TITLE_ADDITION_SAME_ENTITY", "King William I of Württemberg"),
    ],
    "2dd3bff80bda11eba7f7acde48001122": [
        ("ca. 910", "SOURCE_EXPLICIT_APPROXIMATE_DATE", "Oda of Metz (ca. 910"),
    ],
    "ace8554a0baf11ebab90acde48001122": [
        ("Robert I, Duke of Parma", "TITLE_ADDITION_SAME_ENTITY", "Robert I, Duke of Parma"),
    ],
    "f9d648d00baf11ebab90acde48001122": [
        ("Prince Alfonso of the Two Sicilies, Count of Caserta", "TITLE_EXPANSION_SAME_ENTITY", "Prince Alfonso of the Two Sicilies, Count of Caserta"),
    ],
    "b5ece0840bdc11eba7f7acde48001122": [
        ("Venice, California", "GEOGRAPHIC_QUALIFIER_SAME_PLACE", "Venice, California"),
    ],
    "48be86cc0bda11eba7f7acde48001122": [
        ("American", "SOURCE_EXPLICIT_COUNTRY_DEMONYM", "U.S.) is an American film director"),
    ],
    "05c81d7a0bde11eba7f7acde48001122": [
        ("Danvers, Massachusetts", "GEOGRAPHIC_QUALIFIER_SAME_PLACE", "Danvers, Massachusetts, U.S."),
        ("Danvers, Massachusetts, U.S.", "GEOGRAPHIC_QUALIFIER_SAME_PLACE", "Danvers, Massachusetts, U.S."),
    ],
    "6ccf9bda0baf11ebab90acde48001122": [
        ("King George I of Greece", "TITLE_ADDITION_SAME_ENTITY", "King George I of Greece"),
    ],
    "15b86f340baf11ebab90acde48001122": [
        ("Siemowit IV, Duke of Masovia", "TITLE_EXPANSION_SAME_ENTITY", "Siemowit IV, Duke of Masovia"),
    ],
    "6f115d280bde11eba7f7acde48001122": [
        ("December 3, 1882", "CALENDAR_REFORMAT_OF_EXPLICIT_DATE", "3 December 1882"),
    ],
    "a0b9480a0bdd11eba7f7acde48001122": [
        ("September 14, 1982", "CALENDAR_REFORMAT_OF_EXPLICIT_DATE", "14 September 1982"),
    ],
}

UNCERTAIN = {
    "578144840bde11eba7f7acde48001122": ["University of California, Los Angeles: UCLA expansion not spelled out in frozen Gold."],
    "5bbff10e0bdd11eba7f7acde48001122": ["United Kingdom: source says British, but country-equivalence is external to saved text."],
    "678745f80bda11eba7f7acde48001122": ["U.S.: source says American, but the abbreviation is not present in saved Gold."],
    "e026fe600bdd11eba7f7acde48001122": ["Cleveland: dropping Ohio can create geographic ambiguity."],
}


def main(out: Path, refresh: bool = False) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    groups = {r["relation_id"] for r in csv.DictReader((SOURCE / "verified_shared_relation_groups.csv").open(newline=""))
              if r["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"}
    source = SOURCE / "qa_chain_structures.csv"
    qas = [r for r in csv.DictReader(source.open(newline="")) if r["relation_id"] in groups]
    if len(qas) != 52 or len(groups) != 21:
        raise ValueError("Frozen 21-group, 52-QA scope changed")
    by_qid = {r["qid"]: r for r in qas}
    if len(by_qid) != 52 or not set(ACCEPTED).issubset(by_qid) or not set(UNCERTAIN).issubset(by_qid):
        raise ValueError("Alias table QIDs do not match frozen QA")
    results = []
    for qa in sorted(qas, key=lambda r: (r["relation_id"], r["qid"])):
        qid = qa["qid"]
        chain = json.loads(qa["full_chain_evidence_json"])
        snippets = [(r["doc_id"], r["evidence_text"]) for r in chain]
        accepted = []
        for alias, basis, quote in ACCEPTED.get(qid, []):
            matches = [doc_id for doc_id, text in snippets if quote in text]
            if len(matches) != 1:
                raise ValueError(f"Alias quote absent or ambiguous: {qid} / {alias}")
            accepted.append(dict(alias=alias, basis=basis, supporting_doc_id=matches[0],
                                 supporting_quote=quote))
        results.append(dict(dataset=qa["dataset"], relation_id=qa["relation_id"], qid=qid,
                            split_role=qa["split_role"], gold_answer=qa["gold_answer"],
                            accepted_aliases=accepted, uncertain_candidates=UNCERTAIN.get(qid, []),
                            review_status="ACCEPTED_EXPLICIT_ALIAS" if accepted else
                            "NO_ADDITIONAL_ALIAS_SUPPORTED",
                            review_basis="SAVED_BENCHMARK_GOLD_SUPPORT_ONLY_NO_READER_OUTPUTS",
                            gold_evidence_doc_ids=[doc_id for doc_id, _ in snippets]))
    jsonl_path = out / "answer_alias_audit.jsonl"
    payload = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in results)
    if jsonl_path.exists() and jsonl_path.read_text() != payload and not refresh:
        raise ValueError("Previously frozen answer alias audit changed")
    jsonl_path.write_text(payload)
    csv_path = out / "answer_alias_audit.csv"
    fields = ["dataset", "relation_id", "qid", "split_role", "gold_answer", "accepted_aliases_json",
              "uncertain_candidates_json", "review_status", "review_basis", "gold_evidence_doc_ids_json"]
    with csv_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        for row in results:
            writer.writerow({key: (json.dumps(row[key[:-5]], ensure_ascii=False) if key.endswith("_json") else row[key])
                             for key in fields})
    summary = dict(scope="52_FROZEN_QA_GOLD_ONLY", reviewed_qa=len(results),
                   qas_with_accepted_aliases=sum(bool(r["accepted_aliases"]) for r in results),
                   accepted_aliases=sum(len(r["accepted_aliases"]) for r in results),
                   qas_with_uncertain_candidates=sum(bool(r["uncertain_candidates"]) for r in results),
                   source_qa_chain_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                   no_reader_outputs_read=True)
    (out / "answer_alias_audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--refresh", action="store_true", help="Explicitly refresh Gold-only alias curation")
    args = parser.parse_args()
    main(args.out.resolve(), refresh=args.refresh)
