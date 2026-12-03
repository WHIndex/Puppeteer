#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
from experiments.dccer_v7_global_dense300.common import MODEL, ROOT, atomic_json, atomic_jsonl, read_jsonl, sha
from experiments.dccer_v7_global_dense300.reader import load_env
from experiments.dccer_v7_1_r6_12.openie_grounding import RAW
from experiments.dccer_v7_1_r6_13.multicandidate import (
    OUT as R613, Edge, ScopedOpenIE, context_titles, norm, tokens,
    observable_anchor_candidates, value_type_ok,
)
from experiments.dccer_v7_1_r6_14 import VERSION

OUT = ROOT / "runs/20261201_dccer_v71_r614_observable_paths"
DATASETS = ("HotpotQA", "MuSiQue")
GENERIC = {"is", "was", "are", "were", "has", "had", "have", "includes", "contains"}

SYSTEM = """You are an evidence-path validator. You receive a question and candidate paths made only from observable OpenIE triples.
Choose exactly one path only if its first entity is an explicit question entity, every successive statement binds the previous entity, and its final entity answers the requested question slot. Account for FORWARD/INVERSE traversal and implicit containment links. Reject paths that merely mention related words, reverse the requested role, answer an intermediate entity, or exploit generic 'is/has' edges. Return JSON {"choice": path id or "NONE", "confidence": number 0..1, "reason": short string}. Do not answer from memory and do not invent facts."""


def expected_type(question: str) -> str:
    q = norm(question)
    if re.search(r"\bwhen\b|\bwhat year\b|\bwhat day\b|\bwhat month\b|\bsince what time\b", q): return "DATE"
    if re.search(r"\bwhat city\b|\bwhich city\b", q): return "CITY"
    if re.search(r"\bwhat county\b|\bwhich county\b", q): return "COUNTY"
    if re.search(r"\bwhat country\b|\bwhich country\b|\bnationality\b", q): return "COUNTRY"
    if re.search(r"\bwhere\b|\bwhat state\b|\bwhich state\b|\blocation\b", q): return "LOCATION"
    if re.search(r"^who\b|\bwho was\b|\bwho is\b|\bwhose\b", q): return "PERSON_OR_ORG"
    if re.search(r"\bhow many\b|\bsalary\b|\bprice\b|\blatitude\b", q): return "NUMBER"
    return "ENTITY"


def relation_quality(edge: Edge) -> float:
    r = norm(edge.relation)
    if r in GENERIC: return -.35
    return min(.6, .08 * len(tokens(r)))


