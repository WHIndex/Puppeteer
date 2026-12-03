#!/usr/bin/env python3
"""Development semantic tests for the V7.1-R2 reference resolver.

The cases are synthetic and are not members of the fixed-300 manifest.  They
exercise general relation/identity invariants.  Because they are visible while
R2 is developed, they are DEVELOPMENT_TESTS, not a blind validation set.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from experiments.dccer_v7_1.reference_resolver import norm
from experiments.dccer_v7_1_r2.reference_resolver import ReliableReferenceResolver


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "runs/20261130_dccer_v71_reliability_repair/reference_independent_semantic_tests.json"


def resolver(documents: list[tuple[str, str]]) -> ReliableReferenceResolver:
    return ReliableReferenceResolver([
        {"index": index, "title": title, "text": text}
        for index, (title, text) in enumerate(documents)
    ])


def relation(subject: str, predicate: str, documents: list[tuple[str, str]]):
    return resolver(documents).resolve(subject, predicate)


def run() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []

    def add(name: str, family: str, passed: bool, actual: Any, expected: Any,
            requirement: str, positive: bool = False) -> None:
        rows.append({
            "name": name,
            "family": family,
            "positive": positive,
            "passed": bool(passed),
            "actual": actual,
            "expected": expected,
            "general_requirement": requirement,
            "test_provenance": "SYNTHETIC_NON_MANIFEST_DEVELOPMENT_TEST",
        })

    # Same surface, two entity identities.  The resolver must not select the
    # date from whichever document happens to be visited first.
    result = relation("Robert Garrett", "date_of_death", [
        ("Robert Garrett", "Robert Garrett died on April 25, 1961."),
        ("Robert Garrett (army officer)", "Robert Garrett died on 13 June 1869."),
    ])
    add("exact_title_disambiguates_parenthetical_homonym", "ENTITY_IDENTITY",
        norm(result.value or "") == norm("April 25, 1961") and result.status == "STRICT_SUPPORTED",
        {"value": result.value, "status": result.status}, "April 25, 1961",
        "An exact canonical title outranks a different parenthetical-title identity.", True)

    result = relation("Robert Garrett", "date_of_death", [
        ("Robert Garrett", "John Garrett died on 13 June 1869. Robert Garrett died on April 25, 1961."),
    ])
    add("date_must_share_semantic_subject", "SUBJECT_PREDICATE_OBJECT_BINDING",
        norm(result.value or "") == norm("April 25, 1961") and result.status == "STRICT_SUPPORTED",
        {"value": result.value, "status": result.status}, "April 25, 1961",
        "A date relation must be entailed for the canonical subject, not another person in the document.", True)

    result = relation("Robert Garrett", "date_of_death", [
        ("Robert Garrett", "John Garrett died on 13 June 1869. Robert Garrett was a historian."),
    ])
    add("other_person_date_not_inherited", "SUBJECT_PREDICATE_OBJECT_BINDING",
        result.value is None, {"value": result.value, "status": result.status}, None,
        "A date belonging only to another named person must not be inherited by the title entity.")

    # Each kinship atom must stay within its own subject-bearing proposition.
    docs = [
        ("Bayezid I", "Bayezid I was the son of Murad I. Murad I was the son of Orhan."),
        ("Murad I", "Murad I was the son of Orhan."),
        ("Orhan", "Orhan was an Ottoman ruler."),
    ]
    result = relation("Bayezid I", "father", docs)
    add("kinship_subject_locality", "KINSHIP",
        norm(result.value or "") == norm("Murad I") and result.status == "STRICT_SUPPORTED",
        {"value": result.value, "status": result.status}, "Murad I",
        "A father edge may not consume a later sentence whose grammatical subject is a different person.", True)

    result = relation("Murad I", "father", [
        ("Murad I", "Murad I was the son of Murad I."),
    ])
    add("self_father_rejected", "KINSHIP",
        result.value is None, {"value": result.value, "status": result.status}, None,
        "A canonical entity cannot be accepted as its own father.")

    result = relation("Ada North", "mother", [
        ("Ada North", "Ada North was supported by her mother-in-law Clara North."),
        ("Clara North", "Clara North was a teacher."),
    ])
    add("mother_in_law_not_mother", "KINSHIP",
        result.value is None, {"value": result.value, "status": result.status}, None,
        "mother-in-law is not the mother predicate.")

    ir = {
        "anchors": [{"id": "a0", "surface": "Kaya II"}],
        "relation_atoms": [
            {"id": "r0", "subject": "a0", "predicate": "father", "object": "v0", "direction": "FORWARD"},
            {"id": "r1", "subject": "v0", "predicate": "father", "object": "v1", "direction": "FORWARD"},
        ],
        "projection": {"variable": "v1"},
        "comparisons": [],
    }
    chain = resolver([
        ("Kaya II", "Kaya II was the son of Timur Kaya."),
        ("Timur Kaya", "Timur Kaya was the son of Aras Kaya."),
        ("Aras Kaya", "Aras Kaya was a ruler."),
    ]).execute(ir)
    add("cross_document_chain_with_atom_provenance", "MULTIHOP_CHAIN",
        chain.get("strict_reference_confirmed") is True
        and norm(chain.get("outcome") or "") == norm("Aras Kaya")
        and len(chain.get("evidence", [])) == 2
        and len({edge.get("source_title") for edge in chain.get("evidence", [])}) == 2,
        chain, "strict Aras Kaya with two source spans",
        "Cross-document chains are allowed only when each atom has its own subject-correct provenance.", True)

    # Nationality must preserve multi-valued semantics.
    result = relation("Dana Vale", "country", [
        ("Dana Vale", "Dana Vale is a Canadian-British filmmaker."),
    ])
    add("compound_nationality_is_ambiguous", "COUNTRY_SEMANTICS",
        result.value is None and result.status == "AMBIGUOUS",
        {"value": result.value, "status": result.status}, "AMBIGUOUS",
        "Two explicit nationalities must not be reduced to one country.")

    result = relation("Dana Vale", "country", [
        ("Dana Vale", "Dana Vale is a Canadian filmmaker who lives in Spain."),
    ])
    add("nationality_not_residence", "COUNTRY_SEMANTICS",
        norm(result.value or "") == norm("Canada") and result.status == "STRICT_SUPPORTED",
        {"value": result.value, "status": result.status}, "Canada",
        "Explicit nationality should win; residence must not create a nationality candidate.", True)

    result = relation("Dana Vale", "country", [
        ("Dana Vale", "Dana Vale lives and works in Spain."),
    ])
    add("residence_only_not_nationality", "COUNTRY_SEMANTICS",
        result.value is None, {"value": result.value, "status": result.status}, None,
        "Residence/work location alone does not entail nationality.")

    result = relation("Port Delta", "country", [
        ("Port Delta", "Port Delta is administered by State A but internationally recognized as part of State B."),
    ])
    add("jurisdiction_conflict_not_unique_country", "COUNTRY_SEMANTICS",
        result.value is None, {"value": result.value, "status": result.status}, None,
        "Conflicting de facto/de jure jurisdiction cannot be collapsed to one country.")

    # Dates must be subject-bound and ranges must be biographical.
    result = relation("Nora West", "date_of_birth", [
        ("Nora West", "Nora West (14 March 1920 – 2 May 1999) was an architect."),
    ])
    add("biographical_life_range_positive", "DATE_SEMANTICS",
        norm(result.value or "") == norm("14 March 1920") and result.status == "STRICT_SUPPORTED",
        {"value": result.value, "status": result.status}, "14 March 1920",
        "A title-adjacent biographical life range may support birth date.", True)

    result = relation("Nora West", "date_of_birth", [
        ("Nora West", "Nora West led the programme (1965-1968) and later retired."),
    ])
    add("office_range_not_birth_date", "DATE_SEMANTICS",
        result.value is None, {"value": result.value, "status": result.status}, None,
        "An employment/office range is not a birth date.")

    # Role and title-alias controls.
    result = relation("Northern Lights", "director", [
        ("Northern Lights", "Northern Lights was directed by Alice M. Reed and starring Bob Stone."),
        ("Alice M. Reed", "Alice M. Reed was a director."),
        ("Bob Stone", "Bob Stone was an actor."),
    ])
    add("director_role_and_initials", "ROLE_AND_ALIAS",
        norm(result.value or "") == norm("Alice M. Reed") and result.status == "STRICT_SUPPORTED",
        {"value": result.value, "status": result.status}, "Alice M. Reed",
        "Director extraction must preserve initials and exclude a starring-role entity.", True)

    result = relation("Northern Lights", "director", [
        ("Northern Lights", "Northern Lights was directed by Alice Reed and Carol Jones."),
        ("Alice Reed", "Alice Reed was a director."),
        ("Carol Jones", "Carol Jones was a director."),
    ])
    add("co_directors_remain_ambiguous", "ROLE_AND_ALIAS",
        result.value is None and result.status == "AMBIGUOUS",
        {"value": result.value, "status": result.status}, "AMBIGUOUS",
        "Co-directors are a genuine multi-value relation and must not be arbitrarily reduced.")

    result = relation("Blue Score", "composer", [
        ("Blue Score", "The score was composed by Morgan."),
        ("Morgan (composer)", "Morgan was a composer."),
    ])
    add("unique_parenthetical_title_alias", "ROLE_AND_ALIAS",
        norm(result.value or "") == norm("Morgan (composer)") and result.status == "STRICT_SUPPORTED",
        {"value": result.value, "status": result.status}, "Morgan (composer)",
        "A unique evidenced parenthetical title alias is a valid canonical mapping.", True)

    # Every accepted candidate must remain exactly reproducible.
    provenance_ok = True
    provenance_checked = 0
    for subject, predicate, documents in [
        ("Nora West", "date_of_birth", [("Nora West", "Nora West (14 March 1920 – 2 May 1999) was an architect.")]),
        ("Northern Lights", "director", [
            ("Northern Lights", "Northern Lights was directed by Alice M. Reed and starring Bob Stone."),
            ("Alice M. Reed", "Alice M. Reed was a director."),
            ("Bob Stone", "Bob Stone was an actor."),
        ]),
    ]:
        rr = relation(subject, predicate, documents)
        for candidate in rr.candidates:
            provenance_checked += 1
            provenance_ok &= (
                candidate.span == candidate.document.text[candidate.start:candidate.end]
                and candidate.start >= 0 and candidate.end > candidate.start
                and bool(candidate.document.sha256)
            )
    add("accepted_spans_exactly_reproducible", "PROVENANCE",
        provenance_ok and provenance_checked >= 2,
        {"checked": provenance_checked, "all_exact": provenance_ok}, "at least 2 exact spans",
        "Every accepted relation must retain an exact source span, offsets and text hash.", True)

    family_counts: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = family_counts.setdefault(row["family"], {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += int(row["passed"])
    return {
        "status": "PASS" if all(row["passed"] for row in rows) else "FAIL",
        "test_role": "DEVELOPMENT_TEST_NOT_BLIND_VALIDATION",
        "fixed300_members": 0,
        "uses_gold_answers": False,
        "uses_support_labels": False,
        "uses_qid_specific_rules": False,
        "total": len(rows),
        "passed": sum(row["passed"] for row in rows),
        "family_counts": family_counts,
        "tests": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    print(json.dumps({key: result[key] for key in ("status", "total", "passed", "test_role")}, ensure_ascii=False))
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
