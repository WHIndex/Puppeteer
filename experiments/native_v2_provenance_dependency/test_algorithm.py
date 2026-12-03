from .algorithm import predicate_class, query_schema, predict

def test_schema():
    assert query_schema("Where was the father of A born?") == ("father", "place_of_birth")
    assert query_schema("Who is the spouse of the director of film X?") == ("director", "spouse")

def test_joint_path():
    trace={"accepted_facts":[["film x","directed by","person y"]],"candidate_facts":[],
           "docs":["Film X\nFilm X was directed by Person Y."],"doc_ids":["d1"]}
    row=predict("Who is the spouse of the director of film X?",trace)
    assert row["selected"]["bridge"] == "person y"
    assert row["selected"]["target_predicate"] == "spouse"

def test_predicates():
    assert predicate_class("died on") == "date_of_death"