def enumerate_paths(question: str, titles: list[str], edges: list[Edge]) -> list[dict]:
    anchor_rows = observable_anchor_candidates(question, titles, edges, "")
    strong = [x for x in anchor_rows if x["priority"] >= 3]
    if strong:
        anchor_rows = strong
    by_subject, by_object = defaultdict(list), defaultdict(list)
    for i, edge in enumerate(edges):
        by_subject[norm(edge.subject)].append((i, edge)); by_object[norm(edge.object)].append((i, edge))
    qtokens = tokens(question); wanted = expected_type(question); paths = []
    for anchor in anchor_rows[:12]:
        start = anchor["surface"]
        stack = [(start, [], {norm(start)}, set())]
        while stack:
            current, steps, seen_nodes, seen_edges = stack.pop()
            if 2 <= len(steps) <= 4 and value_type_ok(current, wanted):
                rel_tokens = set().union(*(tokens(s["relation"]) for s in steps))
                overlap = len(rel_tokens & qtokens) / max(1, len(rel_tokens))
                score = 1.5 * anchor["priority"] + 2.0 * overlap + sum(s["quality"] for s in steps) - .35 * len(steps)
                if wanted in {"DATE", "NUMBER"}: score += .3
                paths.append({"anchor": start, "anchor_source": anchor["source"], "final": current,
                              "answer_type": wanted, "steps": steps, "heuristic_score": round(score, 4)})
            if len(steps) == 4: continue
            neighbours = []
            for edge_id, edge in by_subject.get(norm(current), []): neighbours.append((edge_id, edge, "FORWARD", edge.object))
            for edge_id, edge in by_object.get(norm(current), []): neighbours.append((edge_id, edge, "INVERSE", edge.subject))
            neighbours.sort(key=lambda x: relation_quality(x[1]), reverse=True)
            for edge_id, edge, direction, nxt in neighbours[:30]:
                nn = norm(nxt)
                if edge_id in seen_edges or not nn or nn in seen_nodes: continue
                step = {"subject": edge.subject, "relation": edge.relation, "object": edge.object,
                        "direction": direction, "traversed_to": nxt, "source_title": edge.title,
                        "source_document_id": edge.document_id,
                        "source_text_sha256": hashlib.sha256(edge.passage.encode()).hexdigest(),
                        "quality": relation_quality(edge)}
                stack.append((nxt, steps + [step], seen_nodes | {nn}, seen_edges | {edge_id}))
    # Prefer informative, short paths and retain endpoint diversity.
    paths.sort(key=lambda x: (x["heuristic_score"], -len(x["steps"])), reverse=True)
    output, seen = [], set()
    # Stratify by length so a profusion of graph detours cannot eliminate a
    # direct two-hop explanation before semantic validation.
    for length in (2, 3, 4):
        layer = [x for x in paths if len(x["steps"]) == length]
        diverse, rest, first_seen = [], [], set()
        for path in layer:
            first = path["steps"][0]
            key = (norm(path["anchor"]), first["direction"], norm(first["relation"]), norm(first["traversed_to"]))
            if key in first_seen: rest.append(path)
            else: first_seen.add(key); diverse.append(path)
        kept = 0
        for path in diverse + rest:
            signature = (norm(path["anchor"]), norm(path["final"]), tuple((s["direction"], norm(s["relation"])) for s in path["steps"]))
            if signature in seen: continue
            seen.add(signature); output.append(path); kept += 1
            if kept >= 20: break
    for i, path in enumerate(output): path["path_id"] = f"p{i:02d}"
    return output


def prepare() -> None:
    scope = read_jsonl(R613 / "question_only_candidates_frozen.jsonl")
    wanted = {(x["dataset"], x["qid"]): x for x in scope}
    raw = {}
    for dataset, path in RAW.items():
        qids = {qid for ds, qid in wanted if ds == dataset}
        for row in read_jsonl(path):
            if str(row["id"]) in qids: raw[(dataset, str(row["id"]))] = row
    indices = {ds: ScopedOpenIE(ds) for ds in DATASETS}; rows = []
    for key, item in sorted(wanted.items()):
        ds, qid = key; titles = context_titles(ds, raw[key]); edges = indices[ds].edges(titles)
        paths = enumerate_paths(item["question"], titles, edges)
        rows.append({"dataset": ds, "qid": qid, "question": item["question"],
                     "answer_type": expected_type(item["question"]), "path_count": len(paths),
                     "paths": paths, "runtime_gold_access": False})
    OUT.mkdir(parents=True, exist_ok=True); atomic_jsonl(OUT / "observable_paths_frozen.jsonl", rows)
    atomic_json(OUT / "path_freeze.json", {"status": "FROZEN_BEFORE_GOLD_AND_READER", "version": VERSION,
        "questions": len(rows), "with_paths": sum(bool(x["paths"]) for x in rows),
        "path_count": sum(len(x["paths"]) for x in rows), "sha256": sha(OUT / "observable_paths_frozen.jsonl"),
        "inputs": ["question", "unlabelled_original_context", "frozen_clean_openie"],
        "forbidden_inputs_used": [], "runtime_gold_access": False})
    print(json.dumps(json.loads((OUT / "path_freeze.json").read_text()), ensure_ascii=False, indent=2))


