"""Typed, provenance-carrying dependency graph for contract validation.

The graph is intentionally a validator representation.  It never merges
entities solely because their surface strings are similar.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class TypedNode:
    node_id: str
    surface: str
    value_type: str
    role: str
    provenance: str


@dataclass(frozen=True)
class TypedRelation:
    relation_id: str
    subject_id: str
    predicate: str
    object_id: str
    subject_type: str
    object_type: str
    direction: str
    provenance: str


@dataclass
class TypedDependencyGraph:
    question: str
    operation: str
    nodes: dict[str, TypedNode]
    relations: list[TypedRelation]
    projection_variable: str
    comparison: dict[str, Any] | None

    def to_dict(self) -> dict[str, Any]:
        return {"question": self.question, "operation": self.operation,
                "nodes": {k: asdict(v) for k,v in self.nodes.items()},
                "relations": [asdict(x) for x in self.relations],
                "projection_variable": self.projection_variable,
                "comparison": self.comparison}


def build_typed_graph(ir: dict[str, Any], plan: dict[str, Any]) -> TypedDependencyGraph:
    bindings={str(k):str(v) for k,v in (plan.get("bindings") or {}).items()}
    nodes: dict[str,TypedNode]={}
    for a in ir.get("anchors") or []:
        i=str(a.get("id")); nodes[i]=TypedNode(i,bindings.get(i,str(a.get("surface") or "")),str(a.get("entity_type") or "ENTITY"),"ANCHOR",str(a.get("source") or "IR"))
    for v in ir.get("variables") or []:
        i=str(v.get("id")); nodes[i]=TypedNode(i,bindings.get(i,""),str(v.get("value_type") or "ENTITY"),str(v.get("role") or "VARIABLE"),"PLAN_BINDING" if i in bindings else "UNBOUND")
    relations=[]
    for r in ir.get("relation_atoms") or []:
        sid,oid=str(r.get("subject")),str(r.get("object"))
        relations.append(TypedRelation(str(r.get("id")),sid,str(r.get("predicate") or ""),oid,
            nodes.get(sid,TypedNode(sid,"","UNKNOWN","UNKNOWN","MISSING")).value_type,
            nodes.get(oid,TypedNode(oid,"","UNKNOWN","UNKNOWN","MISSING")).value_type,
            str(r.get("direction") or "UNRESOLVED"),str(r.get("source") or "IR")))
    comps=ir.get("comparisons") or []
    return TypedDependencyGraph(str(ir.get("question") or ""),str(ir.get("operation") or "UNSUPPORTED"),nodes,relations,
        str((ir.get("projection") or {}).get("variable") or (comps[0].get("output") if comps else "")),dict(comps[0]) if comps else None)


def graph_integrity(graph: TypedDependencyGraph) -> dict[str, Any]:
    issues=[]
    ids=set(graph.nodes)
    for r in graph.relations:
        if r.subject_id not in ids: issues.append(f"MISSING_SUBJECT_NODE:{r.relation_id}:{r.subject_id}")
        if r.object_id not in ids: issues.append(f"MISSING_OBJECT_NODE:{r.relation_id}:{r.object_id}")
        if r.direction not in {"FORWARD","INVERSE"}: issues.append(f"UNRESOLVED_DIRECTION:{r.relation_id}")
        if not r.predicate: issues.append(f"EMPTY_PREDICATE:{r.relation_id}")
    for left,right in zip(graph.relations,graph.relations[1:]):
        if graph.operation=="RELATION_COMPOSITION" and left.object_id!=right.subject_id:
            issues.append(f"BROKEN_JOIN:{left.relation_id}->{right.relation_id}")
    if graph.projection_variable and graph.projection_variable not in ids and graph.operation=="RELATION_COMPOSITION":
        issues.append("PROJECTION_VARIABLE_MISSING")
    return {"IR_VALID":not issues,"issues":issues,"graph":graph.to_dict()}

