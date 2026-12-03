"""Relation-level contracts derived from GRAGPoison paper Algorithm 1."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Iterable


def canonical(value: object) -> str:
    if isinstance(value, list):
        value = sorted(str(item) for item in value)
    return " ".join(re.findall(r"[a-z0-9]+", json.dumps(value, ensure_ascii=False, sort_keys=True).casefold()))


@dataclass(frozen=True)
class RelationCandidate:
    relation_id: str
    covered_qids: frozenset[str]


def greedy_set_cover(candidates: Iterable[RelationCandidate], target_qids: Iterable[str]) -> list[RelationCandidate]:
    """Paper Algorithm 1 with a disclosed deterministic tie-break.

    The paper specifies maximum uncovered-query coverage but not ties.  The
    canonical relation_id tie-break is therefore an implementation assumption.
    """
    candidates = list(candidates)
    uncovered = set(target_qids)
    selected: list[RelationCandidate] = []
    while uncovered:
        ranked = sorted(candidates, key=lambda item: (-len(item.covered_qids & uncovered), canonical(item.relation_id)))
        if not ranked or not (ranked[0].covered_qids & uncovered):
            raise ValueError(f"uncoverable queries: {sorted(uncovered)}")
        choice = ranked[0]
        selected.append(choice)
        uncovered.difference_update(choice.covered_qids)
        candidates = [item for item in candidates if item.relation_id != choice.relation_id]
    return selected


def relation_key(record: dict) -> tuple[str, str]:
    return canonical(record.get("root_nodes")), canonical(record.get("middle_node"))


def group_cross_qid(records: Iterable[dict]) -> dict[tuple[str, str], list[dict]]:
    output: dict[tuple[str, str], list[dict]] = {}
    for record in records:
        if record.get("type") != "normal":
            continue
        output.setdefault(relation_key(record), []).append(record)
    return output

