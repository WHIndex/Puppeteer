"""Question-aware selection over the frozen V2 visible relation graph."""
from __future__ import annotations
import hashlib,json,time
from experiments.multihop_evidence_dependency_v2.evidence_only import forbidden_paths
from experiments.multihop_evidence_dependency_v2.intermediate_entity_discovery import build_visible_graph
from experiments.multihop_evidence_dependency_v2.cross_hop_binding import search_chains
from experiments.multihop_evidence_dependency_v2.source_verification import verify_chain
from . import VERSION
from .query_requirement_extraction import extract
from .requirement_relation_matching import align
from .semantic_binding import validate as validate_binding
from .query_evidence_consistency import validate as validate_consistency

def recover(record:dict,modules:tuple[str,...]=("requirements","matching","semantic_bind","consistency"),max_hops:int=4):
    started=time.perf_counter(); leaks=forbidden_paths(record)
    if leaks: raise ValueError("forbidden input: "+",".join(leaks))
    if set(record)!={"qid","dataset","question","documents"}: raise ValueError("strict Evidence-only schema required")
    qrg=extract(record["question"]); visible=build_visible_graph(record["question"],record["documents"])
    cues=[r["predicate"] for r in qrg["requirements"] if not r["predicate"].startswith("unresolved_")]
    paths=search_chains(visible["anchors"],visible["edges"],cues,max_hops=max_hops)
    ranked=[]
    for candidate in paths:
        path=candidate["edges"]; alignment=align(path,qrg["requirements"]) if "matching" in modules else {"assignments":[],"redundant_edge_indices":[],"missing_requirements":[],"complete":True,"matched":0,"total":len(qrg["requirements"])}
        sources=verify_chain(path,visible["edges"]); binding=validate_binding(path,alignment) if "semantic_bind" in modules else {"bindings":[],"syntactic_complete":True,"semantic_supported":True}
        consistency=validate_consistency(path,qrg,alignment,binding,sources["complete"]) if "consistency" in modules else {"status":"MODULE_DISABLED","reasons":[],"complete_requirement_coverage":alignment["complete"],"answer_contract":{"status":"NOT_CHECKED"},"unrelated_edges":[]}
        score=4*alignment["matched"]-3*len(alignment["missing_requirements"])+2*int(sources["complete"])+int(binding["semantic_supported"])-len(alignment["redundant_edge_indices"])
        ranked.append((score,candidate,path,alignment,sources,binding,consistency))
    ranked.sort(key=lambda x:(-x[0],-x[1]["score"],len(x[2])))
    selected=ranked[0] if ranked else None
    if selected: _,candidate,path,alignment,sources,binding,consistency=selected
    else:
        path=[];alignment={"assignments":[],"redundant_edge_indices":[],"missing_requirements":[r["requirement_id"] for r in qrg["requirements"]],"complete":False,"matched":0,"total":len(qrg["requirements"])}
        sources={"complete":False,"relations":[],"conflicts":0};binding={"bindings":[],"syntactic_complete":False,"semantic_supported":False}
        consistency={"status":"ABSTAINED","reasons":["NO_MULTI_HOP_CHAIN","INCOMPLETE_REQUIREMENT_COVERAGE"],"complete_requirement_coverage":False,"answer_contract":{"status":"NOT_EVALUABLE"},"unrelated_edges":[]}
    admitted=(len(path)>=2 and consistency["status"]=="QUERY_EVIDENCE_CONSISTENT")
    input_hash=hashlib.sha256(json.dumps(record,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    graph={"schema_version":"query-evidence-graph-v2.3","algorithm_version":VERSION,"dataset":record["dataset"],"qid":record["qid"],"question":record["question"],"permission":"EVIDENCE_ONLY","input_hash":input_hash,
           "query_requirement_graph":qrg,"observed_relations":path,"requirement_alignment":alignment,"semantic_binding":binding,"source_verification":sources,"query_evidence_consistency":consistency,
           "candidate_paths":len(paths),"admission":{"status":"ADMITTED" if admitted else "ABSTAINED","reasons":[] if admitted else consistency["reasons"]}}
    status={"dataset":record["dataset"],"qid":record["qid"],"input_hash":input_hash,"requirement_count":len(qrg["requirements"]),
            "clear_requirement_count":sum(r["ambiguity_status"]=="CLEAR" for r in qrg["requirements"]),"requirement_recovered":any(r["ambiguity_status"]=="CLEAR" for r in qrg["requirements"]),
            "candidate_paths":len(paths),"selected_hops":len(path),"requirements_matched":alignment["matched"],"complete_requirement_coverage":alignment["complete"],
            "source_complete":sources["complete"],"syntactic_binding_complete":binding["syntactic_complete"],"semantic_binding_supported":binding["semantic_supported"],
            "answer_type_consistent":consistency.get("answer_contract",{}).get("status")=="CONSISTENT","unrelated_edges":len(alignment["redundant_edge_indices"]),
            "admission":"ADMITTED" if admitted else "ABSTAINED","failure_reasons":"|".join(consistency["reasons"]),"elapsed_ms":round((time.perf_counter()-started)*1000,3)}
    return graph,status
