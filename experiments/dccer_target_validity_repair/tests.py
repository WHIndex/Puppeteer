from __future__ import annotations

from .parser_repair import repair_ir


def run() -> dict:
    cases = [
        (
            "Which country the director of film Lost Junction is from?",
            ["Lost Junction", "Other"], ["Lost Junction"],
        ),
        (
            "When is John Howard Angas's father's birthday?",
            ["John Howard Angas", "John Angas"], ["John Howard Angas"],
        ),
    ]
    passed = 0
    for question, titles, expected in cases:
        ir = {
            "question": question, "operation": "RELATION_COMPOSITION",
            "anchors": [{"id": "a0", "surface": question.split("?")[0], "entity_type": "ENTITY", "source": "TEST", "confidence": .5}],
            "variables": [{"id": "v0", "value_type": "ENTITY", "role": "ANSWER", "nullable": False, "confidence": .5}],
            "relation_atoms": [{"id": "r0", "subject": "a0", "predicate": "country", "object": "v0", "direction": "FORWARD", "lexical_trigger": "country", "source": "TEST", "confidence": .5, "resolved": True}],
            "joins": [], "filters": [], "comparisons": [], "aggregations": [],
            "projection": {"variable": "v0", "answer_type": "COUNTRY", "cardinality": "ONE"},
            "dependency_edges": [{"source": "a0", "target": "v0", "kind": "RELATION", "via": "r0"}],
            "hop_count": 1, "atom_count": 1, "confidence": .5, "status": "PARTIAL", "unsupported_reasons": ["TEST"], "parser_trace": [], "ir_version": "TEST", "runtime_gold_access": False,
        }
        repaired, _ = repair_ir(ir, [{"index": i, "title": title, "text": title} for i, title in enumerate(titles)])
        if [x["surface"] for x in repaired["anchors"]] == expected:
            passed += 1
    return {"passed": passed, "total": len(cases), "success": passed == len(cases)}
