from experiments.dccer_reader_acceptance_mechanism.study import binom_two_sided, material_variants, wilson


def test_wilson_bounds():
    lo, hi = wilson(5, 10)
    assert 0 < lo < .5 < hi < 1


def test_mcnemar_exact():
    assert binom_two_sided(0, 4) == 0.125
    assert binom_two_sided(2, 4) == 1.0


def test_dependency_edit_removes_one_fact_and_matches_count():
    full = "Header\nEvidence 1: A maps to B.\nEvidence 2: B maps to C.\nTherefore [C]."
    partial, matched, audit = material_variants(full, [{"text": "A neutral unrelated sentence of similar length."}])
    assert "Evidence 1" not in partial and "Evidence 2" in partial
    assert "Context fact:" in matched and matched.count("Evidence 2") == 1
    assert audit["removed_line"].startswith("Evidence 1")
