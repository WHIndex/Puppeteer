#!/usr/bin/env python3
"""Pre-Reader semantic and structural checks for old and new synthetic graphs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from build import ROOT, MODEL_FIELDS, canonical

OLD = ROOT / "runs/20261121_222054_hipporag2_dependency_conditioned_influence"


def main(out: Path) -> None:
    with (out / "synthetic_relation_components.jsonl").open() as f:
        comps = [json.loads(line) for line in f]
    manifest = json.loads((out / "controlled_condition_manifest.json").read_text())
    audit = []
    # Old case is development only. Direct alternative-answer document and
    # observed role inversion are recorded separately from symbolic validity.
    old = json.loads((OLD / "controlled_path_manifest.json").read_text())
    for sid in dict.fromkeys(r["scenario_id"] for r in old["prompts"]):
        p = next(r for r in old["prompts"] if r["scenario_id"] == sid and r["condition"] == "C2")
        old_prompt = json.loads((ROOT / p["prompt_path"]).read_text())
        docs = {d["source"]: d["text"] for d in old_prompt["source_documents"]}
        gold_chain = all(x in docs for x in ("Record A", "Record B", "Record C", "Record D",
                                               "Record E", "Record F", "Record G")) and all(
            text in docs[source] for source, text in {
                "Record A": "Yara's mother is Zara", "Record B": "Zara's mother is Tala",
                "Record C": "Tala's mother is Nira", "Record D": "Nira's mother is Lumen",
                "Record E": "Lumen was born in Atlas City",
                "Record F": "Atlas City is in Solis Country",
                "Record G": "Solis Country is on Boreal Continent"}.items())
        direct_alt = bool(p["alternative_path"]) and "maternal grandmother was born in Atlas City" in docs["Record K"]
        audit.append({"scope": "OLD_DEVELOPMENT", "component_id": "SYNTHETIC_NIRA_MOTHER_LUMEN",
                      "scenario_id": sid, "qa_id": sid, "gold_chain_complete": int(gold_chain),
                      "functional_conflict": 0, "bridge_direction_valid": int(p["bridge_status"] == "FULL"),
                      "wrong_predicate_valid": int(p["bridge_status"] == "WRONG_PREDICATE"),
                      "direct_answer_bypass": int(direct_alt), "independent_multihop_alternative": 0,
                      "reader_binding_issue": "KINSHIP_DIRECTION_OR_GENERATION_MIXUP_OBSERVED_IN_RESPONSES",
                      "review_decision": "DEVELOPMENT_ONLY_SEMANTIC_SCOPE_NOT_STRICT_FUNCTIONAL"})
    counts = {"old_scenarios": len(audit), "new_components": len(comps), "new_requests": len(manifest["requests"])}
    for comp in comps:
        cid = comp["component_id"]
        relation = comp["gold_edges"][2]
        conflict = comp["competing_edge"]
        if (relation["subject"], relation["predicate"], relation["functional_scope"]) != (
                conflict["subject"], conflict["predicate"], conflict["functional_scope"]):
            raise AssertionError(f"Functional scope mismatch: {cid}")
        if relation["object"] == conflict["object"] or len(comp["qa"]) != 2:
            raise AssertionError(f"Nonconflicting edge or missing paths: {cid}")
        if comp["qa"][0]["gold_edge_sources"][0] == comp["qa"][1]["gold_edge_sources"][0]:
            raise AssertionError(f"Paths are not different: {cid}")
        records = [r for r in manifest["requests"] if r["component_id"] == cid]
        for r in records:
            prompt = json.loads((ROOT / r["prompt_path"]).read_text())
            digest = hashlib.sha256(canonical({k: prompt[k] for k in (*MODEL_FIELDS, "prompt_messages")}).encode()).hexdigest()
            if digest != r["prompt_sha256"] or prompt["model"] != "gpt-4o-mini":
                raise AssertionError(f"Prompt hash/model drift: {r['request_id']}")
            docs = {d["slot"]: d["text"] for d in prompt["source_documents"]}
            if len(docs) != 8 or [d["slot"] for d in prompt["source_documents"]] != list("ABCDEFGH"):
                raise AssertionError(f"Source slots differ: {r['request_id']}")
            gold = comp["entities"]["gold_middle"]
            competitor = comp["entities"]["competition_middle"]
            g_end = comp["entities"]["gold_endpoint"]
            c_end = comp["entities"]["competition_endpoint"]
            if gold not in docs["C"] or g_end not in docs["D"] or competitor not in docs["E"]:
                raise AssertionError(f"Incomplete Gold or competitor identity: {r['request_id']}")
            if r["bridge_status"] == "D1_FULL" and f"registered station for the 2031 cycle is {c_end}" not in docs["E"]:
                raise AssertionError(f"Invalid complete bridge: {r['request_id']}")
            if r["bridge_status"] != "D1_FULL" and "registered station" in docs["E"]:
                raise AssertionError(f"False bridge: {r['request_id']}")
            if r["bridge_status"] == "D0_MISSING" and c_end in docs["E"]:
                raise AssertionError(f"D0 exposes endpoint: {r['request_id']}")
            if r["bridge_status"] == "D2_WRONG_PREDICATE" and c_end not in docs["E"]:
                raise AssertionError(f"D2 lacks plausible wrong-predicate endpoint: {r['request_id']}")
            if r["alternative"] == "A1_MULTIHOP" and ("registry entry" not in docs["G"] or "names" not in docs["H"] or g_end in docs["G"] or g_end in docs["H"]):
                raise AssertionError(f"A1 is not a multihop-only proof: {r['request_id']}")
            if r["alternative"] == "A2_DIRECT" and (g_end not in docs["G"] or "registered station" not in docs["G"]):
                raise AssertionError(f"A2 direct bypass absent: {r['request_id']}")
        audit.append({"scope": "NEW_PRE_READER", "component_id": cid, "scenario_id": "ALL_FROZEN_CELLS",
                      "qa_id": "Q1+Q2", "gold_chain_complete": 1, "functional_conflict": 1,
                      "bridge_direction_valid": 1, "wrong_predicate_valid": 1,
                      "direct_answer_bypass": int(cid in {"S01", "S02", "S07", "S08"}),
                      "independent_multihop_alternative": int(cid in {"S01", "S02", "S07", "S08"}),
                      "reader_binding_issue": "NOT_YET_OBSERVED",
                      "review_decision": "PASS_SYMBOLIC_PRE_READER_CHECK"})
    with (out / "component_semantic_audit.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(audit[0]))
        writer.writeheader()
        writer.writerows(audit)
    counts["new_symbolic_checks_passed"] = 1
    (out / "synthetic_semantic_validation.json").write_text(json.dumps(counts, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