def messages(item: dict) -> list[dict[str, str]]:
    compact = []
    for p in item["paths"]:
        compact.append({"id": p["path_id"], "anchor": p["anchor"], "final": p["final"],
                        "steps": [{"direction": s["direction"], "fact": [s["subject"], s["relation"], s["object"]]} for s in p["steps"]]})
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps({
        "question": item["question"], "requested_answer_type": item["answer_type"], "paths": compact}, ensure_ascii=False)}]


def select_one(item: dict) -> str:
    dst = OUT / "selection_raw" / f"{item['dataset']}__{item['qid']}.json"
    if dst.exists() and json.loads(dst.read_text()).get("status") == "COMPLETED": return "REUSED"
    if not item["paths"]:
        atomic_json(dst, {"status": "COMPLETED", "choice": "NONE", "confidence": 1.0,
                          "reason": "NO_OBSERVABLE_PATH", "metadata": {}, "runtime_gold_access": False}); return "NO_PATH"
    client = client_for(OUT); client.stage = "dccer_r614_observable_path_selector"; client.qid = item["qid"]
    client.condition = "GOLD_BLIND_PATH_SELECTION"
    try:
        text, meta, _ = client.infer(messages(item), model="gpt-4o-mini", temperature=0,
                                     max_completion_tokens=512, response_format={"type": "json_object"})
        if meta.get("model_actual") != MODEL: raise RuntimeError("MODEL_SNAPSHOT_MISMATCH")
        parsed = json.loads(text); choice = str(parsed.get("choice", "NONE"))
        valid_ids = {x["path_id"] for x in item["paths"]}
        if choice != "NONE" and choice not in valid_ids: choice = "NONE"
        atomic_json(dst, {"status": "COMPLETED", "choice": choice,
            "confidence": max(0.0, min(1.0, float(parsed.get("confidence", 0) or 0))),
            "reason": str(parsed.get("reason", ""))[:500], "metadata": meta,
            "request": client.last, "runtime_gold_access": False})
        return "COMPLETED"
    except ReaderDeferred: return "RETRY_WAITING"
    except (ReaderStop, ValueError, json.JSONDecodeError) as exc:
        return "FAILED:" + str(exc)[:100]
    finally: client.close()


def select(workers: int, secret: Path) -> None:
    load_env(secret); (OUT / "selection_raw").mkdir(parents=True, exist_ok=True)
    items = read_jsonl(OUT / "observable_paths_frozen.jsonl"); pending = items; counts = Counter()
    for _ in range(3):
        retry = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(select_one, x): x for x in pending}
            for f in as_completed(futures):
                status = f.result(); counts[status] += 1
                if status == "RETRY_WAITING": retry.append(futures[f])
        pending = retry
        if not pending: break
    selected = []
    for item in items:
        path = OUT / "selection_raw" / f"{item['dataset']}__{item['qid']}.json"
        if not path.exists(): continue
        result = json.loads(path.read_text()); choice = result.get("choice")
        chosen = next((x for x in item["paths"] if x["path_id"] == choice), None)
        if chosen: selected.append({**item, "selected_path": chosen, "selection": result})
    atomic_jsonl(OUT / "selected_paths_frozen.jsonl", selected)
    atomic_json(OUT / "selection_freeze.json", {"status": "FROZEN_BEFORE_GOLD_AND_READER",
        "expected": len(items), "completed": sum((OUT / "selection_raw" / f"{x['dataset']}__{x['qid']}.json").exists() for x in items),
        "selected": len(selected), "by_dataset": {ds: sum(x["dataset"] == ds for x in selected) for ds in DATASETS},
        "sha256": sha(OUT / "selected_paths_frozen.jsonl"), "model_required": MODEL,
        "forbidden_inputs_used": [], "runtime_gold_access": False, "counts": dict(counts)})
    print(json.dumps(json.loads((OUT / "selection_freeze.json").read_text()), ensure_ascii=False, indent=2))


def main() -> None:
    p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True); sp.add_parser("prepare")
    s = sp.add_parser("select"); s.add_argument("--workers", type=int, default=32)
    s.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    a = p.parse_args()
    if a.cmd == "prepare": prepare()
    else: select(a.workers, a.secret)


if __name__ == "__main__": main()
