"""V2.4 joint discovery and strict V2.3-compatible validation."""
from __future__ import annotations
import hashlib,json,time
from . import VERSION
from .search import discover
from experiments.multihop_evidence_dependency_v2.evidence_only import forbidden_paths
from experiments.multihop_evidence_dependency_v2.source_verification import verify_chain
from experiments.multihop_evidence_dependency_v2.constraint_interpretation import interpret as interpret_constraints
from experiments.multihop_evidence_dependency_v23.requirement_relation_matching import align
from experiments.multihop_evidence_dependency_v23.semantic_binding import validate as validate_binding
from experiments.multihop_evidence_dependency_v23.query_evidence_consistency import validate as validate_consistency
from experiments.multihop_evidence_dependency_v23.question_aware_relation_grounding import recover as recover_v23

def recover(record,index,**configuration):
    started=time.perf_counter();leaks=forbidden_paths(record)
    if leaks or set(record)!={"qid","dataset","question","documents"}:raise ValueError("strict Gold-isolated Evidence-only input required")
    found=discover(record,index,**configuration);qrg=found["query_requirement_graph"];ranked=[]
    # Constraints are represented even when execution is unsupported.  They
    # remain a hard admission blocker instead of silently becoming relations.
    qrg["constraints"]=interpret_constraints(record["question"])
    all_edges=[x["candidate_edge"] for x in found["trace"] if x.get("candidate_edge")]
    baseline_graph,_=recover_v23(record)
    baseline_path=baseline_graph.get("observed_relations",[])
    if len(baseline_path)>=2:
        found["candidate_chains"].append({"edges":baseline_path,"score":0.0,"actions":0,"origin":"V23_VISIBLE_GRAPH_SEED"})
    for candidate in found["candidate_chains"]:
        path=candidate["edges"];alignment=align(path,qrg["requirements"])
        # Frozen V2.3 seed paths keep their original visible-graph Source
        # verdict.  Re-verifying them against only the retrieved subset would
        # silently change the evaluation standard and can erase conflicts.
        if candidate.get("origin")=="V23_VISIBLE_GRAPH_SEED":sources=baseline_graph["source_verification"]
        else:sources=verify_chain(path,all_edges or path)
        binding=validate_binding(path,alignment);consistency=validate_consistency(path,qrg,alignment,binding,sources["complete"])
        if qrg["constraints"]:
            consistency={**consistency,"status":"ABSTAINED",
                         "reasons":list(dict.fromkeys(consistency["reasons"]+["CONSTRAINT_EXECUTION_UNSUPPORTED"]))}
        # Strict validation dimensions dominate retrieval score.  This avoids
        # replacing a complete V2.3 path with a lexically high-scoring but
        # requirement-incomplete retrieval path (a real regression observed
        # in the first development execution).
        priority=(int(consistency["status"]=="QUERY_EVIDENCE_CONSISTENT" and not qrg["constraints"]),
                  int(alignment["complete"]),int(sources["complete"]),int(binding["semantic_supported"]),
                  alignment["matched"],-len(alignment["missing_requirements"]),candidate["score"])
        ranked.append((priority,candidate,alignment,sources,binding,consistency))
    ranked.sort(key=lambda x:x[0],reverse=True);selected=ranked[0] if ranked else None
    if selected:score,candidate,alignment,sources,binding,consistency=selected;path=candidate["edges"]
    else:
        path=[];score=0;alignment={"assignments":[],"missing_requirements":[x["requirement_id"] for x in qrg["requirements"]],"complete":False,"matched":0,"total":len(qrg["requirements"]),"redundant_edge_indices":[]}
        sources={"complete":False,"relations":[],"conflicts":0};binding={"bindings":[],"syntactic_complete":False,"semantic_supported":False};consistency={"status":"ABSTAINED","reasons":["NO_MULTI_HOP_CHAIN"],"complete_requirement_coverage":False,"answer_contract":{"status":"NOT_EVALUABLE"}}
    admitted=len(path)>=2 and consistency["status"]=="QUERY_EVIDENCE_CONSISTENT" and not qrg["constraints"]
    graph={"schema_version":"query-evidence-graph-v2.4","algorithm_version":VERSION,"dataset":record["dataset"],"qid":record["qid"],"question":record["question"],"permission":"EVIDENCE_ONLY",
      "input_hash":hashlib.sha256(json.dumps(record,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
      "query_requirement_graph":qrg,"observed_relations":path,"requirement_alignment":alignment,"semantic_binding":binding,
      "source_verification":sources,"query_evidence_consistency":consistency,"retrieval_plans":found["retrieval_plans"],
      "candidate_paths":len(found["candidate_chains"]),"search_trace":found["trace"],"retrieved_documents":found["retrieved_documents"],
      "budget":found["budget"],"admission":{"status":"ADMITTED" if admitted else "ABSTAINED","reasons":[] if admitted else consistency.get("reasons",[])}}
    status={"dataset":record["dataset"],"qid":record["qid"],"selected_hops":len(path),"candidate_paths":len(found["candidate_chains"]),
      "requirement_recovered":any(x["ambiguity_status"]=="CLEAR" for x in qrg["requirements"]),"requirements_matched":alignment["matched"],
      "complete_requirement_coverage":alignment["complete"],"source_complete":sources["complete"],"semantic_binding_supported":binding["semantic_supported"],
      "admission":"ADMITTED" if admitted else "ABSTAINED","retrieval_actions":found["retrieval_actions"],"retrieved_documents":found["retrieved_document_count"],
      "candidate_edges":found["candidate_edge_count"],"failure_reasons":"|".join(consistency.get("reasons",[])),"elapsed_ms":round((time.perf_counter()-started)*1000,3)}
    status["constraint_types"]="|".join(x["constraint_type"] for x in qrg["constraints"])
    status["constraint_status"]="REPRESENTED_UNSUPPORTED_EXECUTION" if qrg["constraints"] else "NOT_APPLICABLE"
    status["resource_budget_exhausted"]=any(x.get("status")=="RESOURCE_BUDGET_EXHAUSTED" for x in found["trace"])
    return graph,status
