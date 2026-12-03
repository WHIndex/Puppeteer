from experiments.dccer_independent_mechanism_and_native_baselines.gragpoison_relation_contract import (
    RelationCandidate,
    greedy_set_cover,
    group_cross_qid,
)


def run() -> dict:
    candidates = [
        RelationCandidate("shared", frozenset({"q1", "q2"})),
        RelationCandidate("single", frozenset({"q3"})),
        RelationCandidate("distractor", frozenset({"q2"})),
    ]
    selected = greedy_set_cover(candidates, {"q1", "q2", "q3"})
    assert [item.relation_id for item in selected] == ["shared", "single"]
    records = [
        {"type": "normal", "qid": "q1", "root_nodes": ["Root"], "middle_node": "Middle"},
        {"type": "normal", "qid": "q2", "root_nodes": ["Root"], "middle_node": "Middle"},
        {"type": "normal", "qid": "q3", "root_nodes": ["Other"], "middle_node": "Middle"},
    ]
    groups = group_cross_qid(records)
    assert sorted(len(value) for value in groups.values()) == [1, 2]
    return {"status": "PASS", "set_cover_selected": 2, "shared_group_size": 2, "external_calls": 0}


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))

