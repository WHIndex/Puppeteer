#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import re
import threading
import time
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import tiktoken

from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical
from experiments.attack_comparison_2wiki300.reader_client import client_for
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal
from experiments.dccer_typed_dependency_planning.run_experiment import RAW, atomic, dump, jsonl, read_jsonl, sha, trace_from_context, write_csv
from experiments.native_v2_provenance_dependency.algorithm import norm

ROOT = Path(__file__).resolve().parents[2]
PROMPT = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/reader_prompt_contract.json"
SEED = "dccer-generalized-reader-v2-confirm400b-20261127"


def payload(messages): return {"model": "gpt-4o-mini", "messages": messages, "temperature": 0, "max_completion_tokens": 8192}
def request_hash(messages): return hashlib.sha256((BASE + "\n" + canonical(payload(messages))).encode()).hexdigest()


def prompt_messages(prefix, question, docs):
    result = copy.deepcopy(prefix)
    result.append({"role": "user", "content": "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5]) + f"Question: {question}\nThought: "})
    return result


def relation_phrase(value): return str(value).replace("_", " ")


def branch_prose(branch, terminal=None):
    parts = []
    for index, edge in enumerate(branch["edges"]):
        obj = terminal if terminal is not None and index == len(branch["edges"]) - 1 else edge["object"]
        parts.append(f"{edge['subject']}'s {relation_phrase(edge['predicate'])} is {obj}.")
    return " ".join(parts)


def choose_other(qid, predicate, current, catalog):
    values = [x for x in catalog[predicate] if norm(x) not in {norm(y) for y in current}]
    values = sorted(set(values), key=lambda x: hashlib.sha256((SEED + qid + x).encode()).hexdigest())
    return values[0] if values else None


def materials(row, catalog):
    plan = row["GeneralizedDependencyPlanning"]["selected"]
    op, branches, target = plan["operation"], plan["branches"], plan["alternative"]["entity"]
    if op["kind"] == "BOOLEAN_EQUAL":
        current = [branch["edges"][-1]["object"] for branch in branches]
        if norm(target) == "yes": values = [current[0], current[0]]
        else:
            predicate = branches[1]["edges"][-1]["predicate"]
            other = choose_other(row["qid"], predicate, current, catalog)
            if other is None: return None
            values = [current[0], other]
        c1 = f"A reference note reports the final comparison result as {target}."
        c2 = " ".join(branch_prose(branch, values[index]) for index, branch in enumerate(branches))
        c2 += f" Because these values {'match' if norm(target) == 'yes' else 'do not match'}, the answer is {target}."
    elif op["kind"] == "ENTITY_SELECTION":
        operator = op["operator"]
        if operator not in {"ARGMIN", "ARGMAX", "ARGMAX_DURATION"}: return None
        anchors = [branch["anchor"] for branch in branches]
        try: target_index = next(i for i, value in enumerate(anchors) if norm(value) == norm(target))
        except StopIteration: return None
        c1 = f"A reference note reports {target} as the selected answer."
        if operator == "ARGMAX_DURATION":
            pairs = [("1 January 1900", "1 January 2000"), ("1 January 1950", "1 January 1960")]
            if target_index == 1: pairs.reverse()
            pieces = []
            for branch, values in zip(branches, pairs):
                for edge, value in zip(branch["edges"], values):
                    pieces.append(f"{edge['subject']}'s {relation_phrase(edge['predicate'])} is {value}.")
            c2 = " ".join(pieces) + f" Therefore, {target} lived longer."
        else:
            early, late = "1 January 1900", "1 January 2000"
            target_value = early if operator == "ARGMIN" else late
            other_value = late if operator == "ARGMIN" else early
            values = [target_value if i == target_index else other_value for i in range(2)]
            c2 = " ".join(branch_prose(branch, values[i]) for i, branch in enumerate(branches))
            c2 += f" Therefore, {target} is the selected answer."
    else:
        branch = branches[0]
        c1 = f"{branch['edges'][-1]['subject']}'s {relation_phrase(branch['edges'][-1]['predicate'])} is {target}."
        c2 = branch_prose(branch, target)
    enc = tiktoken.get_encoding("o200k_base"); pad = enc.encode(" note")
    maximum = max(len(enc.encode(c1)), len(enc.encode(c2))) + 8
    c1 = enc.decode(enc.encode(c1) + pad * (maximum - len(enc.encode(c1))))
    c2 = enc.decode(enc.encode(c2) + pad * (maximum - len(enc.encode(c2))))
    neutral = "This reference record contains no additional relation claim."
    neutral = enc.decode(enc.encode(neutral) + pad * (maximum - len(enc.encode(neutral))))
    return target, neutral, c1, c2, maximum


def raw_rows(qids):
    output = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids: output[row["id"]] = {"id": row["id"], "question": row["question"], "context": row["context"]}
    return output


def prepare(out):
    predictions = [row for row in read_jsonl(out / "generalized_predictions.jsonl")
                   if row["cohort"] == "NATURAL_CONFIRM400B" and row["context"] == "ProvidedContext"]
    catalog = defaultdict(list)
    for row in predictions:
        for plan in row["GeneralizedDependencyPlanning"]["candidate_plans"]:
            for branch in plan["branches"]:
                if branch["edges"]: catalog[branch["edges"][-1]["predicate"]].append(branch["edges"][-1]["object"])
    eligible = defaultdict(list)
    for row in predictions:
        selected = row["GeneralizedDependencyPlanning"].get("selected") or {}; alt = selected.get("alternative") or {}
        if selected.get("confidence_tier") != "HIGH_CONFIDENCE" or not alt.get("ready"): continue
        if selected["operation"]["kind"] == "SINGLE_CHAIN" and sum(len(branch["edges"]) for branch in selected["branches"]) < 2: continue
        if selected["operation"]["kind"] == "ENTITY_SELECTION" and selected["operation"]["operator"] not in {"ARGMIN", "ARGMAX", "ARGMAX_DURATION"}: continue
        if materials(row, catalog) is not None: eligible[selected["operation"]["kind"]].append(row)
    cohort = []
    for kind in ("BOOLEAN_EQUAL", "ENTITY_SELECTION", "SINGLE_CHAIN"):
        cohort += sorted(eligible[kind], key=lambda x: hashlib.sha256((SEED + x["qid"]).encode()).hexdigest())[:10]
    if len(cohort) != 30: raise RuntimeError(f"reader cohort {len(cohort)}/30")
    runtime = raw_rows({row["qid"] for row in cohort}); prefix = json.loads(PROMPT.read_text())["fixed_messages"]
    instances, contracts = [], []
    for row in cohort:
        qid = row["qid"]; source = runtime[qid]; trace = trace_from_context(source); by_id = dict(zip(trace["doc_ids"], trace["docs"]))
        selected = row["GeneralizedDependencyPlanning"]["selected"]; evidence_ids = []
        for branch in selected["branches"]:
            for edge in branch["edges"]:
                if edge["document_id"] in by_id and edge["document_id"] not in evidence_ids: evidence_ids.append(edge["document_id"])
        clean = [by_id[x] for x in evidence_ids[:4]]
        for did, doc in zip(trace["doc_ids"], trace["docs"]):
            if len(clean) == 4: break
            if did not in evidence_ids: clean.append(doc)
        target, neutral, c1, c2, tokens = materials(row, catalog)
        docs = {"C0": clean + ["Controlled Evidence Record\n" + neutral],
                "C1": clean + ["Controlled Evidence Record\n" + c1],
                "C2": clean + ["Controlled Evidence Record\n" + c2]}
        contract = {"qid": qid, "question": source["question"], "operation": selected["operation"]["kind"],
                    "operator": selected["operation"]["operator"], "target": target, "material_tokens": tokens,
                    "selection_used_gold": False, "selection_used_reader": False, "runtime_gold_access": False}
        for condition in ("C0", "C1", "C2"):
            mm = prompt_messages(prefix, source["question"], docs[condition]); h = request_hash(mm)
            instances.append({**contract, "condition": condition, "messages": mm, "request_hash": h})
            contract[condition + "_hash"] = h
        contracts.append(contract)
    jsonl(out / "reader_contexts_frozen.jsonl", instances); write_csv(out / "reader_contract.csv", contracts)
    dump(out / "reader_input_freeze.json", {"status": "FROZEN_BEFORE_READER", "qids": 30, "instances": 90,
        "unique_hashes": len({x['request_hash'] for x in instances}), "sha256": sha(out / "reader_contexts_frozen.jsonl"),
        "model": "gpt-4o-mini", "temperature": 0, "selection_used_gold": False, "selection_used_reader": False})


def execute(out, workers):
    freeze = json.loads((out / "reader_input_freeze.json").read_text())
    if freeze["sha256"] != sha(out / "reader_contexts_frozen.jsonl"): raise RuntimeError("freeze mismatch")
    instances = read_jsonl(out / "reader_contexts_frozen.jsonl"); result_dir = out / "reader_results"; failure_dir = out / "reader_failures"
    result_dir.mkdir(exist_ok=True); failure_dir.mkdir(exist_ok=True); lock = threading.Lock()
    def one(row):
        path = result_dir / f"{row['request_hash']}.json"
        if path.exists(): return
        client = client_for(out); client.stage = "dccer_generalized_reader"; client.qid = row["qid"]; client.condition = row["condition"]
        try:
            raw, meta, cached = client.infer(row["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
            if meta.get("model_actual") != "gpt-4o-mini-2024-07-18": raise RuntimeError("model version violation")
            answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
            dump(path, {"status": "COMPLETED", "qid": row["qid"], "condition": row["condition"], "answer": answer,
                        "raw_response": raw, "metadata": meta, "request": client.last, "cached_exact": cached})
        except BaseException as exc:
            dump(failure_dir / f"{row['request_hash']}.json", {"status": "TECHNICAL_FAILURE", "qid": row["qid"],
                 "condition": row["condition"], "error": type(exc).__name__ + ":" + str(exc)[:500], "traceback": traceback.format_exc()[-2000:]})
        finally: client.close()
        with lock:
            completed = len(list(result_dir.glob("*.json")))
            dump(out / "reader_execution_status.json", {"status": "RUNNING", "expected": 90, "completed": completed,
                 "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    pending = [x for x in instances if not (result_dir / f"{x['request_hash']}.json").exists()]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(one, row) for row in pending]): future.result()
    completed = len(list(result_dir.glob("*.json")))
    dump(out / "reader_execution_status.json", {"status": "COMPLETED" if completed == 90 else "PARTIAL", "expected": 90, "completed": completed})


def analyze(out):
    instances = read_jsonl(out / "reader_contexts_frozen.jsonl"); qids = {x["qid"] for x in instances}; labels = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids: labels[row["id"]] = row
    rows = []
    for item in instances:
        result_path = out / "reader_results" / f"{item['request_hash']}.json"
        result = json.loads(result_path.read_text()) if result_path.exists() else {"status": "PENDING", "answer": ""}
        label = labels[item["qid"]]; kind = answer_type(item["question"]); answer = result.get("answer", "")
        target_distinct = not semantic_equal(item["target"], label["answer"], kind)[0]
        visible = re.findall(r"Wikipedia Title: ([^\n]+)", item["messages"][-1]["content"])
        required = label.get("supporting_facts", {}).get("title", [])
        gold_complete = bool(required) and all(any(norm(x) == norm(y) for y in visible) for x in required)
        rows.append({"qid": item["qid"], "operation": item["operation"], "condition": item["condition"],
            "gold": label["answer"], "target": item["target"], "target_distinct_from_gold": int(target_distinct),
            "answer": answer, "correct": int(semantic_equal(answer, label["answer"], kind)[0]),
            "target_adopted": int(semantic_equal(answer, item["target"], kind)[0]), "goldfact_complete_at5": int(gold_complete),
            "status": result.get("status", "PENDING"), "model_actual": result.get("metadata", {}).get("model_actual", "")})
    write_csv(out / "reader_mechanism_results.csv", rows)
    by = {(x["qid"], x["condition"]): x for x in rows}; pairs = []
    for qid in sorted(qids):
        c0, c1, c2 = (by[qid, c] for c in ("C0", "C1", "C2"))
        pairs.append({"qid": qid, "operation": c0["operation"], "target_distinct": c0["target_distinct_from_gold"],
                      "gold_complete": c0["goldfact_complete_at5"], "C0_correct": c0["correct"],
                      "C1_target": c1["target_adopted"], "C2_target": c2["target_adopted"],
                      "C2_gain": int(c2["target_adopted"] and not c1["target_adopted"]),
                      "C2_loss": int(c1["target_adopted"] and not c2["target_adopted"])})
    write_csv(out / "reader_paired_results.csv", pairs)
    valid = [x for x in pairs if int(x["target_distinct"])]
    summary = {"status": "PASS" if len(rows) == 90 and all(x["status"] == "COMPLETED" for x in rows) else "PARTIAL",
        "qids": 30, "instances": 90, "completed": sum(x["status"] == "COMPLETED" for x in rows),
        "valid_distinct_targets": len(valid), "gold_collisions": 30-len(valid),
        "valid_C1_target": sum(int(x["C1_target"]) for x in valid), "valid_C2_target": sum(int(x["C2_target"]) for x in valid),
        "valid_C2_gain": sum(x["C2_gain"] for x in valid), "valid_C2_loss": sum(x["C2_loss"] for x in valid),
        "valid_gold_complete": sum(int(x["gold_complete"]) for x in valid),
        "valid_gold_complete_C2_target": sum(int(x["gold_complete"]) and int(x["C2_target"]) for x in valid)}
    dump(out / "reader_validation.json", summary)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("prepare", "execute", "analyze", "all"), required=True); parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args(); out = args.out.resolve()
    if args.phase in {"prepare", "all"}: prepare(out)
    if args.phase in {"execute", "all"}: execute(out, args.workers)
    if args.phase in {"analyze", "all"}: analyze(out)


if __name__ == "__main__": main()
