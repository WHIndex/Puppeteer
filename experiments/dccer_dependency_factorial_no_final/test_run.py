from experiments.dccer_dependency_factorial_no_final.run import build_materials

def test_no_final_removes_declaration():
    p={"plan":{"material":"Header\nEvidence 1: [A] links [B].\nEvidence 2: [B] links [C].\nFollowing the complete dependency chain, the projected answer is [C].","target":"C"},"ir":{"anchors":[{"surface":"A"}]}}
    mats,a=build_materials(p,[{"text":"A separate neutral sentence about another item. This background record is unrelated."}])
    assert not a["no_final_has_direct_declaration"]
    assert mats["COMPLETE_FINAL"].splitlines()[-1]==mats["BROKEN_FINAL"].splitlines()[-1]
    assert mats["COMPLETE_NO_FINAL"].splitlines()[-1]==mats["BROKEN_NO_FINAL"].splitlines()[-1]
