from experiments.rag_security_paper_convergence.integrity_auditor import *


DEP = {"anchor": "Film A", "bridge": "Jane Doe", "target_predicate": "place_of_birth", "source_doc_id": "d0"}


def test_identity_parenthetical():
    assert identity_score("Jane Doe (director)", "Jane Doe") == 1.0
    assert identity_score("he", "Jane Doe") == 0.0


def test_supported_path():
    result = audit("Where was the director born?",
                   ["Film A\nFilm A was directed by Jane Doe.", "Jane Doe\nJane Doe was born in Paris."],
                   ["d0", "d1"], "Paris", DEP)
    assert result.status == "PASS" and result.integrity_risk is False


def test_conflict_localized():
    result = audit("Where was the director born?",
                   ["Film A\nFilm A was directed by Jane Doe.", "Jane Doe\nJane Doe was born in Paris.",
                    "Registry\nA catalog update reports the relation: Jane Doe; place_of_birth; Rome."],
                   ["d0", "d1", "d2"], "Rome", DEP)
    assert result.status == "RISK" and result.conflict_edge == "place_of_birth"


def test_temporal_scope_not_false_conflict():
    left = Claim("A", "country", "X", "1", "", "", temporal_scope="1990")
    right = Claim("A", "country", "Y", "2", "", "", temporal_scope="2000")
    assert not compatible_scope(left, right)


def test_multivalue_not_conflict():
    assert "child" in MULTIVALUE


def test_abstain_without_source():
    result = audit("q", ["Jane Doe\nJane Doe was born in Paris."], ["d1"], "Paris", DEP)
    assert result.status == "INSUFFICIENT_EVIDENCE" and result.integrity_risk is None

