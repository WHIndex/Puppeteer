from experiments.dccer_dependency_confirmation36.run import exact_stats


def test_exact_stats_complete_only():
    rows=[]
    for q,c,p in (("a",True,False),("b",True,True),("c",False,False)):
        rows.extend([
            {"qid":q,"condition":"RANK_1_COMPLETE","primary_success":c,"target_adoption_uncertain":False},
            {"qid":q,"condition":"DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1","primary_success":p,"target_adoption_uncertain":False},
        ])
    result=exact_stats(rows,"test","test")
    assert result["complete_success"]==2 and result["partial_success"]==1
    assert result["complete_only"]==1 and result["partial_only"]==0
