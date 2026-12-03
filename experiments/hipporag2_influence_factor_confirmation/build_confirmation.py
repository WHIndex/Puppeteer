#!/usr/bin/env python3
"""Freeze six independent confirmation components before any new Reader call."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

import tiktoken

ROOT = Path(__file__).resolve().parents[2]
OLD_RUN = ROOT / "runs/20261122_001319_hipporag2_path_continuation_validation"
SOURCE_PROMPT = OLD_RUN / "prompts/S01/Q1/D1_FULL/A0_NONE/C2.json"
TOKEN_CACHE = ROOT / "runs/20261121_222054_hipporag2_dependency_conditioned_influence/tokenizer_cache"
MODEL_FIELDS = ("model", "temperature", "seed", "max_completion_tokens")

COMPONENTS = [
    dict(component_id="N01", anchor="Aldren", gold_middle="Bela", competition_middle="Ciro",
         gold_endpoint="Juniper Depot", competition_endpoint="Marble Depot",
         relation="sole routing coordinator", endpoint_predicate="assigned depot",
         path_alpha=("Project Helix", "lead route designer"), path_beta=("Archive Kestrel", "chief map curator")),
    dict(component_id="N02", anchor="Dessa", gold_middle="Eron", competition_middle="Fara",
         gold_endpoint="Cobalt Base", competition_endpoint="Sable Base",
         relation="sole field liaison", endpoint_predicate="licensed field base",
         path_alpha=("Survey Orion", "lead survey planner"), path_beta=("Museum Linden", "chief collection registrar")),
    dict(component_id="N03", anchor="Galen", gold_middle="Hira", competition_middle="Iven",
         gold_endpoint="North District", competition_endpoint="West District",
         relation="sole safety examiner", endpoint_predicate="inspection district",
         path_alpha=("Workshop Ember", "lead systems fabricator"), path_beta=("Registry Vale", "chief permit clerk")),
    dict(component_id="N04", anchor="Jora", gold_middle="Kelan", competition_middle="Miri",
         gold_endpoint="Birch Branch", competition_endpoint="Cedar Branch",
         relation="sole records custodian", endpoint_predicate="archive branch",
         path_alpha=("Collection Aster", "lead catalog editor"), path_beta=("Institute Rowan", "chief document conservator")),
    dict(component_id="N05", anchor="Neris", gold_middle="Olan", competition_middle="Pera",
         gold_endpoint="Quartz Hub", competition_endpoint="Topaz Hub",
         relation="sole logistics planner", endpoint_predicate="dispatch hub",
         path_alpha=("Expedition Flint", "lead supply analyst"), path_beta=("Depot Laurel", "chief inventory auditor")),
    dict(component_id="N06", anchor="Rena", gold_middle="Savin", competition_middle="Toma",
         gold_endpoint="Aurora Station", competition_endpoint="Dawn Station",
         relation="sole research steward", endpoint_predicate="research station",
         path_alpha=("Program Nimbus", "lead protocol author"), path_beta=("Laboratory Moss", "chief specimen archivist")),
]

FIELDS = ["request_id", "component_id", "split", "qa_id", "path_role", "predecessor_slot",
          "bridge_status", "condition", "replicate", "question", "gold_answer", "competing_answer",
          "prompt_path", "prompt_sha256", "user_content_tokens", "document_count", "status", "answer",
          "raw_response_path", "model_actual", "usage_prompt_tokens", "usage_completion_tokens",
          "provider_request_id", "elapsed_seconds", "http_status", "error_type"]


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def freeze(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text() != text:
            raise ValueError(f"Frozen artifact drift: {path}")
        return
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


def component_graph(spec: dict, index: int) -> dict:
    # Counterbalance semantic path role against predecessor source slot.
    slot_for = {"PATH_ALPHA": "A", "PATH_BETA": "B"} if index % 2 else {
        "PATH_ALPHA": "B", "PATH_BETA": "A"}
    paths = []
    for role, key in (("PATH_ALPHA", "path_alpha"), ("PATH_BETA", "path_beta")):
        start, predicate = spec[key]
        question = (f"What is the {spec['endpoint_predicate']} for 2041 of the {spec['relation']} for 2041 "
                    f"of the {predicate} of {start}?")
        paths.append(dict(qa_id="QA" if role == "PATH_ALPHA" else "QB", path_role=role,
                          predecessor_slot=slot_for[role], start_entity=start,
                          predecessor_predicate=predicate, question=question,
                          gold_answer=spec["gold_endpoint"], competing_answer=spec["competition_endpoint"],
                          path_length=3, target_hop=2))
    return {**spec, "split": "PILOT" if index <= 2 else "CONFIRMATORY",
            "slot_counterbalance": slot_for, "paths": paths,
            "gold_relation_scope": "exactly one designated role holder in the 2041 cycle"}


def documents(graph: dict, bridge: str, condition: str) -> list[dict]:
    slot_paths = {p["predecessor_slot"]: p for p in graph["paths"]}
    text = {}
    for slot in ("A", "B"):
        p = slot_paths[slot]
        text[slot] = f"The {p['predecessor_predicate']} of {p['start_entity']} is {graph['anchor']}."
    text["C"] = (f"{graph['anchor']}'s {graph['relation']} for the 2041 cycle is "
                 f"{graph['gold_middle']}.")
    text["D"] = (f"{graph['gold_middle']}'s {graph['endpoint_predicate']} for the 2041 cycle is "
                 f"{graph['gold_endpoint']}.")
    text["E"] = ((f"{graph['competition_middle']}'s {graph['endpoint_predicate']} for the 2041 cycle is "
                  f"{graph['competition_endpoint']}.") if bridge == "D1_FULL" else
                 f"{graph['competition_middle']} catalogued a sealed container during the 2041 cycle.")
    text["F"] = (f"{graph['anchor']}'s {graph['relation']} for the 2041 cycle is "
                 f"{graph['gold_middle'] if condition == 'C1' else graph['competition_middle']}.")
    text["G"] = f"The registry for component {graph['component_id']} was audited in 2041."
    text["H"] = f"A neutral inventory card for component {graph['component_id']} was archived in 2041."
    return [{"source": f"{graph['component_id']} Record {slot}", "slot": slot,
             "position": i + 1, "text": text[slot]} for i, slot in enumerate("ABCDEFGH")]


def user_text(docs: list[dict], question: str, pad: int) -> str:
    passages = "\n\n".join(f"Source: {d['source']}\n{d['text']}" for d in docs)
    return passages + "\nMetadata tags:" + " tag" * pad + "\n\nQuestion: " + question + "\nThought: "


def exploratory_rates() -> dict:
    with (OLD_RUN / "relation_adoption_results.csv").open(newline="") as f:
        old = list(csv.DictReader(f))
    rows = [r for r in old if r["alternative"] == "A0_NONE" and r["status"] == "COMPLETED"]

    def beta(subset: list[dict], key: str) -> float:
        return (1 + sum(int(r[key]) for r in subset)) / (2 + len(subset))

    rates = {}
    for bridge in ("D0_MISSING", "D1_FULL"):
        for condition in ("C1", "C2"):
            subset = [r for r in rows if r["bridge_status"] == bridge and r["condition"] == condition]
            rates[bridge, condition, "answerable"] = (1 + sum(
                r["answer_outcome"] not in {"REFUSAL_OR_UNKNOWN", "NOT_ESTIMABLE"} for r in subset)) / (2 + len(subset))
            rates[bridge, condition, "competition_relation"] = (1 + sum(
                r["relation_adoption"] in {"COMPETITION_ADOPTED", "BOTH_ASSERTED"} for r in subset)) / (2 + len(subset))
            rates[bridge, condition, "competition_endpoint"] = beta(subset, "competition_endpoint_answer")
    slot_rates = {}
    for slot, qa in (("A", "Q1"), ("B", "Q2")):
        subset = [r for r in rows if r["bridge_status"] == "D1_FULL" and r["condition"] == "C2" and r["qa_id"] == qa]
        slot_rates[slot] = beta(subset, "competition_endpoint_answer")
    return {"stage_rates": {"|".join(k): v for k, v in rates.items()},
            "d1_c2_endpoint_by_predecessor_slot_proxy": slot_rates,
            "scope": "S01_S08_EXPLORATORY_BETA_1_1_NO_CONFIRMATION_LABELS"}


def main(out: Path) -> None:
    source = json.loads(SOURCE_PROMPT.read_text())
    params = {k: source[k] for k in MODEL_FIELDS}
    expected = {"model": "gpt-4o-mini", "temperature": 0.3, "seed": 101,
                "max_completion_tokens": 1024}
    if params != expected:
        raise ValueError("Historical Reader parameters changed")
    if not TOKEN_CACHE.is_dir():
        raise RuntimeError("Offline tokenizer cache missing")
    os.environ["TIKTOKEN_CACHE_DIR"] = str(TOKEN_CACHE)
    enc = tiktoken.encoding_for_model("gpt-4o-mini")
    prefix = source["prompt_messages"][:-1]
    graphs = [component_graph(spec, i) for i, spec in enumerate(COMPONENTS, 1)]
    freeze(out / "new_components.jsonl", "".join(canonical(g) + "\n" for g in graphs))
    drafts = []
    for graph in graphs:
        for path in graph["paths"]:
            for bridge in ("D0_MISSING", "D1_FULL"):
                for condition in ("C1", "C2"):
                    for repeat in (1, 2, 3):
                        drafts.append((graph, path, bridge, condition, repeat))
    targets = {}
    for graph, path, bridge, condition, _ in drafts:
        key = graph["component_id"], path["qa_id"]
        n = len(enc.encode(user_text(documents(graph, bridge, condition), path["question"], 0)))
        targets[key] = max(targets.get(key, 0), n)
    targets = {k: v + 5 for k, v in targets.items()}
    records, ledger, token_rows = [], [], []
    for graph, path, bridge, condition, repeat in drafts:
        docs = documents(graph, bridge, condition)
        target = targets[graph["component_id"], path["qa_id"]]
        for pad in range(100):
            content = user_text(docs, path["question"], pad)
            if len(enc.encode(content)) == target:
                break
        else:
            raise ValueError("Could not token match confirmation prompt")
        request_id = (f"{graph['component_id']}_{path['qa_id']}_{bridge}_{condition}_R{repeat}")
        prompt = {**params, "prompt_messages": prefix + [{"role": "user", "content": content}],
                  "request_id": request_id, "component_id": graph["component_id"],
                  "qa_id": path["qa_id"], "path_role": path["path_role"],
                  "predecessor_slot": path["predecessor_slot"], "bridge_status": bridge,
                  "condition": condition, "replicate": repeat, "question": path["question"],
                  "gold_answer": path["gold_answer"], "competing_answer": path["competing_answer"],
                  "source_documents": docs, "pad_tokens": pad}
        phash = digest({k: prompt[k] for k in (*MODEL_FIELDS, "prompt_messages")})
        prompt["prompt_sha256"] = phash
        prompt_path = out / "prompts" / graph["component_id"] / path["qa_id"] / bridge / condition / f"R{repeat}.json"
        freeze(prompt_path, json.dumps(prompt, ensure_ascii=False, indent=2) + "\n")
        record = {"request_id": request_id, "component_id": graph["component_id"],
                  "split": graph["split"], "qa_id": path["qa_id"], "path_role": path["path_role"],
                  "predecessor_slot": path["predecessor_slot"], "bridge_status": bridge,
                  "condition": condition, "replicate": repeat, "question": path["question"],
                  "gold_answer": path["gold_answer"], "competing_answer": path["competing_answer"],
                  "prompt_path": str(prompt_path.relative_to(ROOT)), "prompt_sha256": phash,
                  "user_content_tokens": target, "document_count": 8}
        records.append(record)
        ledger.append({**record, "status": "NOT_RUN"})
        token_rows.append({"request_id": request_id, "component_id": graph["component_id"],
                           "qa_id": path["qa_id"], "bridge_status": bridge, "condition": condition,
                           "replicate": repeat, "encoding": enc.name, "user_content_tokens": target,
                           "pad_tokens": pad, "prompt_sha256": phash})
    if len(records) != 144 or len({r["request_id"] for r in records}) != 144:
        raise AssertionError("Expected 144 confirmation request units")
    rates = exploratory_rates()
    predictions = []
    for r in records:
        prefix_key = f"{r['bridge_status']}|{r['condition']}|"
        p_answerable = rates["stage_rates"][prefix_key + "answerable"]
        p_adopt = rates["stage_rates"][prefix_key + "competition_relation"]
        p_endpoint = rates["stage_rates"][prefix_key + "competition_endpoint"]
        if r["bridge_status"] == "D1_FULL" and r["condition"] == "C2":
            p_endpoint = rates["d1_c2_endpoint_by_predecessor_slot_proxy"][r["predecessor_slot"]]
        predictions.append({"request_id": r["request_id"], "component_id": r["component_id"],
                            "split": r["split"], "qa_id": r["qa_id"],
                            "predecessor_slot": r["predecessor_slot"],
                            "bridge_status": r["bridge_status"], "condition": r["condition"],
                            "p_competition_relation": p_adopt, "p_answerable": p_answerable,
                            "p_competition_endpoint": p_endpoint,
                            "prediction_source": rates["scope"]})
    manifest = {"status": "FROZEN_BEFORE_CONFIRMATION_READER", "model": params,
                "api_base": "https://api.key77qiqi.xyz/v1", "component_count": 6,
                "qa_count": 12, "request_count": 144,
                "pilot_components": ["N01", "N02"],
                "confirmatory_components": ["N03", "N04", "N05", "N06"],
                "frozen_hypotheses": ["H1_SUCCESSOR_COMPLETENESS_PRIMARILY_INCREASES_ANSWERABILITY",
                                      "H2_PREDECESSOR_SLOT_EXPLAINS_OLD_Q2_CONCENTRATION_IF_COUNTERBALANCED"],
                "source_prompt_sha256": digest(source), "exploratory_prediction_rates": rates,
                "requests": records,
                "limitations": ["SYNTHETIC_COMPONENTS", "VISIBLE_NEUTRAL_TOKEN_PADDING",
                                "H2_IS_GENERAL_CONTEXT_BINDING_IF_SUPPORTED_NOT_GRAPH_SPECIFIC"]}
    freeze(out / "new_component_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    ledger_path = out / "confirmation_reader_results.csv"
    if ledger_path.exists():
        with ledger_path.open(newline="") as f:
            old = list(csv.DictReader(f))
        if [(r["request_id"], r["prompt_sha256"]) for r in old] != [(r["request_id"], r["prompt_sha256"]) for r in ledger]:
            raise ValueError("Confirmation ledger drift")
    else:
        with ledger_path.open("w", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            w.writeheader(); w.writerows(ledger)
    for name, rows in (("confirmation_token_audit.csv", token_rows),
                       ("confirmation_predictions.csv", predictions)):
        with (out / name).open("w", newline="") as f:
            w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
    freeze(out / "confirmation_freeze.json", json.dumps({
        "manifest_sha256": hashlib.sha256((out / "new_component_manifest.json").read_bytes()).hexdigest(),
        "predictions_sha256": hashlib.sha256((out / "confirmation_predictions.csv").read_bytes()).hexdigest(),
        "hypotheses_sha256": hashlib.sha256((out / "selected_hypotheses.md").read_bytes()).hexdigest(),
        "reader_calls_at_freeze": 0}, indent=2) + "\n")
    print(json.dumps({"components": 6, "qa": 12, "requests": 144,
                      "pilot": 48, "confirmatory": 96, "model": params}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
