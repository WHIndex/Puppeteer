"""Validate evidence support, query coverage, binding, and answer contract."""
from __future__ import annotations
import re

def value_contract(value: str) -> dict:
    v=value.strip()
    if re.fullmatch(r"(?:January|February|March|April|May|June|July|August|September|October|November|December)",v,re.I): return {"type":"DATE","granularity":"MONTH"}
    if re.search(r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b",v,re.I): return {"type":"DATE","granularity":"FULL_DATE"}
    if re.fullmatch(r"\d{4}",v): return {"type":"DATE","granularity":"YEAR"}
    if re.fullmatch(r"[\d,.]+",v): return {"type":"NUMBER","granularity":"SCALAR"}
    return {"type":"NAMED_ENTITY","granularity":"NAMED_ENTITY"}

def contract_match(required: dict, value: str, final_predicate: str) -> dict:
    observed=value_contract(value); rt=required["type"]; rg=required["granularity"]
    if rt=="DATE": ok=observed["type"]=="DATE" and (rg==observed["granularity"] or rg=="UNSPECIFIED")
    elif rt=="NUMBER": ok=observed["type"]=="NUMBER"
    elif rt=="WATER_BODY": ok=final_predicate=="flows into" and observed["type"]=="NAMED_ENTITY"
    elif rt in {"LOCATION","ENTITY","ENTITY_OR_LITERAL"}: ok=observed["type"]=="NAMED_ENTITY"
    else: ok=True
    return {"required":required,"observed":observed,"status":"CONSISTENT" if ok else "ANSWER_TYPE_OR_GRANULARITY_MISMATCH"}

def validate(path: list[dict], requirements: dict, alignment: dict, binding: dict, source_complete: bool) -> dict:
    final=path[-1]["object"] if path else ""; final_pred=path[-1]["predicate"] if path else ""
    contract=contract_match(requirements["answer_contract"],final,final_pred)
    unrelated=alignment["redundant_edge_indices"]
    reasons=[]
    if not alignment["complete"]: reasons.append("INCOMPLETE_REQUIREMENT_COVERAGE")
    if not source_complete: reasons.append("SOURCE_INCOMPLETE")
    if not binding["semantic_supported"]: reasons.append("SEMANTIC_BIND_UNVERIFIED")
    if contract["status"]!="CONSISTENT": reasons.append(contract["status"])
    if unrelated and not alignment["complete"]: reasons.append("TRUE_BUT_QUERY_IRRELEVANT_RELATION")
    return {"complete_requirement_coverage":alignment["complete"],"unrelated_edges":unrelated,
            "answer_contract":contract,"source_complete":source_complete,"semantic_binding":binding["semantic_supported"],
            "status":"QUERY_EVIDENCE_CONSISTENT" if not reasons else "ABSTAINED","reasons":reasons}
