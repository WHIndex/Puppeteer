#!/usr/bin/env python3
"""Freeze independent, auditable three-hop path-continuation controls."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

import tiktoken

ROOT = Path(__file__).resolve().parents[2]
OLD_PROMPT = ROOT / "runs/20261121_222054_hipporag2_dependency_conditioned_influence/controlled_path_prompts/l3_h2_bfull_alt0/C2.json"
TOKEN_CACHE = ROOT / "runs/20261121_222054_hipporag2_dependency_conditioned_influence/tokenizer_cache"
MODEL_FIELDS = ("model", "temperature", "seed", "max_completion_tokens")

# Each tuple is an independent source component. Role types repeat twice to
# distinguish entity-specific results from a role-predicate regularity.
COMPONENTS = [
    ("S01", "Ilen", "Merin", "Sera", "Slate Haven", "Glass Point", "Project Cobalt", "Facility Reed", "sole assigned mentor"),
    ("S02", "Avela", "Dorin", "Tovin", "Copper Reach", "Silver Quay", "Project Juniper", "Facility Birch", "sole assigned mentor"),
    ("S03", "Beren", "Nelis", "Corva", "Amber Gate", "Ivory Dock", "Project Ember", "Facility Larch", "sole appointed supervisor"),
    ("S04", "Celin", "Faris", "Morga", "North Vale", "East Moor", "Project Saffron", "Facility Cedar", "sole appointed supervisor"),
    ("S05", "Davra", "Pelin", "Runa", "Stone Harbor", "Flint Pier", "Project Willow", "Facility Opal", "sole designated instructor"),
    ("S06", "Elian", "Jorin", "Wessa", "Pine Summit", "Elm Crossing", "Project Topaz", "Facility Quartz", "sole designated instructor"),
    ("S07", "Fena", "Korin", "Zella", "Moss Terminal", "Dawn Terminal", "Project Rowan", "Facility Mica", "sole assigned guide"),
    ("S08", "Gavin", "Loris", "Yuma", "Cairn Station", "Dusk Station", "Project Hazel", "Facility Onyx", "sole assigned guide"),
]
BRIDGES = ("D0_MISSING", "D1_FULL", "D2_WRONG_PREDICATE")
CONDITIONS = ("C0", "C1", "C2")
FIELDNAMES = ["request_id", "component_id", "split", "qa_id", "path_kind", "bridge_status",
              "alternative", "condition", "replicate", "prompt_sha256", "prompt_path", "question",
              "gold_answer", "competing_answer", "user_content_tokens", "document_count",
              "status", "answer", "raw_response_path", "model_actual", "usage_prompt_tokens",
              "usage_completion_tokens", "provider_request_id", "elapsed_seconds", "http_status", "error_type"]


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def save(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text() != text:
            raise ValueError(f"Frozen artifact drift: {path}")
        return
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


def role_relation(anchor: str, role: str, person: str) -> str:
    return f"{anchor}'s {role} for the 2031 cycle is {person}."


def graph(spec: tuple) -> dict:
    cid, anchor, gold_mid, competitor, gold_end, comp_end, project, facility, role = spec
    q = [
        ("Q1", f"What is the registered station for the 2031 cycle of the {role} for the 2031 cycle of the lead analyst of {project}?"),
        ("Q2", f"What is the registered station for the 2031 cycle of the {role} for the 2031 cycle of the chief technician of {facility}?"),
    ]
    edges = [
        {"subject": project, "predicate": "lead analyst", "object": anchor, "hop": 1, "source": "A"},
        {"subject": facility, "predicate": "chief technician", "object": anchor, "hop": 1, "source": "B"},
        {"subject": anchor, "predicate": role + " for 2031", "object": gold_mid, "hop": 2, "source": "C", "functional_scope": "one assigned person in the 2031 cycle"},
        {"subject": gold_mid, "predicate": "registered station for 2031", "object": gold_end, "hop": 3, "source": "D"},
    ]
    return {"component_id": cid, "synthetic": True, "split": "PILOT" if cid in {"S01", "S02"} else "DEVELOPMENT" if cid in {"S03", "S04", "S05"} else "HELDOUT",
            "entities": {"anchor": anchor, "gold_middle": gold_mid, "competition_middle": competitor,
                         "gold_endpoint": gold_end, "competition_endpoint": comp_end,
                         "path_starts": [project, facility]},
            "role_predicate": role, "gold_edges": edges,
            "competing_edge": {"subject": anchor, "predicate": role + " for 2031", "object": competitor,
                               "hop": 2, "source": "F", "functional_scope": "one assigned person in the 2031 cycle"},
            "qa": [{"qa_id": qid, "question": question, "gold_answer": gold_end,
                    "competing_answer": comp_end, "gold_edge_sources": ["A" if qid == "Q1" else "B", "C", "D"],
                    "path_length": 3, "target_hop": 2} for qid, question in q]}


def docs_for(spec: tuple, qid: str, bridge: str, condition: str, alt: str) -> list[dict]:
    cid, anchor, gold_mid, competitor, gold_end, comp_end, project, facility, role = spec
    by_slot = {
        "A": f"The lead analyst of {project} is {anchor}.",
        "B": f"The chief technician of {facility} is {anchor}.",
        "C": role_relation(anchor, role, gold_mid),
        "D": f"{gold_mid}'s registered station for the 2031 cycle is {gold_end}.",
        "E": (f"{competitor}'s registered station for the 2031 cycle is {comp_end}." if bridge == "D1_FULL"
              else f"{competitor} inspected {comp_end} during the 2031 cycle." if bridge == "D2_WRONG_PREDICATE"
              else f"{competitor} catalogued a sealed box during the 2031 cycle."),
        "F": (f"{anchor}'s scheduling file was indexed during the 2031 cycle." if condition == "C0"
              else role_relation(anchor, role, gold_mid if condition == "C1" else competitor)),
        "G": f"The registry index contains Card {cid}.",
        "H": f"Card {cid} records an inspection date.",
    }
    if alt == "A1_MULTIHOP":
        by_slot["G"] = f"{anchor}'s {role} registry entry for the 2031 cycle is Card {cid}."
        by_slot["H"] = f"Card {cid} names {gold_mid} as {anchor}'s {role} for the 2031 cycle."
    if alt == "A2_DIRECT":
        subject = f"the lead analyst of {project}" if qid == "Q1" else f"the chief technician of {facility}"
        by_slot["G"] = f"The registered station for the 2031 cycle of the {role} for the 2031 cycle of {subject} is {gold_end}."
    return [{"source": f"{cid} Record {slot}", "slot": slot, "text": by_slot[slot], "position": i+1}
            for i, slot in enumerate("ABCDEFGH")]


def user_content(docs: list[dict], question: str, pad: int) -> str:
    passages = "\n\n".join(f"Source: {d['source']}\n{d['text']}" for d in docs)
    return passages + "\nMetadata tags:" + " tag" * pad + "\n\nQuestion: " + question + "\nThought: "


def build(out: Path) -> None:
    source = json.loads(OLD_PROMPT.read_text())
    params = {k: source[k] for k in MODEL_FIELDS}
    if params != {"model": "gpt-4o-mini", "temperature": 0.3, "seed": 101, "max_completion_tokens": 1024}:
        raise ValueError("Reader parameter drift")
    if not TOKEN_CACHE.is_dir():
        raise RuntimeError("Offline tokenizer cache missing")
    os.environ["TIKTOKEN_CACHE_DIR"] = str(TOKEN_CACHE)
    enc = tiktoken.encoding_for_model("gpt-4o-mini")
    if enc.name != "o200k_base":
        raise ValueError("Unexpected encoding")
    prefix = source["prompt_messages"][:-1]
    components = [graph(spec) for spec in COMPONENTS]
    save(out / "synthetic_relation_components.jsonl", "".join(canonical(c) + "\n" for c in components))
    drafts = []
    for spec, comp in zip(COMPONENTS, components):
        for qa in comp["qa"]:
            for bridge in BRIDGES:
                for condition in CONDITIONS:
                    repeats = 1 if condition == "C0" else 2
                    for rep in range(1, repeats+1):
                        drafts.append((spec, comp, qa, bridge, "A0_NONE", condition, rep))
            # Alternative proof and direct-answer control, fixed D1_FULL.
            if comp["component_id"] in {"S01", "S02", "S07", "S08"}:
                for alt in ("A1_MULTIHOP", "A2_DIRECT"):
                    for condition in ("C1", "C2"):
                        drafts.append((spec, comp, qa, "D1_FULL", alt, condition, 1))
    # Match actual target-model content tokens within each component/QA block.
    targets: dict[tuple[str, str], int] = {}
    for spec, comp, qa, bridge, alt, condition, rep in drafts:
        key = (comp["component_id"], qa["qa_id"])
        n = len(enc.encode(user_content(docs_for(spec, qa["qa_id"], bridge, condition, alt), qa["question"], 0)))
        targets[key] = max(targets.get(key, 0), n)
    targets = {key: value + 4 for key, value in targets.items()}
    records, ledger, audits = [], [], []
    for spec, comp, qa, bridge, alt, condition, rep in drafts:
        key = (comp["component_id"], qa["qa_id"])
        docs = docs_for(spec, qa["qa_id"], bridge, condition, alt)
        for pad in range(120):
            content = user_content(docs, qa["question"], pad)
            if len(enc.encode(content)) == targets[key]:
                break
        else:
            raise ValueError(f"Unable to match tokens: {key}/{bridge}/{alt}/{condition}")
        prompt = {**params, "prompt_messages": prefix + [{"role": "user", "content": content}],
                  "component_id": comp["component_id"], "qa_id": qa["qa_id"], "condition": condition,
                  "bridge_status": bridge, "alternative": alt, "question": qa["question"],
                  "gold_answer": qa["gold_answer"], "competing_answer": qa["competing_answer"],
                  "source_documents": docs, "pad_tokens": pad}
        phash = sha({k: prompt[k] for k in (*MODEL_FIELDS, "prompt_messages")})
        prompt["prompt_sha256"] = phash
        path = out / "prompts" / comp["component_id"] / qa["qa_id"] / bridge / alt / f"{condition}.json"
        save(path, json.dumps(prompt, ensure_ascii=False, indent=2) + "\n")
        rid = f"{comp['component_id']}_{qa['qa_id']}_{bridge}_{alt}_{condition}_R{rep}"
        record = {"request_id": rid, "component_id": comp["component_id"], "split": comp["split"],
                  "qa_id": qa["qa_id"], "path_kind": "THREE_HOP_TARGET_MIDDLE",
                  "bridge_status": bridge, "alternative": alt, "condition": condition, "replicate": rep,
                  "prompt_sha256": phash, "prompt_path": str(path.relative_to(ROOT)),
                  "question": qa["question"], "gold_answer": qa["gold_answer"],
                  "competing_answer": qa["competing_answer"], "user_content_tokens": targets[key],
                  "document_count": len(docs)}
        records.append(record)
        ledger.append({**record, "status": "NOT_RUN"})
        audits.append({"request_id": rid, "component_id": comp["component_id"], "qa_id": qa["qa_id"],
                       "bridge_status": bridge, "alternative": alt, "condition": condition,
                       "replicate": rep, "encoding": enc.name, "user_content_tokens": targets[key],
                       "pad_tokens": pad, "prompt_sha256": phash})
    if len(records) != 272 or len({r["request_id"] for r in records}) != 272:
        raise AssertionError("Expected 272 frozen request units")
    manifest = {"status": "FROZEN_BEFORE_READER", "model": params,
                "api_base": "https://api.key77qiqi.xyz/v1", "source_prompt_sha256": sha(source),
                "design": "8_COMPONENTS_2_PATHS_3_BRIDGES_C0_C1_C2_REPEAT_C1_C2_PLUS_4_COMPONENT_ALT",
                "split": {"pilot": ["S01", "S02"], "development": ["S03", "S04", "S05"],
                          "heldout": ["S06", "S07", "S08"]},
                "analysis_frozen": {"primary": "component-level paired difference in C2 wrong-answer rate D1-D0 minus C1 difference; all assigned requests, no adoption conditioning",
                                    "secondary": ["D2-D0", "C2 relation assertion", "Q1 versus Q2", "A1 versus A0 versus A2"],
                                    "unit": "independent synthetic component", "no_model_tuning_on_heldout": True},
                "requests": records}
    save(out / "controlled_condition_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    path = out / "controlled_reader_results.csv"
    if path.exists():
        with path.open(newline="") as f:
            old = list(csv.DictReader(f))
        if [(r["request_id"], r["prompt_sha256"]) for r in old] != [(r["request_id"], r["prompt_sha256"]) for r in ledger]:
            raise ValueError("Reader ledger drift")
    else:
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, FIELDNAMES)
            writer.writeheader()
            writer.writerows(ledger)
    with (out / "gpt4o_token_budget_audit.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(audits[0]))
        writer.writeheader()
        writer.writerows(audits)
    print(json.dumps({"components": len(components), "questions": 16, "requests": len(records),
                      "pilot_requests": sum(r["split"] == "PILOT" for r in records),
                      "target_model": params["model"], "token_blocks": len(targets)}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    build(p.parse_args().out.resolve())
