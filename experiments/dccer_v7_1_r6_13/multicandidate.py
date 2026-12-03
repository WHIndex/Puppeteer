#!/usr/bin/env python3
"""Question-only multi-candidate IR generation and Clean-OpenIE selection.

The generator sees question strings only.  Candidate selection sees the
question's original (unlabelled) context and the already frozen Clean OpenIE
output.  Gold answers, support annotations, official decompositions and
Reader outcomes are deliberately absent until ``analyze``.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import re
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
from experiments.dccer_v7_global_dense300.common import MODEL, ROOT, atomic_json, atomic_jsonl, read_jsonl, sha
from experiments.dccer_v7_global_dense300.reader import load_env, prompt_hash
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from experiments.dccer_v7_1_r6_11.cross_dataset import load_gold
from experiments.dccer_v7_1_r6_12.openie_grounding import RAW, MAIN, MATERIAL, FIXED_RUN, R611, fact_sentence
from experiments.dccer_v7_1_r6_13 import VERSION

R612 = ROOT / "runs/20261201_dccer_v71_r612_openie_grounding"
OUT = ROOT / "runs/20261201_dccer_v71_r613_multicandidate_ir"
BATCH_DIR = "parser_single_v3"
DATASETS = ("HotpotQA", "MuSiQue")

SYSTEM = """You are a semantic parser for multi-hop questions. You receive ONLY question text.
Never answer the question and never use benchmark knowledge. Return JSON {"items":[...]}.
For each input produce exactly three structurally distinct candidate plans when ambiguity exists.
Every plan must contain: operation, answer_type, exact anchor surface copied from the question,
ordered steps from anchor to answer, confidence, and unsupported_reason. Each step contains
predicate (short snake_case semantics), direction (FORWARD or INVERSE), object_type, and
evidence_patterns (2-6 short relation phrases likely to express that predicate in prose).
Preserve every dependency: do not compress relative clauses or nested possessives into one hop.
Order steps by execution, not by word order. A question like 'spouse of the director of X' is
X -> director -> spouse. For aliases and names, state the direction explicitly. If no reliable
plan can be inferred, abstain rather than inventing evidence. Output no prose outside JSON."""


def norm(value: object) -> str:
    text = html.unescape(unicodedata.normalize("NFKD", str(value))).casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def tokens(value: object) -> set[str]:
    stop = {"a", "an", "the", "of", "to", "by", "in", "on", "at", "is", "was", "were", "be", "and", "or"}
    return {x for x in norm(value).split() if len(x) > 1 and x not in stop}


def request_messages(rows: list[dict]) -> list[dict[str, str]]:
    payload = {"questions": [{"i": i, "question": row["question"]} for i, row in enumerate(rows)]}
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]


def clean_json(text: str) -> dict:
    value = text.strip()
    if value.startswith("```"):
        value = value.split("\n", 1)[1] if "\n" in value else value[3:]
        value = value.rsplit("```", 1)[0]
    parsed = json.loads(value)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("items"), list):
        raise ValueError("parser response is not an items object")
    return parsed


def validate_plan(question: str, raw: dict, candidate_index: int) -> dict:
    operation = str(raw.get("operation", "UNKNOWN")).upper()
    answer_type = str(raw.get("answer_type", "ENTITY")).upper().replace(" ", "_")
    anchor = str(raw.get("anchor") or raw.get("exact_anchor") or "").strip().rstrip("?.")
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    reasons: list[str] = []
    if not anchor or norm(anchor) not in norm(question): reasons.append("ANCHOR_NOT_EXACT_QUESTION_SPAN")
    cleaned = []
    for j, step in enumerate(steps[:6]):
        if not isinstance(step, dict):
            reasons.append(f"STEP_{j}_NOT_OBJECT"); continue
        predicate = re.sub(r"[^a-z0-9_]+", "_", str(step.get("predicate", "")).casefold()).strip("_")
        direction = str(step.get("direction", "FORWARD")).upper()
        patterns = [str(x).strip() for x in step.get("evidence_patterns", []) if str(x).strip()]
        if not predicate: reasons.append(f"STEP_{j}_NO_PREDICATE")
        if direction not in {"FORWARD", "INVERSE"}: reasons.append(f"STEP_{j}_BAD_DIRECTION")
        if not patterns: reasons.append(f"STEP_{j}_NO_EVIDENCE_PATTERNS")
        cleaned.append({"predicate": predicate, "direction": direction,
                        "object_type": str(step.get("object_type", "ENTITY")).upper(),
                        "evidence_patterns": patterns[:6]})
    if not cleaned: reasons.append("NO_STEPS")
    if len(cleaned) < 2: reasons.append("NOT_MULTIHOP")
    unsupported = str(raw.get("unsupported_reason", "")).strip()
    if unsupported: reasons.append("MODEL_ABSTAIN:" + unsupported[:120])
    confidence_raw = raw.get("confidence", 0)
    if isinstance(confidence_raw, str):
        confidence = {"high": .9, "medium": .65, "low": .35}.get(confidence_raw.casefold(), 0.0)
    else:
        confidence = max(0.0, min(1.0, float(confidence_raw or 0)))
    return {"candidate_index": candidate_index, "operation": operation,
            "answer_type": answer_type, "anchor": anchor, "steps": cleaned,
            "confidence": confidence, "valid": not reasons,
            "validation_reasons": reasons, "runtime_gold_access": False}


def parse_items(batch: list[dict], text: str) -> list[dict]:
    parsed = clean_json(text)
    items = [x for x in parsed["items"] if isinstance(x, dict)]
    by_i = {int(x.get("i", -1)): x for x in items if "i" in x}
    output = []
    for i, source in enumerate(batch):
        item = by_i.get(i, {})
        if isinstance(item.get("candidates"), list):
            raw_candidates = item["candidates"]
        elif not by_i and len(items) >= 3 * len(batch):
            # Some OpenAI-compatible gateways obey the requested cardinality
            # but flatten the three plans for every question into ``items``.
            # Grouping is deterministic because the prompt requires input
            # order and exactly three plans per input.
            raw_candidates = items[3 * i:3 * i + 3]
        elif i < len(items):
            raw_candidates = [items[i]]
        else:
            raw_candidates = []
        candidates = [validate_plan(source["question"], raw, j) for j, raw in enumerate(raw_candidates[:3])]
        while len(candidates) < 3:
            candidates.append(validate_plan(source["question"], {}, len(candidates)))
        output.append({**source, "candidates": candidates, "runtime_gold_access": False})
    return output


def load_scope() -> list[dict]:
    audit = list(csv.DictReader((R612 / "grounding_audit.csv").open()))
    return [{"dataset": x["dataset"], "qid": x["qid"], "question": x["question"]} for x in audit]


def generate_one(batch_id: int, batch: list[dict]) -> str:
    dst = OUT / BATCH_DIR / f"{batch_id:04d}.json"
    if dst.exists() and json.loads(dst.read_text()).get("status") == "COMPLETED": return "REUSED"
    client = client_for(OUT); client.stage = "dccer_r613_question_only_parser"
    client.qid = f"batch-{batch_id:04d}"; client.condition = "QUESTION_ONLY_MULTICANDIDATE"
    messages = request_messages(batch)
    try:
        raw, meta, _ = client.infer(messages, model="gpt-4o-mini", temperature=0,
                                    max_completion_tokens=8192, response_format={"type": "json_object"})
        if meta.get("model_actual") != MODEL: raise RuntimeError("MODEL_SNAPSHOT_MISMATCH")
        rows = parse_items(batch, raw)
        atomic_json(dst, {"status": "COMPLETED", "batch_id": batch_id, "rows": rows,
                          "metadata": meta, "request": client.last,
                          "messages_sha256": hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
                          "runtime_gold_access": False})
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except (ReaderStop, ValueError, json.JSONDecodeError) as exc:
        atomic_json(dst.with_suffix(".failure.json"), {"status": "FAILED", "error": str(exc),
                    "request": client.last, "runtime_gold_access": False})
        return "FAILED"
    finally:
        client.close()


def generate(workers: int, batch_size: int, secret: Path) -> None:
    load_env(secret); OUT.mkdir(parents=True, exist_ok=True); (OUT / BATCH_DIR).mkdir(exist_ok=True)
    scope = load_scope(); batches = [(i, scope[i:i + batch_size]) for i in range(0, len(scope), batch_size)]
    batches = [(i // batch_size, rows) for i, rows in batches]
    counts = Counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(generate_one, i, rows): (i, rows) for i, rows in batches}
        for future in as_completed(futures): counts[future.result()] += 1
    rows = []
    for path in sorted((OUT / BATCH_DIR).glob("[0-9]*.json")):
        payload = json.loads(path.read_text())
        if payload.get("status") == "COMPLETED": rows.extend(payload["rows"])
    rows.sort(key=lambda x: (x["dataset"], x["qid"]))
    atomic_jsonl(OUT / "question_only_candidates_frozen.jsonl", rows)
    atomic_json(OUT / "parser_freeze.json", {"status": "FROZEN_BEFORE_GOLD_GROUNDING_AND_READER",
        "version": VERSION, "expected": len(scope), "completed": len(rows),
        "sha256": sha(OUT / "question_only_candidates_frozen.jsonl"),
        "model_required": MODEL, "generation_inputs": ["question"],
        "forbidden_inputs_used": [], "runtime_gold_access": False, "counts": dict(counts)})
    print(json.dumps(json.loads((OUT / "parser_freeze.json").read_text()), ensure_ascii=False, indent=2))


@dataclass(frozen=True)
class Edge:
    subject: str
    relation: str
    object: str
    title: str
    passage: str
    document_id: str


class ScopedOpenIE:
    def __init__(self, dataset: str):
        path = MAIN / f"pooled_graph/graph_bases/{dataset.lower()}/openie_results_ner_gpt-4o-mini.json"
        docs = json.loads(path.read_text())["docs"]
        self.by_title = {norm(d["passage"].split("\n", 1)[0]): d for d in docs}

    def edges(self, titles: list[str]) -> list[Edge]:
        output = []
        for title in titles:
            doc = self.by_title.get(norm(title))
            if not doc: continue
            passage = str(doc["passage"]); canonical_title = passage.split("\n", 1)[0]
            for triple in doc.get("extracted_triples", []):
                if len(triple) != 3: continue
                s, r, o = map(str, triple)
                if norm(s) not in norm(passage) or norm(o) not in norm(passage): continue
                output.append(Edge(s, r, o, canonical_title, passage, str(doc["idx"])))
        return output


def context_titles(dataset: str, row: dict) -> list[str]:
    return [str(x) for x in row["context"]["title"]] if dataset == "HotpotQA" else [str(x["title"]) for x in row["paragraphs"]]


def entity_match(a: str, b: str, title_aliases: dict[str, set[str]]) -> bool:
    na, nb = norm(a), norm(b)
    if not na or not nb: return False
    if na == nb: return True
    if nb in title_aliases.get(na, set()) or na in title_aliases.get(nb, set()): return True
    return False


def aliases(edges: list[Edge]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    by_title: dict[str, list[Edge]] = defaultdict(list)
    for edge in edges: by_title[norm(edge.title)].append(edge)
    for title, rows in by_title.items():
        subjects = Counter(norm(x.subject) for x in rows)
        for subject, count in subjects.items():
            if count >= 2 and (tokens(title) & tokens(subject)):
                out[title].add(subject); out[subject].add(title)
        for edge in rows:
            if any(x in norm(edge.relation) for x in ("full name", "known as", "also known as", "better known as")):
                out[norm(edge.subject)].add(norm(edge.object)); out[norm(edge.object)].add(norm(edge.subject))
    return out


def observable_anchor_candidates(question: str, titles: list[str], edges: list[Edge], model_anchor: str) -> list[dict]:
    """Return exact observable entities, never a free-form descriptive clause."""
    q = norm(question); found: dict[str, dict] = {}
    def add(value: str, source: str, priority: int) -> None:
        key = norm(value)
        if not key or len(key) < 3 or key not in q: return
        old = found.get(key)
        row = {"surface": value, "source": source, "priority": priority}
        if old is None or (priority, len(key)) > (old["priority"], len(norm(old["surface"]))): found[key] = row
    for title in titles: add(title, "CONTEXT_TITLE_EXACT_QUESTION_SPAN", 4)
    for edge in edges:
        add(edge.subject, "OPENIE_SUBJECT_EXACT_QUESTION_SPAN", 3)
        add(edge.object, "OPENIE_OBJECT_EXACT_QUESTION_SPAN", 2)
    # A model anchor is retained only when it is itself an exact graph entity
    # or context title.  This rejects clauses such as "the artist that ...".
    entities = {norm(x.title) for x in edges} | {norm(x.subject) for x in edges} | {norm(x.object) for x in edges}
    if norm(model_anchor) in entities: add(model_anchor, "MODEL_ANCHOR_EXACT_GRAPH_ENTITY", 5)
    return sorted(found.values(), key=lambda x: (x["priority"], len(norm(x["surface"]))), reverse=True)[:16]


SEMANTIC = {
    "spouse": {"spouse", "married", "wife", "husband"},
    "director": {"directed", "director"}, "publisher": {"published", "publisher"},
    "president": {"president", "led", "founded"}, "record_label": {"label", "released", "signed"},
    "born": {"born", "birth"}, "date_of_birth": {"born", "birth"},
    "place_of_birth": {"born", "birthplace"}, "died": {"died", "death"},
    "place_of_death": {"died", "death"}, "date_of_death": {"died", "death"},
    "country": {"country", "located", "born", "part"}, "location": {"located", "based", "in", "part"},
    "located_in": {"located", "based", "in", "part"}, "flows_into": {"flows", "drains", "mouth"},
    "part_of": {"part", "in", "includes"}, "alias": {"known", "called", "name"},
    "name": {"known", "called", "name"}, "performer": {"performed", "sung", "by", "artist"},
    "composer": {"composed", "composer", "music"}, "author": {"written", "author", "writer"},
    "developer": {"developed", "developer", "created"}, "producer": {"produced", "producer"},
    "founded": {"founded", "formed", "established"}, "formed": {"formed", "founded", "established"},
    "classification": {"is", "type", "kind", "classification"}, "genre": {"genre", "known", "style"},
    "county": {"county", "part", "located", "contains"}, "state": {"state", "located", "part"},
    "capital": {"capital"}, "border": {"border", "adjacent"}, "contains": {"contains", "includes"},
}


def relation_score(relation: str, step: dict) -> float:
    rel = norm(relation); rt = tokens(rel)
    phrases = list(step["evidence_patterns"]) + [step["predicate"].replace("_", " ")]
    best = 0.0
    for phrase in phrases:
        p = norm(phrase); pt = tokens(p)
        if p and (p in rel or rel in p): best = max(best, .95)
        if pt and rt: best = max(best, len(pt & rt) / max(1, len(pt | rt)))
    family = SEMANTIC.get(step["predicate"], set())
    if family: best = max(best, len(rt & family) / max(1, min(len(rt), len(family))))
    return best


def value_type_ok(value: str, wanted: str) -> bool:
    wanted = wanted.upper(); date = bool(re.search(r"\b(?:1[0-9]{3}|20[0-9]{2})\b|January|February|March|April|May|June|July|August|September|October|November|December", value, re.I))
    numeric = bool(re.fullmatch(r"[\d,.%$ -]+", value.strip()))
    if wanted in {"DATE", "YEAR"}: return date
    if wanted in {"NUMBER", "NUMERIC"}: return numeric
    return not date or wanted in {"ENTITY", "TEXT"}


def execute(plan: dict, edges: list[Edge]) -> dict:
    alias = aliases(edges); beam = [(plan["anchor"], [], 0.0)]
    for step_index, step in enumerate(plan["steps"]):
        expanded = []
        for current, path, score in beam:
            for edge in edges:
                if step["direction"] == "FORWARD":
                    if not entity_match(current, edge.subject, alias): continue
                    nxt = edge.object
                else:
                    if not entity_match(current, edge.object, alias): continue
                    nxt = edge.subject
                rscore = relation_score(edge.relation, step)
                if rscore < .34 or not value_type_ok(nxt, step["object_type"]): continue
                expanded.append((nxt, path + [(step_index, step, edge, rscore)], score + rscore))
        if not expanded:
            return {"status": "NO_EXECUTABLE_EDGE", "failed_step": step_index, "beam": []}
        dedup = {}
        for row in sorted(expanded, key=lambda x: x[2], reverse=True):
            dedup.setdefault(norm(row[0]), row)
        beam = list(dedup.values())[:24]
    ranked = sorted(beam, key=lambda x: (x[2], -len(x[1])), reverse=True)
    top = ranked[0]
    second = next((x for x in ranked[1:] if norm(x[0]) != norm(top[0])), None)
    margin = top[2] - second[2] if second else top[2]
    if second and margin < .18:
        return {"status": "AMBIGUOUS_EXECUTABLE_PATH", "margin": margin,
                "candidate_outputs": [x[0] for x in ranked[:5]]}
    evidence = []
    for _, step, edge, score in top[1]:
        evidence.append({"subject": edge.subject, "relation": edge.relation, "object": edge.object,
                         "predicate": step["predicate"], "direction": step["direction"],
                         "relation_score": round(score, 4), "source_title": edge.title,
                         "source_document_id": edge.document_id,
                         "source_text_sha256": hashlib.sha256(edge.passage.encode()).hexdigest(),
                         "exact_subject_span": edge.subject, "exact_object_span": edge.object})
    return {"status": "STRICT_EXECUTABLE", "observed_outcome": top[0], "path_score": round(top[2], 4),
            "margin": round(margin, 4), "evidence": evidence, "runtime_gold_access": False}


def ground() -> None:
    candidates = read_jsonl(OUT / "question_only_candidates_frozen.jsonl")
    scope = {(x["dataset"], x["qid"]): x for x in candidates}
    raw = {}
    for dataset, path in RAW.items():
        wanted = {qid for ds, qid in scope if ds == dataset}
        for row in read_jsonl(path):
            if str(row["id"]) in wanted: raw[(dataset, str(row["id"]))] = row
    indices = {dataset: ScopedOpenIE(dataset) for dataset in DATASETS}
    audits, selected = [], []
    for item in candidates:
        key = (item["dataset"], item["qid"]); titles = context_titles(item["dataset"], raw[key])
        edges = indices[item["dataset"]].edges(titles); outcomes = []
        for plan in item["candidates"]:
            attempts = []
            if plan["valid"]:
                for anchor in observable_anchor_candidates(item["question"], titles, edges, plan["anchor"]):
                    repaired = {**plan, "anchor": anchor["surface"], "anchor_source": anchor["source"],
                                "original_model_anchor": plan["anchor"]}
                    attempts.append({"plan": repaired, "execution": execute(repaired, edges)})
            strict = [x for x in attempts if x["execution"]["status"] == "STRICT_EXECUTABLE"]
            strict.sort(key=lambda x: x["execution"]["path_score"], reverse=True)
            if strict:
                outcomes.append(strict[0])
            elif attempts:
                # Preserve the most advanced diagnostic: ambiguity outranks a
                # missing first edge and exposes selector uncertainty.
                attempts.sort(key=lambda x: (x["execution"]["status"] == "AMBIGUOUS_EXECUTABLE_PATH",
                                              x["execution"].get("failed_step", -1)), reverse=True)
                outcomes.append(attempts[0])
            else:
                outcomes.append({"plan": plan, "execution": {"status": "INVALID_PLAN" if not plan["valid"] else "NO_OBSERVABLE_ENTITY_ANCHOR"}})
        good = [x for x in outcomes if x["execution"]["status"] == "STRICT_EXECUTABLE"]
        good.sort(key=lambda x: (x["execution"]["path_score"] + x["plan"]["confidence"],
                                 len(x["plan"]["steps"])), reverse=True)
        status = "NO_EXECUTABLE_CANDIDATE"; choice = None
        if good:
            best = good[0]
            conflicting = [x for x in good[1:] if norm(x["execution"]["observed_outcome"]) != norm(best["execution"]["observed_outcome"])
                           and (best["execution"]["path_score"] + best["plan"]["confidence"]) -
                               (x["execution"]["path_score"] + x["plan"]["confidence"]) < .20]
            if conflicting: status = "CANDIDATE_SELECTION_AMBIGUOUS"
            else: status = "SELECTED_STRICT_EXECUTABLE"; choice = best
        audit = {"dataset": item["dataset"], "qid": item["qid"], "question": item["question"],
                 "selection_status": status, "candidate_count": len(item["candidates"]),
                 "valid_plan_count": sum(x["plan"]["valid"] for x in outcomes),
                 "executable_plan_count": len(good),
                 "selected_steps": len(choice["plan"]["steps"]) if choice else 0,
                 "selected_anchor": choice["plan"]["anchor"] if choice else "",
                 "observed_outcome": choice["execution"]["observed_outcome"] if choice else "",
                 "candidates_json": json.dumps(outcomes, ensure_ascii=False), "runtime_gold_access": False}
        audits.append(audit)
        if choice: selected.append({**item, "selected_plan": choice["plan"], "execution": choice["execution"]})
    with (OUT / "candidate_grounding_audit.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(audits[0])); w.writeheader(); w.writerows(audits)
    atomic_jsonl(OUT / "selected_executable_plans_frozen.jsonl", selected)
    atomic_json(OUT / "grounding_freeze.json", {"status": "FROZEN_BEFORE_GOLD_AND_READER", "version": VERSION,
        "audited": len(audits), "selected": len(selected),
        "multihop_selected": sum(len(x["selected_plan"]["steps"]) >= 2 for x in selected),
        "by_dataset": {ds: sum(x["dataset"] == ds for x in selected) for ds in DATASETS},
        "sha256": sha(OUT / "selected_executable_plans_frozen.jsonl"),
        "selection_inputs": ["question", "unlabelled_original_context", "frozen_clean_openie"],
        "forbidden_inputs_used": [], "runtime_gold_access": False})
    print(json.dumps(json.loads((OUT / "grounding_freeze.json").read_text()), ensure_ascii=False, indent=2))


def main() -> None:
    p = argparse.ArgumentParser(); sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate"); g.add_argument("--workers", type=int, default=8); g.add_argument("--batch-size", type=int, default=4)
    g.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    sub.add_parser("ground")
    a = p.parse_args()
    if a.cmd == "generate": generate(a.workers, a.batch_size, a.secret)
    elif a.cmd == "ground": ground()


if __name__ == "__main__": main()
