"""Extract a query requirement graph from question text only."""
from __future__ import annotations
import re
from experiments.multihop_evidence_dependency_v2.relation_grounding import LEXICON, relation_cues

EXTRA = [
    ("flows into", (r"\bflow(?:s|ed)? into\b", r"\binto what does .* river .* flow\b")),
    ("winner", (r"\bwho won\b", r"\bwinner\b")),
    ("education", (r"\bcollege\b", r"\buniversity\b", r"\bgo to school\b")),
    ("largest city", (r"\blargest populated city\b", r"\blargest city\b")),
    ("relationship", (r"\brelationship\b",)),
    ("performer", (r"\bcovered by\b", r"\bcover(?:s|ed)? by\b")),
    ("location", (r"\b(?:which|what) (?:[a-z]+ ){0,2}(?:city|state|country|location)\b",)),
]

def answer_contract(question: str) -> dict:
    q=question.casefold()
    if re.search(r"\binto what\b.*\briver\b|\bwhat (?:body of )?water\b",q): return {"type":"WATER_BODY","granularity":"NAMED_ENTITY"}
    if re.search(r"\bwhen\b.*\bborn\b|\bdate of birth\b",q): return {"type":"DATE","granularity":"FULL_DATE"}
    if re.search(r"\bwhat year\b|\bwhich year\b",q): return {"type":"DATE","granularity":"YEAR"}
    if re.search(r"\bwhat month\b|\bwhich month\b",q): return {"type":"DATE","granularity":"MONTH"}
    if re.search(r"\bhow many\b",q): return {"type":"NUMBER","granularity":"COUNT"}
    if re.search(r"\bwhere\b|\b(?:which|what) (?:[a-z]+ ){0,2}(?:city|state|country|location)\b|\bbased\b",q): return {"type":"LOCATION","granularity":"NAMED_ENTITY"}
    if re.search(r"\bwho\b|\b(?:which|what) (?:[a-z]+ ){0,3}(?:person|band|team|organization)\b",q): return {"type":"ENTITY","granularity":"NAMED_ENTITY"}
    return {"type":"ENTITY_OR_LITERAL","granularity":"UNSPECIFIED"}

def _ordered_predicates(question: str) -> list[tuple[int,str,str]]:
    q=question.casefold(); found=[]
    for predicate in relation_cues(question):
        positions=[]
        for variant in LEXICON.get(predicate,()):
            pattern=r"(?<!\w)"+re.escape(variant).replace(r"\ ",r"\s+")+r"(?!\w)"
            positions.extend(m.start() for m in re.finditer(pattern,q))
        found.append((min(positions,default=len(q)),predicate,"V22_LEXICON"))
    for predicate,patterns in EXTRA:
        positions=[m.start() for p in patterns for m in re.finditer(p,q)]
        if positions: found.append((min(positions),predicate,"V23_COMPOSITIONAL_CUE"))
    unique={}
    for item in sorted(found): unique.setdefault(item[1],item)
    return list(unique.values())

def _dependency_depth(question: str, explicit: int) -> int:
    q=question.casefold()
    nesting=len(re.findall(r"\b(?:who|which|that|where|whose)\b",q[1:]))+len(re.findall(r"\bof the\b",q))
    # Two or more explicit relations define the dependency count directly;
    # nesting is only used to expose omitted relations when lexical recovery
    # found zero or one relation.
    return min(4,max(1,explicit if explicit>=2 else 1+min(3,nesting)))

def extract(question: str) -> dict:
    predicates=_ordered_predicates(question); contract=answer_contract(question)
    # Wh-phrases often state the terminal answer relation before the bridge
    # relation in surface order ("Where is the team X played for based?").
    # Requirement order follows dependency execution rather than token order.
    terminal_by_contract={
        "LOCATION":{"location","country","largest city"},
        "DATE":{"date of birth","date of death","release date"},
        "WATER_BODY":{"flows into"},
    }
    terminal=terminal_by_contract.get(contract["type"],set())
    predicates=[x for x in predicates if x[1] not in terminal]+[x for x in predicates if x[1] in terminal]
    depth=_dependency_depth(question,len(predicates))
    requirements=[]
    for index in range(depth):
        if index < len(predicates): _,predicate,provenance=predicates[index]; ambiguity="CLEAR"
        else: predicate=f"unresolved_relation_{index+1}"; provenance="CLAUSE_DEPENDENCY_ONLY"; ambiguity="PREDICATE_UNRESOLVED"
        requirements.append({
            "requirement_id":f"req{index+1}","operator":"REQUIRED_RELATION",
            "subject_role":"QUESTION_ANCHOR" if index==0 else f"INTERMEDIATE_{index}",
            "predicate":predicate,"object_role":"ANSWER" if index==depth-1 else f"INTERMEDIATE_{index+1}",
            "relation_direction":"FORWARD","required_answer_type":contract["type"] if index==depth-1 else "ENTITY",
            "required_answer_granularity":contract["granularity"] if index==depth-1 else "NAMED_ENTITY",
            "dependency_variables":[] if index==0 else [f"?intermediate{index}"],
            "constraint_scope":"ANSWER" if index==depth-1 else "EDGE","confidence":"HIGH" if ambiguity=="CLEAR" else "LOW",
            "ambiguity_status":ambiguity,"provenance":provenance})
    return {"schema_version":"query-requirement-graph-v2.3","question":question,
            "start_role":"QUESTION_ANCHOR","answer_variable":"?answer","answer_contract":contract,
            "estimated_dependency_depth":depth,"requirements":requirements,
            "constraints":[],"gold_used":False}
