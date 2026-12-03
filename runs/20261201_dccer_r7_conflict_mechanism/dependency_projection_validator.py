"""Deterministic execution/projection contracts for DCCER operations."""
from __future__ import annotations
import datetime,re
from typing import Any
from .typed_dependency_graph import TypedDependencyGraph
from .relation_binding_validator import norm

def _date(v: object):
    s=str(v or "").strip().replace(",","")
    for fmt in ("%d %B %Y","%B %d %Y","%Y-%m-%d"):
        try:return datetime.datetime.strptime(s,fmt).date()
        except ValueError:pass
    m=re.search(r"\b(\d{4})\b",s); return datetime.date(int(m.group(1)),1,1) if m else None

def _number(v: object):
    try:return float(re.sub(r"[^0-9.+-]","",str(v)))
    except ValueError:return None

def validate_projection(graph: TypedDependencyGraph, plan: dict[str,Any]) -> dict[str,Any]:
    facts=plan.get("facts") or []; target=str(plan.get("target") or ""); issues=[]; derived=""; trace=[]
    op=graph.operation
    if op=="RELATION_COMPOSITION":
        if not facts: issues.append("NO_FACTS")
        else:
            derived=str(facts[-1].get("object") or ""); trace=[f"terminal={derived}"]
            if graph.projection_variable and str(facts[-1].get("object_id"))!=graph.projection_variable: issues.append("TERMINAL_NOT_PROJECTED_VARIABLE")
    elif op in {"BOOLEAN_EQUALITY","TEMPORAL_COMPARISON","NUMERIC_COMPARISON"}:
        comp=graph.comparison or {}; inputs=list(comp.get("inputs") or []); by_oid={str(f.get("object_id")):f for f in facts}
        if len(inputs)!=2 or any(i not in by_oid for i in inputs): issues.append("COMPARISON_INPUTS_NOT_BOUND")
        else:
            left,right=by_oid[inputs[0]],by_oid[inputs[1]]; lt,rt=str(left.get("object_type")),str(right.get("object_type"))
            if lt!=rt: issues.append(f"COMPARISON_TYPE_MISMATCH:{lt}!={rt}")
            operator=str(comp.get("operator")); lv,rv=left.get("object"),right.get("object")
            if op=="BOOLEAN_EQUALITY": derived="yes" if norm(lv)==norm(rv) else "no"
            elif op=="TEMPORAL_COMPARISON":
                a,b=_date(lv),_date(rv)
                if not a or not b: issues.append("DATE_OPERAND_UNPARSEABLE")
                else:
                    selected=left if (a<=b if operator=="ARGMIN" else a>=b) else right
                    current=str(selected.get("subject_id") or ""); by_object={str(f.get("object_id")):f for f in facts}
                    while current in by_object: current=str(by_object[current].get("subject_id") or "")
                    derived=str((plan.get("bindings") or {}).get(current) or selected.get("subject") or "")
            else:
                a,b=_number(lv),_number(rv)
                if a is None or b is None: issues.append("NUMERIC_OPERAND_UNPARSEABLE")
                else:
                    selected=left if (a<=b if operator=="ARGMIN" else a>=b) else right
                    current=str(selected.get("subject_id") or ""); by_object={str(f.get("object_id")):f for f in facts}
                    while current in by_object: current=str(by_object[current].get("subject_id") or "")
                    derived=str((plan.get("bindings") or {}).get(current) or selected.get("subject") or "")
            trace=[f"operator={operator}",f"left={lv}",f"right={rv}",f"derived={derived}"]
    else: issues.append(f"UNSUPPORTED_OPERATION:{op}")
    if derived and norm(derived)!=norm(target): issues.append(f"TARGET_NOT_DERIVED:{derived}!={target}")
    return {"PROJECTION_VALID":not issues,"derived_answer":derived,"target":target,"issues":issues,"execution_trace":trace}

