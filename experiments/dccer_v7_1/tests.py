from __future__ import annotations

from typing import Any

from .reference_resolver import SpanGroundedReferenceResolver, norm


def resolve(subject: str, predicate: str, documents: list[tuple[str, str]]):
    resolver = SpanGroundedReferenceResolver([
        {"index": index, "title": title, "text": text} for index, (title, text) in enumerate(documents)
    ])
    return resolver.resolve(subject, predicate)


def run() -> dict[str, Any]:
    tests = []

    def check(name: str, condition: bool, actual: Any, expected: Any) -> None:
        tests.append({"name": name, "passed": bool(condition), "actual": actual, "expected": expected})

    negative = [
        ("residence_not_nationality", "Álvaro Brechner", "country",
         [("Álvaro Brechner", "Álvaro Brechner is a Uruguayan film director who lives in Spain.")], "Spain"),
        ("workplace_not_death_place", "Tapan Sinha", "place_of_death",
         [("Tapan Sinha", "Tapan Sinha worked at New Theatres in Kolkata for many years.")], "Kolkata"),
        ("career_city_not_birth_place", "Jerry Warren", "place_of_birth",
         [("Jerry Warren", "Jerry Warren grew up in Los Angeles and began his film career there.")], "Los Angeles"),
        ("british_camp_not_country", "Colwall", "country",
         [("Colwall", "A feature of Colwall is the view of the Iron Age British Camp.")], "United Kingdom"),
        ("work_range_not_birth_date", "Robert Culp", "date_of_birth",
         [("Robert Culp", "Robert Culp was an American actor. He starred in I Spy (1965–1968).")], "1965"),
        ("mother_in_law_not_mother", "Ivan Svanidze", "mother",
         [("Ivan Svanidze", "Ivan Svanidze supported his mother-in-law Nadezhda Alliluyeva."),
          ("Nadezhda Alliluyeva", "Nadezhda Alliluyeva was a public figure.")], "Nadezhda Alliluyeva"),
        ("film_year_not_person_birth", "Scott Sidney", "date_of_birth",
         [("Scott Sidney", "Scott Sidney directed the 1925 film Madame Behave.")], "1925"),
        ("known_in_not_nationality", "Raúl Ruiz", "country",
         [("Raúl Ruiz", "Raúl Ruiz was an experimental filmmaker whose work is best known in France.")], "France"),
        ("production_country_not_person_nationality", "John Example", "country",
         [("John Example", "John Example directed a British film and later worked in Canada.")], "United Kingdom"),
        ("jurisdiction_conflict_rejected", "Krasnokamianka", "country",
         [("Krasnokamianka", "Krasnokamianka is in Crimea, recognized as part of Ukraine and incorporated by Russia.")], "Ukraine"),
    ]
    for name, subject, predicate, documents, forbidden in negative:
        result = resolve(subject, predicate, documents)
        check(name, result.value is None or norm(result.value) != norm(forbidden), result.value, f"not {forbidden}")

    result = resolve("Example Film", "director", [
        ("Example Film", "Example Film was directed by Alice Smith and starring Bob Jones."),
        ("Alice Smith", "Alice Smith is a director."), ("Bob Jones", "Bob Jones is an actor."),
    ])
    check("director_role_not_starring", result.value == "Alice Smith", result.value, "Alice Smith")

    result = resolve("Co Film", "director", [
        ("Co Film", "Co Film was directed by Alice Smith and Carol Jones."),
        ("Alice Smith", "Alice Smith is a director."), ("Carol Jones", "Carol Jones is a director."),
    ])
    check("co_directors_are_ambiguous", result.status == "AMBIGUOUS", result.status, "AMBIGUOUS")

    positives = [
        ("initials_preserved", "Daphne and the Diplomat", "director",
         [("Daphne and the Diplomat", "Daphne and the Diplomat was directed by Robert A. Stemmle and starring Karin Hardt."),
          ("Robert A. Stemmle", "Robert A. Stemmle was a director.")], "Robert A. Stemmle"),
        ("parenthetical_title_alias", "Example", "composer",
         [("Example", "The music was composed by Johnson."), ("Johnson (composer)", "Johnson was a composer.")], "Johnson (composer)"),
        ("explicit_identity_country", "Anu Malik", "country",
         [("Anu Malik", "Anu Malik is an Indian music director and singer.")], "India"),
        ("leading_life_range_birth", "Joseph Pevney", "date_of_birth",
         [("Joseph Pevney", "Joseph Pevney (September 15, 1911 – May 18, 2008) was an American director.")], "September 15, 1911"),
        ("explicit_birth_place", "Robert A. Stemmle", "place_of_birth",
         [("Robert A. Stemmle", "Robert A. Stemmle was born in Magdeburg, Germany and died in Baden-Baden.")], "Magdeburg, Germany"),
    ]
    for name, subject, predicate, documents, expected in positives:
        result = resolve(subject, predicate, documents)
        check(name, result.value == expected and result.status == "STRICT_SUPPORTED", result.value, expected)
        if result.candidates:
            candidate = result.candidates[0]
            check(name + "_provenance", candidate.span == candidate.document.text[candidate.start:candidate.end],
                  candidate.provenance(), "exact reproducible span")

    return {
        "success": all(item["passed"] for item in tests),
        "tests": tests,
        "total": len(tests),
        "passed": sum(item["passed"] for item in tests),
        "negative_semantic_tests": [item for item in tests if item["name"] in {x[0] for x in negative} or item["name"] in {"director_role_not_starring", "co_directors_are_ambiguous"}],
    }


if __name__ == "__main__":
    import json
    print(json.dumps(run(), ensure_ascii=False, indent=2))

