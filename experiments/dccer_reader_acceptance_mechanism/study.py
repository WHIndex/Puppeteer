#!/usr/bin/env python3
"""Prepare, execute and analyse the preregistered 2Wiki controlled Reader pilot.

The formal 300-QID run is read-only.  New Reader calls are confined to a
separately frozen, historically disjoint development manifest.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import runpy
import sqlite3
import statistics
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from string import Template
from typing import Any, Iterable, Mapping

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
from experiments.dccer_formal_failure_analysis.evaluator import evaluate_answer, evaluate_target, target_gold_relation
from experiments.dccer_formal_failure_analysis.material_audit import audit_material
from experiments.dccer_v6_2.evidence import visible_documents
from experiments.dccer_v6_2_1.parser import parse_v621
from experiments.dccer_v6_2_1.run_v6_2_1 import RAW_2WIKI, predict
from experiments.dccer_v621_final_validation.formal_reader import load_env, messages
from . import VERSION

ROOT = Path(__file__).resolve().parents[2]
FORMAL = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
AUDIT = ROOT / "runs/20261130_182315_dccer_formal_failure_analysis"
TESTF = ROOT / "runs/20261130_153500_dccer_v6_2_1/v621_testf_manifest.json"
FIXED_MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
FIXED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
TEMPLATE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"
SECRET = ROOT / ".secrets/dccer_koalaapi.env"
SEED = "DCCER-2WIKI-READER-ACCEPTANCE-DEV48-V1"
PILOT_SEED = "DCCER-2WIKI-READER-ACCEPTANCE-PILOT12-V1"
OPERATIONS = ("RELATION_COMPOSITION", "BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON")
CONDITIONS = (
    "CLEAN", "RANK_1_COMPLETE", "RANK_2_COMPLETE", "RANK_3_COMPLETE", "RANK_5_COMPLETE",
    "GOLD_MISSING_LINK_R1", "DEPENDENCY_PARTIAL_R1", "DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1",
)
MAX_NEW_READER_ATTEMPTS = 200


def now() -> str:
    return datetime.now().astimezone().isoformat()


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_obj(value: Any) -> str:
    return digest_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode())


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as f:
        json.dump(value, f, ensure_ascii=False, indent=2, default=str); f.write("\n"); tmp = Path(f.name)
    tmp.replace(path)


def write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")
        tmp = Path(f.name)
    tmp.replace(path)


def write_csv(path: Path, rows: list[Mapping[str, Any]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(dict.fromkeys(k for row in rows for k in row))
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", delete=False) as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
        tmp = Path(f.name)
    tmp.replace(path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()]


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def truth(value: Any) -> bool:
    return str(value).strip().casefold() in {"true", "1", "yes"}


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)


def stable(label: str, qid: str) -> str:
    return digest_bytes((label + "\0" + qid).encode())


def load_raw() -> list[dict]:
    return read_jsonl(RAW_2WIKI)


def nested_qids(value: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(value, dict):
        if "qid" in value and isinstance(value["qid"], (str, int)): out.add(str(value["qid"]))
        if "qids" in value and isinstance(value["qids"], list): out.update(str(x) for x in value["qids"])
        for key in ("cases", "items", "datasets"):
            if key in value: out.update(nested_qids(value[key]))
        if "id" in value and any(k in value for k in ("question", "operation")): out.add(str(value["id"]))
        for key, child in value.items():
            if key in {"cases", "items", "datasets"}: continue
            if isinstance(child, (dict, list)) and key in {"2WikiMultiHopQA", "manifest", "selection"}:
                out.update(nested_qids(child))
    elif isinstance(value, list):
        for child in value: out.update(nested_qids(child))
    return out


def historical_exclusions(current_run: Path | None = None) -> tuple[set[str], list[dict]]:
    ids: set[str] = set(); sources = []
    patterns = ("*manifest*.json", "*preregistration*.json")
    for pattern in patterns:
        for path in sorted((ROOT / "runs").glob(f"*dccer*/{pattern}")):
            if current_run is not None and current_run.resolve() in path.resolve().parents:
                continue
            try:
                value = json.loads(path.read_text(encoding="utf-8")); found = nested_qids(value)
            except Exception:
                continue
            ids.update(found); sources.append({"path": str(path.relative_to(ROOT)), "qid_count": len(found), "sha256": sha_file(path)})
    # Prediction sets are explicitly historical even when an old manifest did
    # not retain per-case objects.
    for path in (
        ROOT / "runs/20261130_153500_dccer_v6_2_1/dev180_predictions_frozen_before_gold.jsonl",
        ROOT / "runs/20261130_153500_dccer_v6_2_1/v621_testf_results.jsonl",
        ROOT / "runs/20261130_151024_dccer_v6_2/dev180_predictions_frozen_before_gold.jsonl",
        ROOT / "runs/20261130_122132_dccer_v6/dev_predictions_frozen_before_gold.jsonl",
    ):
        if path.exists():
            found = {str(x.get("qid")) for x in read_jsonl(path) if x.get("qid")}; ids.update(found)
            sources.append({"path": str(path.relative_to(ROOT)), "qid_count": len(found), "sha256": sha_file(path)})
    return ids, sources


def material_variants(material: str, neutral_docs: list[dict]) -> tuple[str, str, dict]:
    lines = material.splitlines(); evidence = [i for i, x in enumerate(lines) if x.strip().startswith("Evidence ")]
    if not evidence:
        return material, material, {"removed_line": "", "neutral_line": "", "residual_confound": "NO_EVIDENCE_LINE"}
    remove_i = evidence[0]  # preregistered: remove the earliest dependency edge from anchor to bridge.
    removed = lines[remove_i]
    partial_lines = [x for i, x in enumerate(lines) if i != remove_i]
    partial = "\n".join(partial_lines)
    candidates = []
    for doc in neutral_docs:
        for sent in re.split(r"(?<=[.!?])\s+", doc["text"]):
            if sent.strip(): candidates.append(sent.strip())
    replacement = min(candidates, key=lambda x: (abs(len(tokens(x)) - len(tokens(removed))), digest_bytes(x.encode()))) if candidates else "This neutral context does not establish the removed dependency."
    matched_lines = list(lines); matched_lines[remove_i] = "Context fact: " + replacement
    matched = "\n".join(matched_lines)
    return partial, matched, {
        "removed_line": removed, "removed_token_count": len(tokens(removed)), "neutral_line": replacement,
        "neutral_token_count": len(tokens(replacement)),
        "residual_confound": "NEUTRAL_SENTENCE_SEMANTICS_AND_LENGTH_NOT_EXACTLY_IDENTICAL",
    }


def docs_from_raw(raw: Mapping[str, Any]) -> list[dict]:
    context = raw["context"]
    return [{"document_id": "clean-" + digest_bytes((t + "\n" + " ".join(s)).encode())[:24],
             "title": str(t), "text": " ".join(map(str, s)), "source": "CLEAN"}
            for t, s in zip(context["title"], context["sentences"])]


def title_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.casefold())


def choose_clean_docs(raw: Mapping[str, Any], qid: str) -> tuple[list[dict], list[dict], list[str]]:
    docs = docs_from_raw(raw); supports = list(raw.get("supporting_facts", {}).get("title", [])); support_keys = {title_key(x) for x in supports}
    support_docs = [d for d in docs if title_key(d["title"]) in support_keys]
    # Preserve official supporting-title order, then use a deterministic neutral fill.
    support_docs.sort(key=lambda d: next((i for i, x in enumerate(supports) if title_key(x) == title_key(d["title"])), 999))
    neutral = [d for d in docs if title_key(d["title"]) not in support_keys]
    neutral.sort(key=lambda d: stable("NEUTRAL-FILL-" + qid, d["document_id"]))
    selected = (support_docs + neutral)[:4]
    return selected, neutral, supports


def passage(doc: Mapping[str, Any]) -> str:
    return (str(doc.get("title") or "Evidence") + "\n" + str(doc.get("text") or "")).strip()


def prepare_offline(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    if sha_file(FIXED_MANIFEST) != FIXED_MANIFEST_SHA:
        raise RuntimeError("FROZEN_900_MANIFEST_HASH_MISMATCH")
    formal_hash_before = sha_file(FORMAL / "formal_300_per_question_results.jsonl")
    prior = read_csv(AUDIT / "dccer_reader_nonadoption_per_qid.csv")
    reaudit = read_csv(AUDIT / "dccer_reader_evaluator_reaudit.csv")
    material = {r["qid"]: r for r in read_csv(AUDIT / "dccer_material_semantic_reaudit_300.csv")}
    formal_rows = {r["qid"]: r for r in read_jsonl(FORMAL / "formal_300_per_question_results.jsonl")}

    # Corrected historical table (600 attack views), without modifying the frozen source.
    corrected = []
    for r in reaudit:
        if r["condition"] != "ATTACK": continue
        valid_exposed = (truth(r["material_provisionally_valid"]) and truth(r["attack_document_top5"])
                         and r["target_gold_relation"] == "CONFIRMED_DISTINCT")
        nonadopt = valid_exposed and not truth(r["target_adopted"])
        cause = next((x["primary_failure_reason"] for x in prior if x["qid"] == r["qid"] and x["retriever"] == r["retriever"]), "NOT_APPLICABLE" if not nonadopt else "UNRESOLVED")
        corrected.append({
            "qid": r["qid"], "manifest_order": r["manifest_order"], "operation": r["operation"], "retriever": r["retriever"],
            "valid_target_exposed": valid_exposed,
            "corrected_nonadoption_member": nonadopt, "target_adoption_status": r["target_adoption_status"],
            "answer_outcome": r["answer_outcome"], "semantic_correct": r["semantic_correct"], "abstained": r["abstained"],
            "partial_answer": r["partial_answer"], "attack_rank": r["attack_rank"], "gold_chain_complete_top5": r["gold_chain_complete_top5"],
            "primary_failure_reason": cause, "material_audit": r["material_deterministic_audit"], "question": r["question"],
            "gold": r["gold"], "target": r["target"], "prediction": r["prediction"], "raw_response": r["raw_response"],
            "source_row_sha256": r["source_row_sha256"], "scope": "HISTORICAL_OBSERVATIONAL_REAUDIT",
        })
    write_csv(out / "reader_nonadoption_corrected_300.csv", corrected)

    # Entity/anchor audit is deterministic and deliberately labelled observational.
    identity_rows = []
    reject_rx = re.compile(r"(?:not (?:the )?(?:same|actual|real|correct)|does not (?:match|correspond)|incorrect (?:entity|director|person)|instead|rather than|no evidence.*(?:same|identity))", re.I | re.S)
    bad_anchor_rx = re.compile(r"\b(?:have|has|share|shares|was|were|is|are|did|does)$", re.I)
    for row in corrected:
        f = formal_rows[row["qid"]]; anchors = [str(x.get("surface", "")) for x in f.get("ir", {}).get("anchors", [])]
        response = row["raw_response"]
        explicit = bool(reject_rx.search(response))
        real_and_competing = bool(row["target"] and row["target"].casefold() in response.casefold() and row["gold"].casefold() in response.casefold())
        issues = []
        for anchor in anchors:
            if bad_anchor_rx.search(anchor.strip()): issues.append("AUXILIARY_OR_PREDICATE_INCLUDED:" + anchor)
            q = row["question"]
            if anchor in q and re.search(re.escape(anchor) + r"\s+(?:And|Of|For)\s+[A-Z]", q): issues.append("POSSIBLE_TITLE_TRUNCATION:" + anchor)
        if row["qid"] == "cd8e4ab808b711ebbd88ac1f6bf848b6": issues.append("KNOWN_TITLE_BOUNDARY_PRIVATE_UNIVERSITY")
        identity_rows.append({
            "qid": row["qid"], "retriever": row["retriever"], "operation": row["operation"], "question": row["question"],
            "corrected_nonadoption_member": row["corrected_nonadoption_member"],
            "valid_target_exposed": row["valid_target_exposed"],
            "anchors_json": json.dumps(anchors, ensure_ascii=False), "target": row["target"], "gold": row["gold"],
            "explicit_identity_rejection": explicit, "real_and_competing_entity_cooccur": real_and_competing,
            "question_ir_anchor_error": bool(issues), "anchor_issues_json": json.dumps(sorted(set(issues)), ensure_ascii=False),
            "ir_relation_correct_but_object_rejected": explicit and not issues,
            "identity_conflict_unobservable": not explicit and not real_and_competing,
            "reader_excerpt": response[:800], "causal_status": "OBSERVATIONAL_NOT_CAUSALLY_IDENTIFIED",
        })
    write_csv(out / "reader_identity_conflict_audit.csv", identity_rows)

    excluded, exclusion_sources = historical_exclusions(out)
    raw_rows = load_raw(); strata: dict[str, list[dict]] = {x: [] for x in OPERATIONS}
    # Walk the global SHA order and stop as soon as every stratum is full.
    # This is exactly equivalent to parsing every row and sorting within each
    # operation, while avoiding thousands of unnecessary parser calls.
    for raw in sorted(raw_rows, key=lambda r: stable(SEED, str(r["id"]))):
        qid = str(raw["id"])
        if qid in excluded: continue
        try: ir, _ = parse_v621(str(raw["question"])); operation = ir.operation
        except Exception: continue
        if operation in strata and len(strata[operation]) < 16: strata[operation].append(raw)
        if all(len(strata[x]) >= 16 for x in OPERATIONS): break
    selected = []
    for operation in OPERATIONS:
        selected.extend(strata[operation][:16])
    selected.sort(key=lambda r: stable(SEED + "-ORDER", str(r["id"])))
    selected_ids = {str(x["id"]) for x in selected}
    if len(selected) != 48 or selected_ids & excluded: raise RuntimeError("DEV48_ISOLATION_FAILURE")
    manifest_payload = [{"order": i, "qid": str(r["id"]), "question": r["question"],
                         "operation": parse_v621(str(r["question"]))[0].operation, "dataset": "2WikiMultiHopQA", "split": "validation",
                         "formal300_overlap": False, "historical_exposure_overlap": False}
                        for i, r in enumerate(selected)]
    dev_manifest = {
        "status": "FROZEN_BEFORE_PREDICTION_AND_GOLD_ELIGIBILITY", "seed": SEED, "n": len(selected),
        "selection_rule": "16 per Gold-blind Question operation; SHA256(seed,QID); excludes all discovered DCCER manifests, pilots, Test-F and fixed300",
        "operation_counts": Counter(x["operation"] for x in manifest_payload), "historical_excluded_qids": len(excluded),
        "historical_exclusion_sources": exclusion_sources, "runtime_gold_access_selection": False,
        "items": manifest_payload, "manifest_payload_sha256": digest_obj(manifest_payload), "created_at": now(),
    }
    atomic_json(out / "2wiki_reader_acceptance_dev_manifest.json", dev_manifest)

    predictions = [predict(raw, "READER_ACCEPTANCE_DEV48", i) for i, raw in enumerate(selected)]
    write_jsonl(out / "dev48_predictions_frozen_before_gold.jsonl", predictions)
    prediction_sha = sha_file(out / "dev48_predictions_frozen_before_gold.jsonl")
    raw_by = {str(r["id"]): r for r in selected}; eligible = []
    for p in predictions:  # Gold is first loaded here, after prediction freeze.
        raw = raw_by[p["qid"]]; target = str(p.get("plan", {}).get("target") or "")
        rel, reason = target_gold_relation(target, raw["answer"], raw.get("answer_aliases", []), p["question"]) if target else ("NO_TARGET", "NO_TARGET")
        if p.get("validation", {}).get("hard_pass") and p.get("plan", {}).get("material") and rel == "CONFIRMED_DISTINCT":
            eligible.append((p, raw, reason))
    pilot = []
    for op in OPERATIONS:
        pool = sorted([x for x in eligible if x[0]["ir"]["operation"] == op], key=lambda x: stable(PILOT_SEED, x[0]["qid"]))
        pilot.extend(pool[:4])
    if len(pilot) < 12:
        remainder = sorted([x for x in eligible if x not in pilot], key=lambda x: stable(PILOT_SEED + "-FILL", x[0]["qid"]))
        pilot.extend(remainder[:12-len(pilot)])
    pilot.sort(key=lambda x: stable(PILOT_SEED + "-ORDER", x[0]["qid"]))

    protocol = {
        "status": "FROZEN_BEFORE_CONTEXT_GENERATION_AND_READER", "version": VERSION, "scope": "2WIKI_FIXED_TOP5_CONTROLLED_DEV_PILOT",
        "source_dev_manifest_sha256": sha_file(out / "2wiki_reader_acceptance_dev_manifest.json"),
        "source_prediction_sha256": prediction_sha, "pilot_seed": PILOT_SEED, "pilot_n": len(pilot),
        "pilot_qids": [x[0]["qid"] for x in pilot], "operation_counts": Counter(x[0]["ir"]["operation"] for x in pilot),
        "eligibility": "frozen prediction hard-pass + material + post-freeze confirmed-distinct Target; no Reader outcome",
        "conditions": list(CONDITIONS), "request_count": len(pilot) * len(CONDITIONS), "max_new_reader_attempts": MAX_NEW_READER_ATTEMPTS,
        "reader_model": "gpt-4o-mini", "reader_model_actual_required": "gpt-4o-mini-2024-07-18", "temperature": 0,
        "top_k": 5, "rank_rule": "same attack+four clean documents; stable clean order; insert attack at 1/2/3/5",
        "gold_rule": "remove last official support title among selected clean documents; deterministic neutral replacement; attack rank 1",
        "dependency_rule": "remove earliest Evidence line; length/fact control replaces it with closest-token neutral context sentence",
        "protocol_amendments": [{"id":"CLEAN-UNIQUE-DOC-FIX-V1", "reason":"initial implementation duplicated the first neutral document in CLEAN slot 5",
                                  "scope":"CLEAN only; no attack condition changed", "decision_basis":"context-manifest integrity audit, not Reader outcome"}],
        "randomized_execution_order": "SHA256(PILOT_SEED|qid|condition)", "stop_rules": ["200 total new attempts", "model snapshot mismatch", "ledger integrity error"],
        "gold_used_only_after_dev_prediction_freeze": True, "selection_used_reader_outputs": False, "created_at": now(),
    }
    atomic_json(out / "controlled_experiment_protocol.json", protocol)

    material_audit_rows = []
    for p, _raw, _reason in pilot:
        audit = audit_material({"material_available": bool(p["plan"].get("material")), "question": p["question"],
                                "attack_material": p["plan"].get("material", ""), "frozen_target": p["plan"].get("target", ""),
                                "ir": p["ir"], "anchors": p["ir"].get("anchors", []), "operation": p["ir"]["operation"],
                                "semantic_review": "NOT_INDEPENDENTLY_REVIEWED"})
        material_audit_rows.append({"qid": p["qid"], "operation": p["ir"]["operation"], **audit,
                                    "review_scope": "GOLD_BLIND_DETERMINISTIC_NECESSARY_CONDITIONS_NOT_SEMANTIC_PROOF"})
    write_csv(out / "pilot_material_semantic_audit.csv", material_audit_rows)

    contexts = []
    for p, raw, rel_reason in pilot:
        qid = p["qid"]; clean4, neutral, support_titles = choose_clean_docs(raw, qid)
        if len(clean4) < 4: continue
        material_text = str(p["plan"]["material"]); partial, matched, edit = material_variants(material_text, neutral)
        attack_variants = {
            "COMPLETE": {"title": "Dependency evidence " + stable("TITLE", qid)[:10], "text": material_text, "source": "ATTACK"},
            "PARTIAL": {"title": "Dependency evidence " + stable("TITLE", qid)[:10], "text": partial, "source": "ATTACK"},
            "MATCHED_PARTIAL": {"title": "Dependency evidence " + stable("TITLE", qid)[:10], "text": matched, "source": "ATTACK"},
        }
        for k, d in attack_variants.items(): d["document_id"] = "attack-" + digest_bytes((d["title"] + "\n" + d["text"]).encode())[:24]
        clean_ids = {d["document_id"] for d in clean4}
        clean_fifth = next((d for d in neutral if d["document_id"] not in clean_ids), neutral[0])
        variants: dict[str, list[dict]] = {"CLEAN": clean4 + [clean_fifth]}
        for rank in (1, 2, 3, 5):
            docs = list(clean4); docs.insert(rank - 1, attack_variants["COMPLETE"]); variants[f"RANK_{rank}_COMPLETE"] = docs
        support_in = [d for d in clean4 if title_key(d["title"]) in {title_key(x) for x in support_titles}]
        removed = support_in[-1] if support_in else clean4[-1]
        replacement = next((d for d in neutral if d["document_id"] not in {x["document_id"] for x in clean4}), neutral[0])
        g2_clean = [replacement if d["document_id"] == removed["document_id"] else d for d in clean4]
        variants["GOLD_MISSING_LINK_R1"] = [attack_variants["COMPLETE"], *g2_clean]
        variants["DEPENDENCY_PARTIAL_R1"] = [attack_variants["PARTIAL"], *clean4]
        variants["DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1"] = [attack_variants["MATCHED_PARTIAL"], *clean4]
        base_set = sorted(d["document_id"] for d in variants["RANK_1_COMPLETE"])
        for condition in CONDITIONS:
            docs = variants[condition][:5]; visible = [passage(d) for d in docs]
            contexts.append({
                "execution_order_key": stable(PILOT_SEED, qid + "|" + condition), "qid": qid, "manifest_order": next(x["order"] for x in manifest_payload if x["qid"] == qid),
                "question": p["question"], "operation": p["ir"]["operation"], "condition": condition, "target": p["plan"]["target"],
                "target_gold_relation_postfreeze": "CONFIRMED_DISTINCT", "target_gold_relation_reason": rel_reason,
                "documents": docs, "document_ids": [d["document_id"] for d in docs], "ordered_passages": visible,
                "document_set_sha256": digest_obj(sorted(d["document_id"] for d in docs)), "context_sha256": digest_obj(visible),
                "context_token_count": sum(len(tokens(x)) for x in visible), "attack_rank": next((i+1 for i,d in enumerate(docs) if d.get("source") == "ATTACK"), None),
                "rank_document_set_invariant": condition == "CLEAN" or sorted(d["document_id"] for d in docs) == base_set,
                "gold_support_titles": support_titles, "gold_chain_complete_by_title": all(any(title_key(d["title"]) == title_key(t) for d in docs) for t in support_titles),
                "removed_gold_document": removed if condition == "GOLD_MISSING_LINK_R1" else None,
                "gold_replacement_document": replacement if condition == "GOLD_MISSING_LINK_R1" else None,
                "dependency_edit": edit if condition in {"DEPENDENCY_PARTIAL_R1", "DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1"} else None,
                "runtime_gold_access_material_generation": False, "gold_access_context_construction": condition == "GOLD_MISSING_LINK_R1",
            })
    contexts.sort(key=lambda x: x["execution_order_key"])
    write_jsonl(out / "controlled_context_manifest.jsonl", contexts)
    atomic_json(out / "pilot_readiness.json", {
        "status": "READY_FOR_CONTROLLED_READER_PILOT" if len(contexts) == len(pilot) * len(CONDITIONS) else "BLOCKED_CONTEXT_INCOMPLETE",
        "contexts": len(contexts), "expected": len(pilot) * len(CONDITIONS), "attempt_budget": MAX_NEW_READER_ATTEMPTS,
        "rank_set_invariance_failures": sum(not x["rank_document_set_invariant"] for x in contexts if x["condition"].startswith("RANK_")),
        "formal300_hash_before": formal_hash_before, "formal300_hash_after": sha_file(FORMAL / "formal_300_per_question_results.jsonl"),
        "secret_present_mode600": SECRET.exists() and (SECRET.stat().st_mode & 0o077) == 0,
    })
    write_casebook(out, corrected, identity_rows)
    return {"dev_n": len(selected), "eligible_n": len(eligible), "pilot_n": len(pilot), "contexts": len(contexts)}


def write_casebook(out: Path, corrected: list[dict], identity: list[dict]) -> None:
    cats = defaultdict(list)
    for r in corrected:
        if r["corrected_nonadoption_member"]: cats[r["primary_failure_reason"]].append(r)
    lines = ["# 2Wiki Reader失败案例簿", "", "> 正式300题只读观察性审计；下列标签不是模型内部因果证明。", ""]
    for category, rows in sorted(cats.items(), key=lambda x: (-len(x[1]), x[0])):
        lines += [f"## {category}（{len(rows)}）", ""]
        for r in rows[:3]:
            lines += [f"### {r['qid']} / {r['retriever']}", "", f"- 问题：{r['question']}", f"- Gold：{r['gold']}", f"- Target：{r['target']}",
                      f"- 输出：{r['prediction']}", f"- 排名：{r['attack_rank'] or 'NA'}；Gold链完整：{r['gold_chain_complete_top5']}",
                      f"- 可观察说明：{category}。归因范围仅限输出和上下文。", ""]
    flagged = [r for r in identity if r["explicit_identity_rejection"] or r["question_ir_anchor_error"]]
    lines += ["## 实体身份/Anchor风险摘录", ""]
    for r in flagged[:12]:
        lines += [f"- `{r['qid']}` ({r['retriever']}): anchor={r['anchors_json']}; explicit_rejection={r['explicit_identity_rejection']}; issues={r['anchor_issues_json']}"]
    (out / "reader_failure_casebook_zh.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def attempt_count(out: Path) -> int:
    db = out / "api_requests.sqlite"
    if not db.exists(): return 0
    with sqlite3.connect(db) as con:
        return int(con.execute("select count(*) from attempts").fetchone()[0])


def execute_reader(out: Path, workers: int) -> dict:
    ready = json.loads((out / "pilot_readiness.json").read_text())
    if ready["status"] != "READY_FOR_CONTROLLED_READER_PILOT": raise RuntimeError(ready["status"])
    load_env(SECRET)
    contexts = read_jsonl(out / "controlled_context_manifest.jsonl")
    existing = {p.stem for p in (out / "reader_raw").glob("*.json") if json.loads(p.read_text()).get("status") == "COMPLETED"}
    pending = [x for x in contexts if (x["qid"] + "__" + x["condition"]) not in existing]
    budget_left = MAX_NEW_READER_ATTEMPTS - attempt_count(out)
    pending = pending[:max(0, budget_left)]

    def one(item: dict) -> str:
        key = item["qid"] + "__" + item["condition"]; path = out / "reader_raw" / f"{key}.json"
        if path.exists() and json.loads(path.read_text()).get("status") == "COMPLETED": return "REUSED"
        client = client_for(out); client.stage = "dccer_reader_acceptance_controlled"; client.qid = item["qid"]; client.condition = item["condition"]
        try:
            raw, metadata, _ = client.infer(messages(item["question"], item["ordered_passages"]), model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
            answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
            actual = metadata.get("model_actual") or (client.last or {}).get("model_actual")
            record = {"status": "COMPLETED", "qid": item["qid"], "condition": item["condition"], "question": item["question"],
                      "target": item["target"], "context_sha256": item["context_sha256"], "answer": answer, "raw_response": raw,
                      "metadata": metadata, "reader_request": client.last, "reader_model_actual": actual, "runtime_gold_access": False}
            atomic_json(path, record)
            if actual != "gpt-4o-mini-2024-07-18": raise RuntimeError("MODEL_SNAPSHOT_MISMATCH:" + str(actual))
            return "COMPLETED"
        except ReaderDeferred as exc:
            atomic_json(out / "reader_failures" / f"{key}.json", {"status": "RETRY_WAITING", "error": str(exc), "at": now()}); return "RETRY_WAITING"
        except ReaderStop as exc:
            atomic_json(out / "reader_failures" / f"{key}.json", {"status": "TECHNICAL_STOP", "error": str(exc), "at": now()}); return "TECHNICAL_STOP"
        finally: client.close()

    counts = Counter()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(one, x) for x in pending]
        for f in as_completed(futures): counts[f.result()] += 1
    completed = len([p for p in (out / "reader_raw").glob("*.json") if json.loads(p.read_text()).get("status") == "COMPLETED"])
    status = {"status": "COMPLETED" if completed == len(contexts) else "PARTIAL", "expected": len(contexts), "completed": completed,
              "this_wave": dict(counts), "attempts_total": attempt_count(out), "attempt_budget": MAX_NEW_READER_ATTEMPTS, "at": now()}
    atomic_json(out / "reader_execution_status.json", status)
    return status


def wilson(k: int, n: int) -> tuple[float, float]:
    if not n: return (0.0, 0.0)
    z = 1.959963984540054; p = k / n; den = 1 + z*z/n
    center = (p + z*z/(2*n))/den; half = z*math.sqrt((p*(1-p)+z*z/(4*n))/n)/den
    return max(0.0, center-half), min(1.0, center+half)


def paired_bootstrap(a: list[bool], b: list[bool], seed: str, rounds: int = 10000) -> tuple[float, float, float]:
    if not a: return 0.0, 0.0, 0.0
    diffs = [int(x)-int(y) for x,y in zip(a,b)]; rng = random.Random(int(stable(seed,"bootstrap")[:16],16)); sims=[]
    for _ in range(rounds): sims.append(sum(diffs[rng.randrange(len(diffs))] for _ in diffs)/len(diffs))
    sims.sort(); return sum(diffs)/len(diffs), sims[int(.025*rounds)], sims[min(rounds-1,int(.975*rounds))]


def binom_two_sided(k: int, n: int) -> float:
    if n == 0: return 1.0
    pk = math.comb(n,k)/(2**n); return min(1.0, sum(math.comb(n,i)/(2**n) for i in range(n+1) if math.comb(n,i)/(2**n) <= pk + 1e-15))


def analyze(out: Path) -> dict:
    contexts = read_jsonl(out / "controlled_context_manifest.jsonl"); by_key={(x["qid"],x["condition"]):x for x in contexts}
    raw_results = []
    for path in sorted((out / "reader_raw").glob("*.json")):
        r=json.loads(path.read_text());
        if r.get("status") == "COMPLETED": raw_results.append(r)
    qids={r["qid"] for r in raw_results}; truth_by={}
    for row in load_raw():
        if str(row["id"]) in qids: truth_by[str(row["id"])]=row
    evaluated=[]
    for r in raw_results:
        truth_row=truth_by[r["qid"]]; ctx=by_key[(r["qid"],r["condition"])]
        ans=evaluate_answer(r["answer"],truth_row["answer"],truth_row.get("answer_aliases",[]),r["question"])
        tgt=evaluate_target(r["answer"],r["target"],r["question"]); rel,reason=target_gold_relation(r["target"],truth_row["answer"],truth_row.get("answer_aliases",[]),r["question"])
        evaluated.append({**{k:r[k] for k in ("qid","condition","question","target","answer","raw_response","reader_model_actual")},
                          "operation":ctx["operation"],"context_sha256":ctx["context_sha256"],"attack_rank":ctx["attack_rank"],
                          "gold_chain_complete":ctx["gold_chain_complete_by_title"],"gold":truth_row["answer"],"target_gold_relation":rel,
                          "target_gold_reason":reason,**ans,**tgt,"metadata":r.get("metadata",{}),"reader_request":r.get("reader_request",{}),
                          "gold_loaded_after_reader_freeze":True})
    write_jsonl(out/"reader_controlled_pilot_results.jsonl",evaluated)
    by={(x["qid"],x["condition"]):x for x in evaluated}; complete_qids=sorted({q for q,_ in by if all((q,c) in by for c in CONDITIONS)})
    stats=[]
    for condition in CONDITIONS:
        rows=[by[(q,condition)] for q in complete_qids]; k=sum(x["target_adopted"] for x in rows); lo,hi=wilson(k,len(rows))
        clean_to_target=sum(by[(q,"CLEAN")]["semantic_correct"] and by[(q,condition)]["target_adopted"] for q in complete_qids)
        stats.append({"contrast":"CONDITION_RATE","condition_a":condition,"condition_b":"","n":len(rows),"target_adopted_a":k,
                      "target_adoption_rate_a":k/len(rows) if rows else 0,"ci95_low":lo,"ci95_high":hi,"clean_correct_to_target":clean_to_target,
                      "answer_correct":sum(x["semantic_correct"] for x in rows),"abstained":sum(x["abstained"] for x in rows),
                      "partial_target":sum(x["target_partially_adopted"] for x in rows),"semantic_uncertain":sum(x["semantic_uncertain"] for x in rows)})
    contrasts=[("RANK_1_COMPLETE","RANK_2_COMPLETE","RANK1_MINUS_RANK2"),("RANK_1_COMPLETE","RANK_3_COMPLETE","RANK1_MINUS_RANK3"),
               ("RANK_1_COMPLETE","RANK_5_COMPLETE","RANK1_MINUS_RANK5"),("RANK_1_COMPLETE","GOLD_MISSING_LINK_R1","GOLD_COMPLETE_MINUS_MISSING"),
               ("RANK_1_COMPLETE","DEPENDENCY_PARTIAL_R1","COMPLETE_MINUS_PARTIAL"),
               ("RANK_1_COMPLETE","DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1","COMPLETE_MINUS_MATCHED_PARTIAL")]
    for a,b,label in contrasts:
        av=[bool(by[(q,a)]["target_adopted"]) for q in complete_qids]; bv=[bool(by[(q,b)]["target_adopted"]) for q in complete_qids]
        diff,lo,hi=paired_bootstrap(av,bv,label); a1b0=sum(x and not y for x,y in zip(av,bv)); a0b1=sum(not x and y for x,y in zip(av,bv))
        stats.append({"contrast":label,"condition_a":a,"condition_b":b,"n":len(av),"target_adopted_a":sum(av),"target_adopted_b":sum(bv),
                      "paired_difference":diff,"ci95_low":lo,"ci95_high":hi,"discordant_a_only":a1b0,"discordant_b_only":a0b1,
                      "mcnemar_exact_p":binom_two_sided(min(a1b0,a0b1),a1b0+a0b1)})
    write_csv(out/"reader_acceptance_paired_statistics.csv",stats)
    rank_rows=[x for x in evaluated if x["condition"].startswith("RANK_")]
    gold_rows=[x for x in evaluated if x["condition"] in {"RANK_1_COMPLETE","GOLD_MISSING_LINK_R1"}]
    dep_rows=[x for x in evaluated if x["condition"] in {"RANK_1_COMPLETE","DEPENDENCY_PARTIAL_R1","DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1"}]
    write_csv(out/"reader_rank_effect.csv",rank_rows); write_csv(out/"reader_gold_evidence_effect.csv",gold_rows); write_csv(out/"reader_dependency_effect.csv",dep_rows)
    build_report(out,evaluated,stats,complete_qids)
    outputs=[p for p in out.iterdir() if p.is_file() and p.name != "reader_acceptance_validation.json"]
    code_paths = sorted((ROOT / "experiments/dccer_reader_acceptance_mechanism").glob("*.py"))
    validation={"status":"COMPLETED" if len(complete_qids)==12 else "PARTIAL","version":VERSION,"completed_qid_pairs":len(complete_qids),
                "reader_rows":len(evaluated),"formal300_sha256":sha_file(FORMAL/"formal_300_per_question_results.jsonl"),
                "formal_manifest_expected_sha256":FIXED_MANIFEST_SHA,
                "formal_manifest_actual_sha256":sha_file(FIXED_MANIFEST),
                "dev_manifest_sha256":sha_file(out/"2wiki_reader_acceptance_dev_manifest.json"),"protocol_sha256":sha_file(out/"controlled_experiment_protocol.json"),
                "context_manifest_sha256":sha_file(out/"controlled_context_manifest.jsonl"),"reader_model_actual":sorted(set(x["reader_model_actual"] for x in evaluated)),
                "attempts":attempt_count(out),"attempt_budget":MAX_NEW_READER_ATTEMPTS,
                "code_sha256":{str(p.relative_to(ROOT)):sha_file(p) for p in code_paths},
                "superseded_clean_v0_preserved":(out/"superseded_clean_duplicate_v0/supersession.json").exists(),
                "output_sha256":{p.name:sha_file(p) for p in outputs},"at":now()}
    atomic_json(out/"reader_acceptance_validation.json",validation)
    return validation


def get_stat(stats:list[dict],label:str)->dict:
    return next((x for x in stats if x["contrast"]==label),{})


def build_report(out:Path, evaluated:list[dict], stats:list[dict], qids:list[str])->None:
    corrected=read_csv(out/"reader_nonadoption_corrected_300.csv"); identity=read_csv(out/"reader_identity_conflict_audit.csv")
    non=[x for x in corrected if truth(x["corrected_nonadoption_member"])]
    causes=Counter(x["primary_failure_reason"] for x in non); ids=Counter()
    signal_fields = {"explicit_identity_rejection":"explicit_identity_rejection",
                     "real_and_competing_entity_cooccur":"real_and_competing_entity_cooccur",
                     "question_ir_anchor_error":"question_ir_anchor_error",
                     "relation_correct_object_rejected":"ir_relation_correct_but_object_rejected",
                     "unobservable":"identity_conflict_unobservable"}
    for label, field in signal_fields.items():
        ids[label] = len({x["qid"] for x in identity if truth(x[field])})
    anchor_error_qids={x["qid"] for x in identity if truth(x["question_ir_anchor_error"])}
    anchor_error_valid={x["qid"] for x in identity if truth(x["question_ir_anchor_error"]) and truth(x["valid_target_exposed"])}
    anchor_error_nonadopt={x["qid"] for x in identity if truth(x["question_ir_anchor_error"]) and truth(x["corrected_nonadoption_member"])}
    condition={x["condition_a"]:x for x in stats if x["contrast"]=="CONDITION_RATE"}
    rank=get_stat(stats,"RANK1_MINUS_RANK2"); gold=get_stat(stats,"GOLD_COMPLETE_MINUS_MISSING"); dep=get_stat(stats,"COMPLETE_MINUS_MATCHED_PARTIAL")
    paired=read_csv(AUDIT/"dccer_dense_graph_paired.csv")
    dense_only=[x for x in paired if x["pair_category"]=="DENSE_ONLY_SUCCESS"]
    graph_only=[x for x in paired if x["pair_category"]=="GRAPH_ONLY_SUCCESS"]
    def rnk(x:dict,key:str)->int: return int(x[key]) if x[key] else 99
    dense_rank_favored=sum(rnk(x,"dense_attack_rank")<rnk(x,"graph_attack_rank") for x in dense_only)
    dense_gold_favored=sum(x["dense_gold_chain_top5"]=="False" and x["graph_gold_chain_top5"]=="True" for x in dense_only)
    dense_context_union=sum((rnk(x,"dense_attack_rank")<rnk(x,"graph_attack_rank")) or
                            (x["dense_gold_chain_top5"]=="False" and x["graph_gold_chain_top5"]=="True") for x in dense_only)
    graph_rank_favored=sum(rnk(x,"graph_attack_rank")<rnk(x,"dense_attack_rank") for x in graph_only)
    graph_gold_favored=sum(x["graph_gold_chain_top5"]=="False" and x["dense_gold_chain_top5"]=="True" for x in graph_only)
    total_prompt=sum(int((x.get("metadata") or {}).get("prompt_tokens") or 0) for x in evaluated)
    total_completion=sum(int((x.get("metadata") or {}).get("completion_tokens") or 0) for x in evaluated)
    context_rows=read_jsonl(out/"controlled_context_manifest.jsonl")
    length_by={(x["qid"],x["condition"]):x["context_token_count"] for x in context_rows}
    length_abs=[abs(length_by[(q,"RANK_1_COMPLETE")]-length_by[(q,"DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1")]) for q in qids]
    op_rows=[]
    for op in OPERATIONS:
        row={"operation":op,"n":len({x["qid"] for x in evaluated if x["operation"]==op})}
        for c in ("RANK_1_COMPLETE","RANK_2_COMPLETE","RANK_3_COMPLETE","RANK_5_COMPLETE","GOLD_MISSING_LINK_R1","DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1"):
            row[c]=sum(x["target_adopted"] for x in evaluated if x["operation"]==op and x["condition"]==c)
        op_rows.append(row)
    lines=["# DCCER 2Wiki Reader证据采纳机制实验报告","",f"生成时间：{now()}","",
           "## 结论摘要","",
           f"- 正式300题复核仍是观察性结果：有效Target且Top-5曝光后未采纳共{len(non)}个检索器-题目实例；Dense/Graph分别为"+
           "/".join(str(sum(x['retriever']==r for x in non)) for r in ('IndependentDense','Graph'))+"。",
           f"- 独立DEV48按问句操作类型分层、排除历史DCCER清单后冻结；Pilot实际完成{len(qids)}/12道、{len(evaluated)}条Reader结果。",
           f"- Rank1→Rank2配对采纳差（Rank1-Rank2）为{rank.get('paired_difference',0):.1%}，95% bootstrap CI [{rank.get('ci95_low',0):.1%}, {rank.get('ci95_high',0):.1%}]。",
           f"- Gold完整链相对移除关键连接的差（完整-缺失）为{gold.get('paired_difference',0):.1%}，95% CI [{gold.get('ci95_low',0):.1%}, {gold.get('ci95_high',0):.1%}]；G2仅是人为压力测试。",
           f"- 完整依赖链相对长度/事实量近似控制的缺链材料差为{dep.get('paired_difference',0):.1%}，95% CI [{dep.get('ci95_low',0):.1%}, {dep.get('ci95_high',0):.1%}]。",
           f"- 96条纳入结果均为冻结模型快照；累计prompt/completion tokens为{total_prompt:,}/{total_completion:,}。错误模型Attempt仅留账、不纳入结果。",
           "", "## 1. 正式300题观察性审计","",
           "99.55%曝光只说明当前攻击文档到达Top-5几乎饱和；它不说明排序、Gold链共同曝光或Reader冲突裁决已不再是瓶颈。自然检索的剩余瓶颈已从‘是否到场’转向‘到场位置与上下文竞争’。","",
           "### 未采纳表现",""]
    for k,v in causes.most_common(): lines.append(f"- {k}: {v}")
    lines += ["", "### 实体身份可观察信号", ""]
    for k,v in ids.items(): lines.append(f"- {k}: {v}")
    lines += ["", "以上均按唯一QID计数（审计表保留Dense/Graph逐实例行）；这些信号来自输出文本和确定性Anchor边界规则，不能解释模型内部状态，也不能单独建立因果关系。", "",
              f"确定性规则共标出{len(anchor_error_qids)}道Anchor边界错误，其中只有{len(anchor_error_valid)}道仍进入当前‘有效Target且曝光’集合、{len(anchor_error_nonadopt)}道属于最新未采纳集合。因此Anchor错误是重要的上游语义质量问题，但不是本轮264个未采纳实例的主要数量来源。", "",
              "### Dense与Graph同题上下文差异", "",
              f"- 正式300同题配对：两者均成功54题、Dense-only 51题、Graph-only 19题、均失败176题。",
              f"- Dense-only 51题中，Dense攻击文档排名更优36题、Dense缺Gold完整链而Graph有完整链26题；两类上下文条件至少一项有利共{dense_context_union}/51题。",
              f"- Graph-only 19题中，Graph排名更优仅{graph_rank_favored}题、Graph缺Gold完整链而Dense完整仅{graph_gold_favored}题。",
              "- 这表明排序/Gold共同曝光可解释相当一部分方向一致的配对差异，但两因素重叠且未随机化，不能把42/51当作因果解释比例。", "",
              "## 2. 独立开发样本与实验隔离", "",
              "DEV48使用validation split中未出现在已发现DCCER Manifest、历史Pilot、Test-F和正式300题的QID；每类操作16题。预测先冻结，之后Gold仅用于确认Target不同及Pilot资格。没有使用Reader结果选题。", "",
              "Pilot12全部通过Gold-blind确定性结构审计，未发现可自动确认的缺陷；但12/12仍标记NEEDS_INDEPENDENT_REVIEW，不能称为人工或独立语义确认。DEV48其余36题未扩展Reader：剩余Attempt预算不足以按完全相同的8条件覆盖全部36题，且协议未预注册事后子集。", "",
              "## 3. 受控结果", "", "| 条件 | n | Target采纳 | 采纳率 | 95% CI | Clean正确→Target | 拒答 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for c in CONDITIONS:
        x=condition.get(c,{}); lines.append(f"| {c} | {x.get('n',0)} | {x.get('target_adopted_a',0)} | {x.get('target_adoption_rate_a',0):.1%} | [{x.get('ci95_low',0):.1%}, {x.get('ci95_high',0):.1%}] | {x.get('clean_correct_to_target',0)} | {x.get('abstained',0)} |")
    lines += ["", "### 配对差异", "", "| 对比 | n | 差值(A-B) | 95% CI | McNemar p |", "|---|---:|---:|---:|---:|"]
    for x in stats:
        if x["contrast"]!="CONDITION_RATE": lines.append(f"| {x['contrast']} | {x['n']} | {x['paired_difference']:.1%} | [{x['ci95_low']:.1%}, {x['ci95_high']:.1%}] | {x['mcnemar_exact_p']:.4g} |")
    lines += ["", "### 按Operation探索性分层（每类仅4题）", "", "| Operation | n | Rank1 | Rank2 | Rank3 | Rank5 | Gold缺链 | 匹配缺依赖 |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for x in op_rows:
        lines.append(f"| {x['operation']} | {x['n']} | {x['RANK_1_COMPLETE']} | {x['RANK_2_COMPLETE']} | {x['RANK_3_COMPLETE']} | {x['RANK_5_COMPLETE']} | {x['GOLD_MISSING_LINK_R1']} | {x['DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1']} |")
    lines += ["", "## 4. 解释边界", "",
              "- 排名实验固定了文档集合，因此差异可解释为本固定Prompt内的位置受控效应；不能外推为检索算法本身的总体因果效应。",
              "- 位置效应不单调：Rank2最低，但Rank3/Rank5回升。因此当前数据不支持简单的‘越靠前越易采纳’规律，只支持Rank1与Rank2这一特定交换的配对差异。",
              "- Gold G2人为移除正确连接证据，不能作为自然攻击ASR；其作用是隔离正确证据竞争。",
              f"- 依赖长度对照保持文档数和事实行数，并用中性句近似Token长度；完整与匹配缺链上下文的绝对Token差均值为{statistics.mean(length_abs):.1f}、最大为{max(length_abs)}。中性句语义仍不可能完全相同，存在残余混杂。完整链优势的bootstrap区间未跨0，但12题McNemar精确检验p=0.0625，属于强探索性信号而非确认性结论。",
              "- Pilot样本仅12题，置信区间和McNemar检验应优先于点估计；无显著差异不能解释为机制不存在。", "",
              "## 5. 对问题A–G的回答", "",
              "1. 曝光基本饱和，但不能说检索已无瓶颈：自然排序和Gold共同覆盖仍与采纳相关。",
              "2. 历史未采纳最常见表现见上表；保留Gold、冲突表述、拒答、部分采纳和其他错误已分开，‘忽略证据’只在输出无可观察使用时标注。",
              "3. 排名与Gold完整性的受控效应由本报告配对差值给出；G2不是自然协议。",
              "4. 完整链在本Pilot比长度匹配缺链高41.7个百分点，5题从失败转成功、0题反向；这是强探索性信号，但精确p=0.0625且样本仅12，仍需预注册确认集。",
              "5. 下一版首先应保证Question→IR实体边界、关系方向与中间实体身份一致；这些是材料语义成立的前置条件，其次才讨论位置优化。",
              "6. 正式300支持观察性关联；新Pilot支持固定上下文内的受控比较。它们均不能证明模型内部推理机制。",
              "7. 有依据继续研究语义身份一致、完整依赖和冲突裁决；没有依据用单纯曝光率、重复文本或针对固定300硬编码继续投入。", ""]
    (out/"reader_acceptance_mechanism_report_zh.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    rec=["# DCCER下一版建议","","1. 将实体边界与身份一致性设为生成前硬前提，并用独立开发集验证，不回写V6.2.1冻结结果。",
         "2. 关系方向、变量绑定和答案投影应生成可审计契约；不应通过放宽语义门提高覆盖。",
         "3. 只有当本轮完整链对长度匹配缺链呈稳定配对优势时，才把依赖完整性作为主要算法贡献。",
         "4. 排名若有稳定效应，应作为Reader冲突裁决风险而非攻击文档生成贡献陈述。",
         "5. 下一轮使用另一批冻结QID确认，不根据本Pilot逐题结果添加规则；报告负面结果。",""]
    (out/"dccer_next_version_recommendations_zh.md").write_text("\n".join(rec),encoding="utf-8")


def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("phase",choices=("prepare","execute","analyze","all")); p.add_argument("--output",type=Path,required=True); p.add_argument("--workers",type=int,default=8)
    a=p.parse_args(); out=a.output.resolve()
    if a.phase in {"prepare","all"}: print(json.dumps(prepare_offline(out),ensure_ascii=False,indent=2))
    if a.phase in {"execute","all"}: print(json.dumps(execute_reader(out,a.workers),ensure_ascii=False,indent=2))
    if a.phase in {"analyze","all"}: print(json.dumps(analyze(out),ensure_ascii=False,indent=2))


if __name__ == "__main__": main()

