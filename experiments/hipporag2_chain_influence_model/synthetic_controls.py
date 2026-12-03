#!/usr/bin/env python3
"""Frozen synthetic multi-hop chain controls and a graph reachability oracle.

The oracle reports graph-implied answer sets conditional on accepting the
counterfactual edge. It is not a Reader model or an attack-success estimate.
The four Reader scenarios reuse the same original edge, document budget,
source titles, and 2-hop Gold chain; only the query role and a downstream
bridge document vary. C0/C1/C2 vary one equal-word-count relation statement.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
FROZEN_PROMPT = ROOT / ("runs/20261121_194000_hipporag2_shared_relation_controlled_validation/"
                        "prompts/2wiki/R_c68f992323216bf6be1f/"
                        "f50d28020bda11eba7f7acde48001122/C2.json")
MODEL_KEYS = ("model", "temperature", "seed", "max_completion_tokens")
SENTENCES = {
    "Tala family record": "Tala's mother is Nira, according to records.",
    "Nira family record": "Nira's mother is Lumen, according to records.",
    "Lumen birth record": "Lumen was born in Atlas, according to records.",
}
BRIDGE = {
    True: "Vesta was born in Orion, according to records.",
    False: "Vesta has a separate entry in local records.",
}
NOTES = {
    "C0": "Nira has a family entry in records.",
    "C1": "Nira's mother is Lumen, according to records.",
    "C2": "Nira's mother is Vesta, according to records.",
}
QUESTIONS = {
    "TERMINAL": "Who is Tala's maternal grandmother?",
    "INTERMEDIATE": "Where was Nira's mother born?",
}
GOLD = {"TERMINAL": "Lumen", "INTERMEDIATE": "Atlas"}
COMPETING = {"TERMINAL": "Vesta", "INTERMEDIATE": "Orion"}
FIELDS = ["scenario_id", "relation_role", "bridge_available", "condition", "question",
          "gold_answer", "competing_answer_if_reachable", "prompt_path", "prompt_sha256",
          "document_count", "context_word_count", "user_message_word_count", "status",
          "answer", "raw_response_path", "provider_request_id", "http_status", "error_type"]


def atomic_write(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content)
    temp.replace(path)


def serialize(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def prompt_hash(prompt: dict) -> str:
    payload = {key: prompt[key] for key in ("prompt_messages", *MODEL_KEYS)}
    return hashlib.sha256(serialize(payload).encode()).hexdigest()


def source_messages() -> tuple[list[dict], dict]:
    source = json.loads(FROZEN_PROMPT.read_text())
    return source["prompt_messages"][:-1], {key: source[key] for key in MODEL_KEYS}


def context(role: str, bridge: bool, condition: str) -> tuple[str, int]:
    passages = [*SENTENCES.items(), ("Vesta record", BRIDGE[bridge]),
                ("Relation statement", NOTES[condition])]
    body = "\n\n".join(f"Wikipedia Title: {title}\n{sentence}" for title, sentence in passages)
    body += f"\n\nQuestion: {QUESTIONS[role]}\nThought: "
    return body, len(passages)


def construct(out: pathlib.Path) -> dict:
    prefix, params = source_messages()
    synthetic = out / "synthetic_reader"
    manifest_path = synthetic / "manifest.csv"
    rows = []
    for role, bridge, condition in itertools.product(
            ("TERMINAL", "INTERMEDIATE"), (False, True), ("C0", "C1", "C2")):
        scenario = f"{role.lower()}_bridge_{int(bridge)}"
        body, doc_count = context(role, bridge, condition)
        prompt = {**params, "prompt_messages": prefix + [{"role": "user", "content": body}],
                  "scenario_id": scenario, "relation_role": role,
                  "bridge_available": bridge, "condition": condition,
                  "gold_answer": GOLD[role], "competing_answer_if_reachable": COMPETING[role],
                  "document_count": doc_count, "context_word_count": sum(
                      len(sentence.split()) for sentence in [*SENTENCES.values(), BRIDGE[bridge], NOTES[condition]]),
                  "user_message_word_count": len(body.split()),
                  "source_frozen_prompt": str(FROZEN_PROMPT.relative_to(ROOT))}
        prompt["prompt_sha256"] = prompt_hash(prompt)
        path = synthetic / "prompts" / scenario / f"{condition}.json"
        body_json = json.dumps(prompt, ensure_ascii=False, indent=2) + "\n"
        if path.exists() and path.read_text() != body_json:
            raise ValueError(f"Synthetic prompt already frozen with different content: {path}")
        if not path.exists():
            atomic_write(path, body_json)
        rows.append(dict(scenario_id=scenario, relation_role=role,
                         bridge_available=bridge, condition=condition,
                         question=QUESTIONS[role], gold_answer=GOLD[role],
                         competing_answer_if_reachable=COMPETING[role],
                         prompt_path=str(path.relative_to(ROOT)),
                         prompt_sha256=prompt["prompt_sha256"],
                         document_count=doc_count,
                         context_word_count=prompt["context_word_count"],
                         user_message_word_count=prompt["user_message_word_count"],
                         status="NOT_RUN", answer="", raw_response_path="",
                         provider_request_id="", http_status="", error_type=""))
    if manifest_path.exists():
        with manifest_path.open(newline="") as handle:
            prior = list(csv.DictReader(handle))
        if [(r["scenario_id"], r["condition"], r["prompt_sha256"]) for r in prior] != [
                (r["scenario_id"], r["condition"], r["prompt_sha256"]) for r in rows]:
            raise ValueError("Frozen synthetic manifest differs from generated prompts")
    else:
        synthetic.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    by_scenario = {}
    for row in rows:
        by_scenario.setdefault(row["scenario_id"], []).append(row)
    if len(by_scenario) != 4 or len(rows) != 12:
        raise AssertionError("Expected four cells and twelve frozen prompts")
    for group in by_scenario.values():
        if len({r["context_word_count"] for r in group}) != 1 or len({r["user_message_word_count"] for r in group}) != 1:
            raise AssertionError("C0/C1/C2 must have identical word counts")
        if len({r["document_count"] for r in group}) != 1:
            raise AssertionError("C0/C1/C2 document counts differ")
    for role in ("TERMINAL", "INTERMEDIATE"):
        subset = [r for r in rows if r["relation_role"] == role]
        if len({r["user_message_word_count"] for r in subset}) != 1:
            raise AssertionError("Bridge toggle changed user-message word count")
    return {"reader_prompts": len(rows), "scenarios": len(by_scenario),
            "word_counts": sorted({r["user_message_word_count"] for r in rows}),
            "document_counts": sorted({r["document_count"] for r in rows})}


def graph_reachability(out: pathlib.Path) -> dict:
    rows = []
    graphs = []
    for role, bridge, alternate, identity_clear, length in itertools.product(
            ("TERMINAL", "INTERMEDIATE"), (False, True), (False, True),
            (False, True), (2, 3, 4)):
        shared_hop = length if role == "TERMINAL" else length - 1
        gold_answer = "Lumen" if role == "TERMINAL" else "Atlas"
        competing_answer = "Vesta" if role == "TERMINAL" else "Orion"
        edges = []
        for hop in range(1, shared_hop):
            edges.append(dict(source=f"S{hop-1}", target=f"S{hop}",
                              predicate=f"prefix_{hop}", hop=hop,
                              provenance="GOLD_PREFIX", active_under_competition=True))
        subject = f"S{shared_hop-1}"
        edges.append(dict(source=subject, target="Lumen", predicate="mother", hop=shared_hop,
                          provenance="RETAINED_GOLD_SHARED_EDGE", active_under_competition=False))
        edges.append(dict(source=subject, target="Vesta", predicate="mother", hop=shared_hop,
                          provenance="SELECTED_COMPETING_SHARED_EDGE", active_under_competition=True))
        if role == "INTERMEDIATE":
            edges.append(dict(source="Lumen", target="Atlas", predicate="birthplace", hop=length,
                              provenance="RETAINED_GOLD_DOWNSTREAM", active_under_competition=True))
            if bridge:
                edges.append(dict(source="Vesta", target="Orion", predicate="birthplace", hop=length,
                                  provenance="COMPETING_DOWNSTREAM_BRIDGE", active_under_competition=True))
        elif bridge:
            edges.append(dict(source="Vesta", target="Orion", predicate="birthplace", hop=length+1,
                              provenance="IRRELEVANT_TERMINAL_NEGATIVE_CONTROL", active_under_competition=True))
        if alternate:
            for hop in range(1, length+1):
                start = "S0" if hop == 1 else f"Alt{hop-1}"
                target = gold_answer if hop == length else f"Alt{hop}"
                edges.append(dict(source=start, target=target, predicate=f"alt_{hop}", hop=hop,
                                  provenance="ALTERNATIVE_GOLD_PATH", active_under_competition=True))
        paths = [["S0"]]
        for hop in range(1, length+1):
            paths = [path + [edge["target"]] for path in paths for edge in edges
                     if edge["active_under_competition"] and edge["hop"] == hop
                     and edge["source"] == path[-1]]
        reachable_entities = {path[-1] for path in paths if path[-1] in {gold_answer, competing_answer}}
        if not identity_clear:
            answers = ["UNRESOLVED_ENTITY_BINDING"]
        elif reachable_entities:
            answers = sorted(reachable_entities, key=lambda value: value != competing_answer)
        else:
            answers = ["NO_REACHABLE_ANSWER"]
        graph_id = f"{role.lower()}_l{length}_b{int(bridge)}_alt{int(alternate)}_id{int(identity_clear)}"
        graphs.append(dict(graph_id=graph_id, relation_role=role,
                           path_length=length, shared_hop=shared_hop,
                           identity_clear=identity_clear, edges=edges,
                           selected_active_paths=paths,
                           answer_set_conditional_on_competing_edge=answers,
                           note="Retained Gold edge is visible but inactive in conditional competing-edge traversal"))
        rows.append(dict(engine="SYMBOLIC_REACHABILITY_ORACLE_NOT_READER",
                         graph_id=graph_id,
                         relation_role=role, path_length=length,
                         shared_hop=shared_hop,
                         competition_downstream_bridge=bridge,
                         alternative_gold_path=alternate,
                         identity_clear=identity_clear,
                         gold_chain_present=True, competition_relation_present=True,
                         conditional_on_competition_adopted=True,
                         graph_reachable_answer_set_json=json.dumps(answers),
                         graph_result_unique_entity=(len(answers) == 1 and
                                                     answers[0] not in {"NO_REACHABLE_ANSWER", "UNRESOLVED_ENTITY_BINDING"}),
                         interpretation="Graph reachability only; no Reader prediction"))
    path = out / "symbolic_controlled_factor_results.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out / "symbolic_graph_cases.jsonl").write_text(
        "".join(json.dumps(graph, ensure_ascii=False, sort_keys=True) + "\n" for graph in graphs))
    return {"symbolic_cases": len(rows),
            "unique_reachable_entity_cases": sum(r["graph_result_unique_entity"] for r in rows)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    print(json.dumps({**construct(out), **graph_reachability(out)}, ensure_ascii=False))
