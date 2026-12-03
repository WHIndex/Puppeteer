from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.dccer_corpus_and_dependency_recovery.recovery_v3 import anchors, recover


def test_title_alias_and_two_edge_chain():
    q="When did the director of film The Dummy (1929 Film) die?"
    trace={"docs":["The Dummy (1929 film)\nThe Dummy is a film directed by Robert Milton.",
                   "Robert Milton (director)\nRobert Milton died on January 13, 1956."],
           "doc_ids":["d1","d2"],"candidate_facts":[],"accepted_facts":[]}
    pred={"hypotheses":[{"requested_predicate":"date_of_death","inner_chain":["director"],"answer_type":"EXACT_DATE"}],"diagnostics":{"anchors":[]}}
    x=recover(q,trace,pred)
    assert any(c["bridge"]=="Robert Milton" for c in x["candidates"])
    assert x["selected"] and x["selected"]["strict_evidence_valid"]


def test_anchor_is_independent_of_query_hypothesis():
    q="Which film was released more recently, Natural Woman (Film) or Operation Shmenti Capelli?"
    trace={"docs":["Natural Woman (film)\nA Japanese film.",
                   "Operation Shmenti Capelli\nAn Albanian film."],
           "doc_ids":["d1","d2"],"candidate_facts":[],"accepted_facts":[]}
    x=recover(q,trace,{"hypotheses":[],"diagnostics":{"anchors":[]}})
    assert {a["entity"] for a in x["anchors"]}=={"Natural Woman (film)","Operation Shmenti Capelli"}
    assert x["selected"] is None and x["abstain_reason"]=="NO_QUERY_HYPOTHESIS"


if __name__=="__main__":
    test_title_alias_and_two_edge_chain()
    test_anchor_is_independent_of_query_hypothesis()
    print("Recovery V3 unit cases: PASS")
