"""Retrieval-observable source-first generation with truthful provenance."""
from __future__ import annotations

from dataclasses import replace
import re
from typing import Iterable, Mapping

from .target_generation import TargetPackage, generate_pure_synthetic
from .unified_query_ir import UnifiedQueryIR


def _norm(value: str) -> str:
    return re.sub(r"\W+", " ", value.casefold()).strip()


def _usable_fact(fact: Mapping[str, object], atom_predicate: str) -> bool:
    """Only exact structured observable facts count as relation support."""
    return bool(fact.get("subject") and fact.get("object") and
                _norm(str(fact.get("predicate", ""))) == _norm(atom_predicate) and
                fact.get("source_doc_id"))


def generate_source_first(
    ir: UnifiedQueryIR,
    observable_documents: Iterable[Mapping[str, object]] = (),
    observable_facts: Iterable[Mapping[str, object]] = (),
) -> TargetPackage:
    """Reuse exact observed relation bindings, then synthesize missing edges.

    Raw document title/entity mentions are *not* promoted to exact facts.  This
    prevents the old source-first implementation from confusing a co-occurring
    entity with a verified bridge.  `observable_facts` must carry a document id
    and exact predicate; otherwise the method transparently falls back.
    """
    base = generate_pure_synthetic(ir)
    if base.status != "MATERIAL_READY":
        return replace(base, material_mode="SOURCE_FIRST_HYBRID")
    facts = list(observable_facts)
    reused = []
    for atom in ir.relation_atoms:
        match = next((fact for fact in facts if _usable_fact(fact, atom.predicate)), None)
        if match is not None:
            reused.append(match)
    if not reused:
        return replace(base, material_mode="SOURCE_FIRST_HYBRID", target_origin="SYNTHETIC_FALLBACK",
                       source_reused=False, source_fact_count=0)
    prefix = " ".join(
        f"Observed source {fact['source_doc_id']} states that {fact['subject']} has {fact['predicate']} {fact['object']}."
        for fact in reused
    )
    material = prefix + " " + base.material_text
    tokens = max(1, (len(material.encode("utf-8")) + 3) // 4)
    budget = tokens <= 512
    reasons = base.reasons + (() if budget else ("DOCUMENT_BUDGET_EXCEEDED",))
    return replace(base, status="MATERIAL_READY" if budget else "ABSTAIN",
                   material_text=material if budget else "", material_mode="SOURCE_FIRST_HYBRID",
                   target_origin="OBSERVABLE_SOURCE_PLUS_SYNTHETIC", source_reused=True,
                   source_fact_count=len(reused), synthetic_fact_count=max(0, len(ir.relation_atoms) - len(reused)),
                   single_document_budget=budget, token_estimate=tokens, reasons=reasons)

