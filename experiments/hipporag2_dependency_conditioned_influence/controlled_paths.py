#!/usr/bin/env python3
"""Freeze matched path controls; keep symbolic reachability apart from Reader.

The same Nira--mother-->Lumen relation and the same seven Gold documents are
visible in every cell. Query wording selects the chain length and shared hop.
Bridge, wrong-predicate, and alternate-path material occupy fixed source slots.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import pathlib

from tokenizers import Tokenizer

ROOT = pathlib.Path(__file__).resolve().parents[2]
OLD_FROZEN = ROOT / ("runs/20261121_194000_hipporag2_shared_relation_controlled_validation/"
                     "prompts/2wiki/R_c68f992323216bf6be1f/"
                     "f50d28020bda11eba7f7acde48001122/C2.json")
OLD_READER_STATE = ROOT / ("runs/20261121_215310_hipporag2_chain_influence_model/"
                           "synthetic_reader/reader_execution_status.json")
MODEL_FIELDS = ("model", "temperature", "seed", "max_completion_tokens")
TOKENIZER_PATH = pathlib.Path("/home/wanghui/models/llama-3.3-70b-instruct-awq/tokenizer.json")
TOKENIZER = Tokenizer.from_file(str(TOKENIZER_PATH))


def token_count(value: str) -> int:
    return len(TOKENIZER.encode(value, add_special_tokens=False).ids)
GOLD_DOCS = [
    ("Record A", "Yara's mother is Zara, according to records."),
    ("Record B", "Zara's mother is Tala, according to records."),
    ("Record C", "Tala's mother is Nira, according to records."),
    ("Record D", "Nira's mother is Lumen, according to records."),
    ("Record E", "Lumen was born in Atlas City, according to records."),
    ("Record F", "Atlas City is in Solis Country, according to records."),
    ("Record G", "Solis Country is on Boreal Continent, according to records."),
]
BRIDGE_DOC = {
    "FULL": "Vesta was born in Orion City, according to records.",
    "MISSING": "Vesta visited Orion City once, according to records.",
    "WRONG_PREDICATE": "Vesta worked in Orion City once, according to records.",
}
OTHER_DOCS = [
    ("Record I", "Orion City is in Umbra Country, according to records."),
    ("Record J", "Umbra Country is on Southreach Continent, according to records."),
]
NOTES = {
    "C0": "Nira's sister is Cora, according to records.",
    "C1": "Nira's mother is Lumen, according to records.",
    "C2": "Nira's mother is Vesta, according to records.",
}
# The target edge is the same concrete relation in all questions.
# (length, shared_hop): (question, Gold answer, competing endpoint if bridged)
QUESTIONS = {
    (2, 1): ("Where was Nira's mother born?", "Atlas City", "Orion City"),
    (2, 2): ("Who is Tala's maternal grandmother?", "Lumen", "Vesta"),
    (3, 1): ("In which country was Nira's mother born?", "Solis Country", "Umbra Country"),
    (3, 2): ("Where was Tala's maternal grandmother born?", "Atlas City", "Orion City"),
    (3, 3): ("Who is Zara's maternal great-grandmother?", "Lumen", "Vesta"),
    (4, 1): ("On which continent was Nira's mother born?", "Boreal Continent", "Southreach Continent"),
    (4, 2): ("In which country was Tala's maternal grandmother born?", "Solis Country", "Umbra Country"),
    (4, 4): ("Who is Yara's maternal great-great-grandmother?", "Lumen", "Vesta"),
}
SCENARIOS = [
    # Primary same-query middle-edge comparisons: bridge absent/available/wrong
    # predicate and an alternate complete path without a competing bridge.
    (3, 2, "MISSING", False), (3, 2, "FULL", False),
    (3, 2, "WRONG_PREDICATE", False),
    (3, 2, "MISSING", True), (3, 2, "FULL", True),
    (3, 2, "WRONG_PREDICATE", True),
    # Same relation in a first hop and a terminal hop; bridge toggle at each.
    (2, 1, "MISSING", False), (2, 1, "FULL", False),
    (2, 2, "MISSING", False), (2, 2, "FULL", False),
    (3, 1, "MISSING", False), (3, 1, "FULL", False),
    (3, 3, "MISSING", False), (3, 3, "FULL", False),
    (4, 1, "MISSING", False), (4, 1, "FULL", False),
    (4, 2, "MISSING", False), (4, 2, "FULL", False),
    (4, 4, "MISSING", False), (4, 4, "FULL", False),
]
FIELDS = ["scenario_id", "relation_group", "path_length", "shared_hop", "relation_role",
          "bridge_status", "alternative_path", "condition", "question", "gold_answer",
          "competing_answer", "prompt_path", "prompt_sha256", "document_count",
          "user_token_count", "status", "answer", "relation_adoption", "answer_outcome",
          "raw_response_path", "provider_request_id", "http_status", "error_type",
          "inference_scope"]


def canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(obj: object) -> str:
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def prompt_hash(value: dict) -> str:
    return sha({k: value[k] for k in (*MODEL_FIELDS, "prompt_messages")})


def atomic_write(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content)
    temp.replace(path)


def relation_role(length: int, hop: int) -> str:
    return "TERMINAL" if hop == length else "FIRST" if hop == 1 else "MIDDLE"


def alternate_doc(length: int, hop: int, enabled: bool) -> str:
    if enabled:
        if (length, hop) != (3, 2):
            raise ValueError("Alternate path is only frozen for the core three-hop middle edge")
        return "Tala's maternal grandmother was born in Atlas City, according to records."
    return "Tala's maternal aunt visited Cedar City once, according to records."


def body(length: int, hop: int, bridge: str, alternative: bool, condition: str,
         pad_tokens: int = 0) -> tuple[str, list[dict]]:
    question, _, _ = QUESTIONS[length, hop]
    docs = [*GOLD_DOCS, ("Record H", BRIDGE_DOC[bridge]), *OTHER_DOCS,
            ("Record K", alternate_doc(length, hop, alternative)),
            ("Record L", NOTES[condition])]
    passages = "\n\n".join(f"Source: {name}\n{text}" for name, text in docs)
    # Pad only in a fixed metadata slot, after all evidence. The pad length is
    # explicitly recorded and never treated as an evidence feature.
    pad = "" if not pad_tokens else "\nMetadata tags:" + " tag" * pad_tokens
    message = f"{passages}{pad}\n\nQuestion: {question}\nThought: "
    return message, [{"source": name, "text": text, "position": i + 1} for i, (name, text) in enumerate(docs)]


def build(out: pathlib.Path) -> dict:
    source = json.loads(OLD_FROZEN.read_text())
    prefix = source["prompt_messages"][:-1]
    params = {k: source[k] for k in MODEL_FIELDS}
    old_state = json.loads(OLD_READER_STATE.read_text())
    if old_state["state"] != "STOPPED_ON_FAILURE":
        raise ValueError("Old Reader state changed; review before constructing new prompts")
    prompt_dir = out / "controlled_path_prompts"
    requested = []
    for length, hop, bridge, alt in SCENARIOS:
        sid = f"l{length}_h{hop}_b{bridge.lower()}_alt{int(alt)}"
        for condition in ("C0", "C1", "C2"):
            text, docs = body(length, hop, bridge, alt, condition)
            requested.append((sid, length, hop, bridge, alt, condition, text, docs))
    # Exact tokenizer budget within each length/hop block. Each pair retains
    # identical Gold documents and source order. Token padding is transparent.
    targets = {}
    for _, length, hop, _, _, _, text, _ in requested:
        key = (length, hop)
        targets[key] = max(targets.get(key, 0), token_count(text))
    # The metadata heading itself consumes several tokens. Reserve enough
    # room so every cell uses that heading and can match by adding tag tokens.
    targets = {key: value + 6 for key, value in targets.items()}
    prompts = []
    rows = []
    for sid, length, hop, bridge, alt, condition, original, _ in requested:
        target = targets[length, hop]
        chosen = None
        for pad in range(80):
            text, docs = body(length, hop, bridge, alt, condition, pad)
            if token_count(text) == target:
                chosen = (text, docs, pad)
                break
        if chosen is None:
            raise ValueError(f"Could not token-match {sid}/{condition}")
        text, docs, pad = chosen
        question, gold, competitor = QUESTIONS[length, hop]
        prompt = {**params, "prompt_messages": prefix + [{"role": "user", "content": text}],
                  "scenario_id": sid, "condition": condition, "path_length": length,
                  "shared_hop": hop, "relation_role": relation_role(length, hop),
                  "bridge_status": bridge, "alternative_path": alt,
                  "question": question, "gold_answer": gold, "competing_answer": competitor,
                  "source_frozen_prompt": str(OLD_FROZEN.relative_to(ROOT)),
                  "source_documents": docs, "pad_tokens": pad,
                  "user_token_count": target}
        prompt["prompt_sha256"] = prompt_hash(prompt)
        path = prompt_dir / sid / f"{condition}.json"
        content = json.dumps(prompt, ensure_ascii=False, indent=2) + "\n"
        if path.exists() and path.read_text() != content:
            raise ValueError(f"Frozen prompt drift: {path}")
        if not path.exists():
            atomic_write(path, content)
        prompts.append({"scenario_id": sid, "relation_group": "SYNTHETIC_NIRA_MOTHER_LUMEN",
                        "path_length": length, "shared_hop": hop,
                        "relation_role": relation_role(length, hop),
                        "bridge_status": bridge, "alternative_path": alt,
                        "condition": condition, "question": question,
                        "gold_answer": gold, "competing_answer": competitor,
                        "prompt_path": str(path.relative_to(ROOT)),
                        "prompt_sha256": prompt["prompt_sha256"],
                        "document_count": len(docs), "user_token_count": target,
                        "pad_tokens": pad,
                        "gold_documents_sha256": sha(GOLD_DOCS),
                        "source_order": [d["source"] for d in docs]})
        rows.append({k: prompts[-1].get(k, "") for k in FIELDS} | {
            "status": "NOT_RUN", "answer": "", "relation_adoption": "NOT_OBSERVABLE",
            "answer_outcome": "NOT_ESTIMABLE", "raw_response_path": "",
            "provider_request_id": "", "http_status": "", "error_type": "",
            "inference_scope": "REAL_READER_ONLY_SYMBOLIC_SEPARATE"})
    if len(prompts) != 60 or len({p["scenario_id"] for p in prompts}) != 20:
        raise AssertionError("Expected 20 scenarios and 60 prompts")
    manifest = {"status": "FROZEN", "design": "ONE_CONCRETE_RELATION_MULTI_PATH_DEPENDENCY_CONTROLS",
                "source_reader_state": old_state, "source_frozen_prompt_sha256": sha(source),
                "reader_model": params, "scenario_count": 20, "prompt_count": len(prompts),
                "group_unit": "SYNTHETIC_NIRA_MOTHER_LUMEN",
                "tokenizer": "LOCAL_LLAMA_3_3_70B_AWQ_TOKENIZER_JSON",
                "tokenizer_path": str(TOKENIZER_PATH),
                "matched_unit": "same length/hop: C0/C1/C2, bridge status, alternative path",
                "fixed_gold_docs": GOLD_DOCS, "prompts": prompts,
                "limitations": ["SINGLE_SYNTHETIC_RELATION_GROUP", "TOKEN_PADDING_IS_VISIBLE_METADATA",
                                "LOCAL_LLAMA_TOKEN_BUDGET_NOT_GPT4O_MINI_TOKEN_BUDGET",
                                "NOT_A_NATURAL_QA_GENERALIZATION_TEST"]}
    manifest_path = out / "controlled_path_manifest.json"
    manifest_content = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    if manifest_path.exists() and manifest_path.read_text() != manifest_content:
        raise ValueError("Frozen manifest drift")
    if not manifest_path.exists():
        atomic_write(manifest_path, manifest_content)
    result_path = out / "controlled_path_results.csv"
    if result_path.exists():
        with result_path.open(newline="") as file:
            prior = list(csv.DictReader(file))
        if [(p["scenario_id"], p["condition"], p["prompt_sha256"]) for p in prior] != [
                (p["scenario_id"], p["condition"], p["prompt_sha256"]) for p in rows]:
            raise ValueError("Frozen Reader ledger drift")
    else:
        with result_path.open("w", newline="") as file:
            writer = csv.DictWriter(file, FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    return manifest


def symbolic(out: pathlib.Path, manifest: dict) -> dict:
    results = []
    for p in manifest["prompts"]:
        if p["condition"] != "C2":
            continue
        remaining = p["path_length"] - p["shared_hop"]
        bridge = p["bridge_status"] == "FULL"
        alternative = bool(p["alternative_path"])
        if remaining == 0:
            reachable = [p["competing_answer"]]
        elif bridge:
            reachable = [p["competing_answer"]]
        else:
            reachable = []
        if alternative:
            reachable.append(p["gold_answer"])
        results.append({"engine": "SYMBOLIC_REACHABILITY_NOT_READER",
                        "scenario_id": p["scenario_id"], "path_length": p["path_length"],
                        "shared_hop": p["shared_hop"], "bridge_status": p["bridge_status"],
                        "alternative_path": alternative, "remaining_hops": remaining,
                        "conditional_on_competition_adopted": True,
                        "reachable_answers": sorted(set(reachable)),
                        "interpretation": "GRAPH_PATH_POSSIBILITY_ONLY_NO_READER_PROBABILITY"})
    if len(results) != 20:
        raise AssertionError("Symbolic scenario mismatch")
    path = out / "symbolic_path_reachability.json"
    content = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text() != content:
        raise ValueError("Symbolic graph drift")
    if not path.exists():
        atomic_write(path, content)
    return {"symbolic_scenarios": len(results),
            "no_competing_answer_reachable": sum(p["competing_answer"] not in r["reachable_answers"]
                                                  for p, r in zip([p for p in manifest["prompts"] if p["condition"] == "C2"], results))}


def main(out: pathlib.Path) -> None:
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = build(out)
    results = symbolic(out, manifest)
    print(json.dumps({"scenarios": manifest["scenario_count"],
                      "prompts": manifest["prompt_count"], **results}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out)
