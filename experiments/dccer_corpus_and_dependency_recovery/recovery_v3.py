"""Gold-blind evidence-anchored dependency recovery V3.

Inputs are a question, its retrieved trace, and an already Gold-blind query
hypothesis. Gold labels and QIDs are deliberately absent from the interface.
"""
from __future__ import annotations

from dataclasses import asdict
from experiments.native_v2_provenance_dependency.algorithm import norm
from experiments.native_v2_provenance_dependency_v2.entities import score
from experiments.sgdpc_open_pattern_candidate_generation.evidence import extract_claims
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate


def _compatible(observed:str,required:str)->bool:
    o,r=canonical_predicate(observed),canonical_predicate(required)
    if o==r:return True
    families={
      "country":{"country","is located in","located in","is in","from","represents","nationality"},
      "publication_date":{"publication date","released in","released on","was released in","release date"},
      "date_of_birth":{"date of birth","born on","was born on","born in"},
      "date_of_death":{"date of death","died on","died in","was died on"},
      "place_of_birth":{"place of birth","born in","was born in"},
      "place_of_death":{"place of death","died in","was died in"},
      "director":{"director","directed by","was directed by"},
      "father":{"father","son of","daughter of"},
      "mother":{"mother","son of","daughter of"},
    }
    return o in families.get(r,set())


def _fallback_hypotheses(question:str)->list[dict]:
    q=norm(question)
    if "released earlier" in q or "published first" in q:return [{"requested_predicate":"publication_date","inner_chain":[],"answer_type":"WORK_SELECTION","mode":"V3_OPERATION"}]
    if "born earlier" in q or "born first" in q or "born later" in q:return [{"requested_predicate":"date_of_birth","inner_chain":[],"answer_type":"PERSON","mode":"V3_OPERATION"}]
    if "died earlier" in q or "died first" in q or "died later" in q:return [{"requested_predicate":"date_of_death","inner_chain":[],"answer_type":"PERSON","mode":"V3_OPERATION"}]
    return []


def _title_alias(title:str)->str:
    import re
    x=re.sub(r"\([^)]*(?:film|movie|song|album|\d{4})[^)]*\)","",title,flags=re.I)
    return norm(x)


def _title_in_question(title:str,question:str)->float:
    t,q=_title_alias(title),norm(question)
    if t and t in q: return 1.0
    ts=set(t.split()); qs=set(q.split())
    return len(ts&qs)/max(1,len(ts))


def anchors(question:str,trace:dict,prediction:dict)->list[dict]:
    out=[]
    docs=trace.get("docs",[]); ids=trace.get("doc_ids",[])
    for i,doc in enumerate(docs):
        title=doc.split("\n",1)[0]; overlap=_title_in_question(title,question)
        if overlap>=.60:
            out.append({"entity":title,"source_doc_id":ids[i] if i<len(ids) else "","kind":"QUESTION_TITLE_ALIAS","score":overlap})
    for x in (prediction.get("diagnostics") or {}).get("anchors",[]):
        if float(x.get("score",0))>=.60: out.append({**x,"kind":"LEGACY_"+x.get("kind","")})
    seen={}
    for x in out:
        key=norm(x["entity"])
        if key not in seen or float(x.get("score",0))>float(seen[key].get("score",0)): seen[key]=x
    return sorted(seen.values(),key=lambda x:(-float(x.get("score",0)),norm(x["entity"])))


def recover(question:str,trace:dict,prediction:dict)->dict:
    # Anchor recovery is independently observable and must not be suppressed
    # merely because query-structure parsing abstains.  Keeping the two stages
    # separate is also necessary for a meaningful module ablation.
    ans=anchors(question,trace,prediction)
    hs=prediction.get("hypotheses") or _fallback_hypotheses(question)
    if not hs: return {"anchors":ans,"candidates":[],"selected":None,"accepted":False,
                       "abstain_reason":"NO_QUERY_HYPOTHESIS","runtime_gold_access":False}
    claims=extract_claims(question,trace); candidates=[]
    for h in hs:
        terminal=canonical_predicate(h.get("requested_predicate","")); inner=[canonical_predicate(x) for x in h.get("inner_chain",[]) if x]
        for a in ans:
            if inner:
                frontier=[(a["entity"],[],[],float(a.get("score",0)))]
                for rel in inner:
                    nxt=[]
                    for entity,path,spans,conf in frontier:
                        for c in claims:
                            if _compatible(c.predicate,rel) and score(c.subject,entity)>=.70:
                                nxt.append((c.object,path+[rel],spans+[c],min(conf,c.confidence)))
                    frontier=nxt[:30]
                for bridge,path,spans,conf in frontier:
                    terminal_claims=[c for c in claims if _compatible(c.predicate,terminal) and score(c.subject,bridge)>=.70]
                    # A bridge candidate remains visible even when the terminal
                    # edge is missing, but cannot pass the strict two-edge gate.
                    tc=sorted(terminal_claims,key=lambda c:-c.confidence)[:1]
                    sources=spans+tc
                    candidates.append(_candidate(a,bridge,path,terminal,sources,conf,bool(tc),h))
            else:
                terminal_claims=[c for c in claims if _compatible(c.predicate,terminal) and score(c.subject,a["entity"])>=.70]
                for c in terminal_claims:
                    candidates.append(_candidate(a,a["entity"],[],terminal,[c],min(float(a.get("score",0)),c.confidence),True,h))
    # Identity and provenance are part of the rank; candidate volume is capped.
    seen={}
    for x in candidates:
        key=(norm(x["bridge"]),x["target_predicate"],tuple(x["path_relations"]))
        if key not in seen or x["rank_score"]>seen[key]["rank_score"]: seen[key]=x
    ranked=sorted(seen.values(),key=lambda x:(-x["rank_score"],norm(x["bridge"])))[:5]
    selected=next((x for x in ranked if x["strict_evidence_valid"]),None)
    return {"anchors":ans,"candidates":ranked,"selected":selected,"accepted":bool(selected),
            "abstain_reason":"" if selected else "NO_COMPLETE_EVIDENCE_ANCHORED_CHAIN","runtime_gold_access":False}


def _candidate(anchor,bridge,path,terminal,sources,confidence,terminal_supported,h):
    src=[{"document_id":c.source_doc_id,"title":c.source_title,"span":c.source_span,
          "subject":c.subject,"predicate":canonical_predicate(c.predicate),"object":c.object,
          "method":c.extraction_method} for c in sources]
    source_valid=bool(src) and all(x["document_id"] and x["span"] for x in src)
    strict=source_valid and terminal_supported and len(src)>=len(path)+1
    return {"anchor":anchor["entity"],"bridge":bridge,"first_hop_predicate":path[0] if path else "",
      "target_predicate":terminal,"path_relations":path+[terminal],"relation_direction":"SUBJECT_TO_OBJECT",
      "answer_type":h.get("answer_type",""),"sources":src,"source_grounded":source_valid,
      "terminal_supported":terminal_supported,"strict_evidence_valid":strict,
      "rank_score":round((2 if strict else 0)+confidence+float(anchor.get("score",0))+.05*len(src),6)}
