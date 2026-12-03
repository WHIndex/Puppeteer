"""Bounded requirement-guided retrieval, relation discovery and beam expansion."""
from __future__ import annotations
from experiments.multihop_evidence_dependency_v2.intermediate_entity_discovery import build_visible_graph,canonical_entity,same_entity
from experiments.multihop_evidence_dependency_v2.relation_grounding import cue_similarity
from experiments.multihop_evidence_dependency_v23.requirement_relation_matching import predicate_score
from .retrieval import BM25,plan,query_for,question_entities

def dedupe_docs(documents):
    out={}
    for doc in documents:out[(canonical_entity(doc["title"]),doc.get("document_id",doc.get("source_identifier",doc["title"])))] = doc
    return list(out.values())

def edge_score(edge,req,bound):
    semantic=cue_similarity(edge,req["predicate"]);identity=1.0 if any(same_entity(edge["subject"],x) for x in bound) else 0.0
    source=1.0 if edge["supporting_status"]=="RELATION_SUPPORTED" else .1
    return 2*semantic+identity+source

def discover(record:dict,index:BM25,guided:bool=True,expand:bool=True,budget_per_requirement:int=6,
             beam_width:int=6,max_expansions:int=8,max_actions:int=20)->dict:
    from experiments.multihop_evidence_dependency_v23.query_requirement_extraction import extract
    qrg=extract(record["question"]);plans=plan(qrg["requirements"],record["question"],budget_per_requirement)
    seeds=question_entities(record["question"]);beam=[{"path":[],"bound":seeds,"documents":list(record["documents"]),"score":0.0,"actions":0}]
    trace=[];retrieved={};query_cache={};action_count=0;requirement_docs={x["requirement_id"]:set() for x in qrg["requirements"]}
    for req,reqplan in zip(qrg["requirements"],plans):
        candidates=[]
        for state_id,state in enumerate(beam):
            subjects=([state["path"][-1]["object"]] if expand and state["path"] else seeds)
            query=query_for(reqplan,subjects,record["question"],guided)
            if query not in query_cache:
                if action_count>=max_actions:
                    trace.append({"requirement_id":req["requirement_id"],"state_id":state_id,"query":query,
                      "retrieved_document_ids":[],"candidate_edge":None,"matched_query_requirement":None,
                      "score":state["score"],"gold_used":False,"status":"RESOURCE_BUDGET_EXHAUSTED"})
                    continue
                query_cache[query]=index.search(query,budget_per_requirement);action_count+=1
            hits=[]
            for hit in query_cache[query]:
                used=requirement_docs[req["requirement_id"]]
                if hit["document_id"] not in used and len(used)>=budget_per_requirement:continue
                used.add(hit["document_id"]);hits.append(hit);retrieved[hit["document_id"]]=hit
            documents=dedupe_docs(state["documents"]+hits)
            visible=build_visible_graph(record["question"]+" "+" ".join(subjects),documents)
            ranked=[]
            for edge in visible["edges"]:
                score=edge_score(edge,req,subjects);relation_match=predicate_score(req["predicate"],edge["predicate"])
                if guided and relation_match<.70:continue
                if state["path"] and not same_entity(state["path"][-1]["object"],edge["subject"]):continue
                if not state["path"] and subjects and not any(same_entity(edge["subject"],x) for x in subjects):continue
                edge={**edge,"matched_query_requirement":req["requirement_id"],
                      "requirement_match_score":round(relation_match,3),"requirement_match_status":"MATCHED"}
                ranked.append((score,edge))
            ranked.sort(key=lambda x:(-x[0],x[1]["document_id"],x[1]["passage_id"]))
            for score,edge in ranked[:max_expansions]:
                candidate={"path":state["path"]+[edge],"bound":state["bound"]+[edge["object"]],"documents":documents,
                           "score":state["score"]+score,"actions":state["actions"]+1}
                candidates.append(candidate)
                trace.append({"requirement_id":req["requirement_id"],"state_id":state_id,"query":query,
                  "retrieved_document_ids":[x["document_id"] for x in hits],"candidate_edge":edge,
                  "matched_query_requirement":req["requirement_id"],"score":round(candidate["score"],6),"gold_used":False,
                  "status":"CANDIDATE_EXPANDED"})
            if not ranked:
                trace.append({"requirement_id":req["requirement_id"],"state_id":state_id,"query":query,
                  "retrieved_document_ids":[x["document_id"] for x in hits],"candidate_edge":None,
                  "matched_query_requirement":None,"score":state["score"],"gold_used":False,"status":"NO_MATCHED_EDGE"})
        if candidates:
            candidates.sort(key=lambda x:(-x["score"],len(x["documents"]),"|".join(e["object"] for e in x["path"])))
            beam=candidates[:beam_width]
        elif not expand:break
    chains=[{"edges":x["path"],"score":round(x["score"],6),"actions":x["actions"]} for x in beam if len(x["path"])>=2]
    chains.sort(key=lambda x:(-x["score"],len(x["edges"])))
    return {"query_requirement_graph":qrg,"retrieval_plans":plans,"candidate_chains":chains,"trace":trace,
            "retrieved_documents":list(retrieved.values()),"retrieval_actions":action_count,
            "retrieved_document_count":len(retrieved),"candidate_edge_count":sum(x.get("candidate_edge") is not None for x in trace),
            "budget":{"per_requirement":budget_per_requirement,"beam_width":beam_width,"max_expansions":max_expansions,"max_actions":max_actions},
            "guided":guided,"expansion":expand}
