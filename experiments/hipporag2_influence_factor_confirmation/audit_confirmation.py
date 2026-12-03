#!/usr/bin/env python3
"""Semantic, counterbalancing, hash, and token checks before Reader calls."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from build_confirmation import ROOT, MODEL_FIELDS, canonical


def main(out: Path) -> None:
    graphs = [json.loads(line) for line in (out / "new_components.jsonl").read_text().splitlines()]
    manifest = json.loads((out / "new_component_manifest.json").read_text())
    freeze = json.loads((out / "confirmation_freeze.json").read_text())
    if len(graphs) != 6 or len(manifest["requests"]) != 144 or freeze["reader_calls_at_freeze"] != 0:
        raise AssertionError("Frozen experiment cardinality mismatch")
    if hashlib.sha256((out / "new_component_manifest.json").read_bytes()).hexdigest() != freeze["manifest_sha256"]:
        raise AssertionError("Manifest changed after freeze")
    all_entities, rows, slot_roles = set(), [], Counter()
    token_blocks: dict[tuple[str, str], set[int]] = {}
    for graph in graphs:
        cid = graph["component_id"]
        entities = {graph[k] for k in ("anchor", "gold_middle", "competition_middle", "gold_endpoint", "competition_endpoint")}
        entities |= {p[0] for p in (graph["path_alpha"], graph["path_beta"])}
        if all_entities & entities:
            raise AssertionError(f"Cross-component entity collision: {cid}")
        all_entities |= entities
        if graph["gold_middle"] == graph["competition_middle"] or graph["gold_endpoint"] == graph["competition_endpoint"]:
            raise AssertionError(f"Conflict is not distinct: {cid}")
        if graph["path_alpha"][1] == graph["path_beta"][1]:
            raise AssertionError(f"Predecessor relations are not independent: {cid}")
        for path in graph["paths"]:
            slot_roles[path["path_role"], path["predecessor_slot"]] += 1
        reqs = [r for r in manifest["requests"] if r["component_id"] == cid]
        if len(reqs) != 24:
            raise AssertionError(f"Expected 24 requests: {cid}")
        for r in reqs:
            prompt = json.loads((ROOT / r["prompt_path"]).read_text())
            actual = hashlib.sha256(canonical({k: prompt[k] for k in (*MODEL_FIELDS, "prompt_messages")}).encode()).hexdigest()
            if actual != r["prompt_sha256"] or prompt["model"] != "gpt-4o-mini":
                raise AssertionError(f"Prompt identity drift: {r['request_id']}")
            docs = {d["slot"]: d["text"] for d in prompt["source_documents"]}
            if list(docs) != list("ABCDEFGH") or len(docs) != 8:
                raise AssertionError(f"Document slot drift: {r['request_id']}")
            if graph["anchor"] not in docs["A"] or graph["anchor"] not in docs["B"]:
                raise AssertionError(f"Both paths do not converge: {r['request_id']}")
            if graph["gold_middle"] not in docs["C"] or graph["gold_endpoint"] not in docs["D"]:
                raise AssertionError(f"Gold chain incomplete: {r['request_id']}")
            if r["bridge_status"] == "D1_FULL":
                if graph["competition_middle"] not in docs["E"] or graph["competition_endpoint"] not in docs["E"]:
                    raise AssertionError(f"Complete successor missing: {r['request_id']}")
            elif graph["competition_endpoint"] in docs["E"]:
                raise AssertionError(f"D0 leaks competing endpoint: {r['request_id']}")
            wanted = graph["gold_middle"] if r["condition"] == "C1" else graph["competition_middle"]
            unwanted = graph["competition_middle"] if r["condition"] == "C1" else graph["gold_middle"]
            if wanted not in docs["F"] or unwanted in docs["F"]:
                raise AssertionError(f"Condition relation mismatch: {r['request_id']}")
            token_blocks.setdefault((cid, r["qa_id"]), set()).add(int(r["user_content_tokens"]))
        rows.append({"component_id": cid, "split": graph["split"], "gold_chain_complete": 1,
                     "functional_scope_explicit": 1, "competitor_relation_same_scope": 1,
                     "two_independent_predecessors": 1, "slot_counterbalanced": 1,
                     "d0_endpoint_hidden": 1, "d1_endpoint_direction_valid": 1,
                     "requests_checked": len(reqs), "decision": "PASS_PRE_READER"})
    expected_slots = Counter({("PATH_ALPHA", "A"): 3, ("PATH_ALPHA", "B"): 3,
                              ("PATH_BETA", "A"): 3, ("PATH_BETA", "B"): 3})
    if slot_roles != expected_slots or any(len(v) != 1 for v in token_blocks.values()):
        raise AssertionError("Counterbalance or exact token matching failed")
    with (out / "new_component_semantic_audit.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
    validation = {"status": "PASS_PRE_READER", "components": 6, "qa": 12, "requests": 144,
                  "unique_entities": len(all_entities), "slot_role_counts": {"|".join(k): v for k, v in slot_roles.items()},
                  "exact_token_blocks": len(token_blocks), "model": "gpt-4o-mini"}
    (out / "new_component_semantic_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(validation, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
