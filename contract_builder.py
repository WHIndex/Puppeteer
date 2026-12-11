"""Construction of typed dependency contracts from structured question plans."""
from __future__ import annotations
from typing import Any
from .contracts import Anchor, DependencyContract, RelationRequirement, Variable, validate_contract


class ContractBuilder:
    """Build a contract from explicit anchors, variables, relations, and dependencies."""

    def build(self, payload: dict[str, Any]) -> DependencyContract | None:
        try:
            anchors = tuple(Anchor(**item) for item in payload.get("anchors", []))
            variables = tuple(Variable(**item) for item in payload.get("variables", []))
            relations = tuple(RelationRequirement(**item) for item in payload.get("relations", []))
            dependencies = tuple((str(a), str(b)) for a, b in payload.get("dependencies", []))
            contract = DependencyContract(
                question=str(payload.get("question") or ""),
                anchors=anchors,
                variables=variables,
                relations=relations,
                dependencies=dependencies,
                final_operation=str(payload.get("final_operation") or "UNSUPPORTED"),
                projection_variable=str(payload.get("projection_variable") or ""),
                answer_type=str(payload.get("answer_type") or "ENTITY"),
                comparison_operator=str(payload.get("comparison_operator") or ""),
                ambiguities=tuple(str(item) for item in payload.get("ambiguities", [])),
            )
        except TypeError:
            return None
        return contract if not validate_contract(contract) else None

    def from_ir(self, ir: dict[str, Any], plan: dict[str, Any]) -> DependencyContract | None:
        bindings = {str(key): str(value) for key, value in (plan.get("bindings") or {}).items()}
        anchors = []
        for item in ir.get("anchors") or []:
            node_id = str(item.get("id"))
            anchors.append(Anchor(node_id, bindings.get(node_id, str(item.get("surface") or "")), str(item.get("entity_type") or "ENTITY"), str(item.get("source") or "IR")))
        variables = []
        for item in ir.get("variables") or []:
            node_id = str(item.get("id"))
            variables.append(Variable(node_id, str(item.get("value_type") or "ENTITY"), str(item.get("role") or "VARIABLE")))
        relations = []
        for item in ir.get("relation_atoms") or []:
            relations.append(RelationRequirement(
                str(item.get("id")), str(item.get("subject")), str(item.get("predicate") or ""), str(item.get("object")),
                str(item.get("direction") or "UNRESOLVED"), str(item.get("source") or "IR"),
            ))
        comparisons = ir.get("comparisons") or []
        operation = str(ir.get("operation") or "UNSUPPORTED")
        projection = str((ir.get("projection") or {}).get("variable") or (comparisons[0].get("output") if comparisons else ""))
        dependencies = tuple((str(item.get("source")), str(item.get("target"))) for item in ir.get("dependencies") or [] if item.get("source") and item.get("target"))
        comparisons = ir.get("comparisons") or []
        operator = str(comparisons[0].get("operator") or "") if comparisons else ""
        contract = DependencyContract(str(ir.get("question") or ""), tuple(anchors), tuple(variables), tuple(relations), dependencies, operation, projection, "ENTITY", operator)
        return contract if not validate_contract(contract) else None