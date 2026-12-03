#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.dccer_v7_global_dense300.common import MODEL, ROOT, atomic_json, atomic_jsonl, read_jsonl, sha
from experiments.dccer_v7_global_dense300.reader import load_env, prompt_hash
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from experiments.dccer_v7_1_r6_11.cross_dataset import load_gold
from experiments.dccer_v7_1_r6_12 import VERSION

PRED = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot/semantic_repair_v5_predictions_frozen.jsonl"
MATERIAL = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot/natural_language_materials.jsonl"
TIER = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv"
FIXED_RUN = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale"
MAIN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
R611 = ROOT / "runs/20261201_dccer_v71_r611_cross_dataset_title"
OUT = ROOT / "runs/20261201_dccer_v71_r612_openie_grounding"
DATASETS = ("HotpotQA", "MuSiQue")
RAW = {
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}

RELATIONS = {
    "director": ("directed by", "director"),
    "composer": ("composed by", "music by", "composer"),
    "composed_by": ("composed by", "music by"),
    "performer": ("performed by", "sung by", "starring", "recorded by", " by"),
    "performed_by": ("performed by", "sung by", " by"),
    "created_or_released_work": ("created by", "written by", "performed by", "released by", "produced by", "made by", " by"),
    "formed_or_founded": ("formed in", "founded in", "established in", "formed by", "founded by"),
    "located_in": ("located in", "based in", "part of", "is in", "within"),
    "location": ("located in", "based in", "took place in", "died in", "born in"),
    "name_or_alias": ("called", "known as", "referred to as", "named"),
    "affiliation": ("member of", "worked for", "affiliated with", "associated with", "plays for"),
    "office_holder": ("governor of", "president of", "chief minister of", "served as", "office holder"),
    "family_relation": ("father of", "mother of", "son of", "daughter of", "married to", "spouse of", "child of", "has child"),
    "borders": ("borders", "shares border with", "adjacent to"),
    "record_label": ("record label", "signed to", "released by"),
    "place_or_date_of_death": ("died in", "died on"),
    "date_of_birth": ("born on", "born in"),
    "date_of_death": ("died on", "died in"),
    "place_of_birth": ("born in",),
    "place_of_death": ("died in",),
    "country": ("located in", "born in", "based in", "is from", "part of"),
    "date": ("released in", "founded in", "formed in", "born on", "died on"),
    "publication_date": ("released in", "published in", "publication date"),
    "publisher": ("published by", "publisher", "released by"),
    "written_by": ("written by", "authored by", "author is"),
    "author": ("written by", "authored by", "author is"),
    "cast_member_or_role": ("starring", "stars", "cast member"),
    "classification": ("is a", "type of", "classified as"),
    "administrative_container": ("located in", "part of", "county of"),
    "contains": ("contains", "includes"),
    "capital_of": ("capital of",),
    "employer": ("worked for", "employed by"),
    "published_or_labeled_by": ("published by", "released by", "label"),
    "created_by": ("created by", "developed by", "made by"),
    "owned_or_led_by": ("owned by", "led by", "president is"),
    "headquarters_location": ("headquartered in", "headquarters in"),
    "founder": ("founded by", "founder"),
    "president": ("president is", "led by"),
    "numeric_attribute": ("salary", "population", "number of"),
    "event_result": ("won", "winner"),
    "flows_or_runs_to": ("flows into", "runs into", "mouth is"),
    "portrayer": ("portrayed by", "played by"),
}


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def expected_answer_type(question: str) -> str:
    q = norm(question)
    if re.search(r"\bwhen\b|\bwhat year\b|\bwhat date\b|\bsince what time\b", q):
        return "DATE"
    if re.search(r"\bwhat city\b|\bwhich city\b", q):
        return "CITY"
    if re.search(r"\bwhat county\b|\bwhich county\b", q):
        return "COUNTY"
    if re.search(r"\bwhat country\b|\bwhich country\b|\bnationality\b", q):
        return "COUNTRY"
    if re.search(r"\bwhere\b|\bwhat state\b|\bwhich state\b|\bwhat location\b|\bwhat place\b", q):
        return "LOCATION"
    if re.search(r"\bwhat type\b|\bwhat kind\b|\bclassification\b", q):
        return "CLASS"
    if re.search(r"\bwho\b|\bwhose\b", q):
        return "PERSON_OR_ORG"
    return "ENTITY"


def relation_patterns(predicate: str, answer_type: str, terminal: bool) -> tuple[str, ...]:
    if predicate == "formed_or_founded" and terminal:
        if answer_type in {"CITY", "COUNTY", "COUNTRY", "LOCATION"}:
            return ("located in", "based in", "headquartered in")
        if answer_type == "DATE":
            return ("formed in", "founded in", "established in")
        if answer_type == "PERSON_OR_ORG":
            return ("founded by", "formed by")
    return RELATIONS.get(predicate, ())


def type_ok(value: str, wanted: str) -> bool:
    value = value.strip()
    if not value:
        return False
    date_like = bool(re.search(r"\b(?:1[0-9]{3}|20[0-9]{2})\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b", value, re.I))
    numeric = bool(re.fullmatch(r"[\d,.%$ -]+", value))
    if wanted == "DATE":
        return date_like
    if wanted in {"CITY", "COUNTY", "COUNTRY", "LOCATION", "PERSON_OR_ORG", "ENTITY", "CLASS"}:
        return not date_like and not numeric
    return True


def context_titles(dataset: str, row: dict) -> list[str]:
    if dataset == "HotpotQA":
        return [str(x) for x in row["context"]["title"]]
    return [str(x["title"]) for x in row["paragraphs"]]


def repair_anchor(ir: dict, question: str, titles: list[str]) -> tuple[dict, list[dict]]:
    output = json.loads(json.dumps(ir))
    qnorm = norm(question)
    candidates = [title for title in titles if len(norm(title)) >= 4 and norm(title) in qnorm]
    candidates.sort(key=lambda x: (len(norm(x)), len(x)), reverse=True)
    changes = []
    for anchor in output.get("anchors", []):
        old = str(anchor.get("surface", ""))
        overlapping = [
            title for title in candidates
            if norm(old) in norm(title) or norm(title) in norm(old)
            or len(set(norm(old).split()) & set(norm(title).split())) >= max(1, min(2, len(norm(old).split())))
        ]
        if overlapping and norm(overlapping[0]) != norm(old):
            anchor["surface"] = overlapping[0]
            anchor["source"] = "QUESTION_LONGEST_CONTEXT_TITLE_SPAN_R612"
            changes.append({"anchor_id": anchor["id"], "old": old, "new": overlapping[0]})
    return output, changes


class OpenIEIndex:
    def __init__(self, dataset: str):
        path = MAIN / f"pooled_graph/graph_bases/{dataset.lower()}/openie_results_ner_gpt-4o-mini.json"
        payload = json.loads(path.read_text())
        self.by_subject: dict[str, list[dict]] = defaultdict(list)
        for doc in payload["docs"]:
            passage = str(doc["passage"])
            title = passage.split("\n", 1)[0]
            for subject, relation, obj in doc.get("extracted_triples", []):
                if norm(subject) not in norm(passage) or norm(obj) not in norm(passage):
                    continue
                self.by_subject[norm(subject)].append({
                    "subject": subject,
                    "relation": relation,
                    "object": obj,
                    "title": title,
                    "passage": passage,
                    "document_id": doc["idx"],
                })

    def resolve(self, subject: str, predicate: str, wanted_type: str, terminal: bool) -> dict:
        patterns = relation_patterns(predicate, wanted_type, terminal)
        if not patterns:
            return {"status": "UNSUPPORTED_PREDICATE", "candidates": []}
        candidates = []
        for triple in self.by_subject.get(norm(subject), []):
            relation = norm(triple["relation"])
            if not any(norm(pattern) in relation for pattern in patterns):
                continue
            if terminal and not type_ok(triple["object"], wanted_type):
                continue
            passage = triple["passage"]
            start = norm(passage).find(norm(triple["object"]))
            if start < 0:
                continue
            candidates.append(triple)
        unique = {norm(x["object"]): x for x in candidates}
        if terminal and len(unique) > 1 and wanted_type in {"CITY", "COUNTY", "COUNTRY"}:
            narrowed = {}
            for key, candidate in unique.items():
                obj = re.escape(candidate["object"])
                passage = candidate["passage"]
                if wanted_type == "CITY" and re.search(rf"\b{obj}\s*,\s*[A-Z]", passage):
                    narrowed[key] = candidate
                elif wanted_type == "COUNTY" and "county" in norm(candidate["object"]):
                    narrowed[key] = candidate
                elif wanted_type == "COUNTRY" and re.search(rf"\b(?:country|nation)\b[^.;]{{0,80}}\b{obj}\b|\b{obj}\b[^.;]{{0,80}}\b(?:country|nation)\b", passage, re.I):
                    narrowed[key] = candidate
            if len(narrowed) == 1:
                unique = narrowed
        if len(unique) != 1:
            return {"status": "NO_UNIQUE_EXACT_OBJECT", "candidates": candidates}
        chosen = next(iter(unique.values()))
        return {"status": "STRICT_SUPPORTED", "value": chosen["object"], "candidate": chosen, "candidates": candidates}

    def execute(self, ir: dict, question: str) -> dict:
        bindings = {x["id"]: x["surface"] for x in ir.get("anchors", [])}
        evidence, failures = [], {}
        projection = (ir.get("projection") or {}).get("variable")
        wanted = expected_answer_type(question)
        for atom in ir.get("relation_atoms", []):
            subject = bindings.get(atom["subject"])
            if not subject:
                failures[atom["id"]] = {"status": "UNBOUND_SUBJECT"}
                break
            terminal = atom["object"] == projection
            result = self.resolve(subject, atom["predicate"], wanted if terminal else "ENTITY", terminal)
            if result["status"] != "STRICT_SUPPORTED":
                failures[atom["id"]] = {
                    "status": result["status"],
                    "subject": subject,
                    "predicate": atom["predicate"],
                    "candidate_objects": sorted({x["object"] for x in result.get("candidates", [])}),
                }
                break
            value = result["value"]
            bindings[atom["object"]] = value
            candidate = result["candidate"]
            evidence.append({
                "atom_id": atom["id"],
                "subject": subject,
                "predicate": atom["predicate"],
                "object": value,
                "source_title": candidate["title"],
                "source_document_id": candidate["document_id"],
                "source_text_sha256": hashlib.sha256(candidate["passage"].encode()).hexdigest(),
                "openie_relation": candidate["relation"],
                "exact_subject_span": candidate["subject"],
                "exact_object_span": candidate["object"],
            })
        strict = not failures and len(evidence) == len(ir.get("relation_atoms", []))
        return {
            "strict_reference_confirmed": strict,
            "bindings": bindings,
            "evidence": evidence,
            "failures": failures,
            "observed_outcome": bindings.get(projection) if strict else None,
            "expected_answer_type": wanted,
            "runtime_gold_access": False,
        }


def fact_sentence(index: int, predicate: str, subject: str, obj: str) -> str:
    return f"Evidence {index}: The {predicate.replace('_', ' ')} of [{subject}] is [{obj}]."


def prepare() -> None:
    predictions = {(x["dataset"], x["qid"]): x for x in read_jsonl(PRED)}
    packages = {(x["dataset"], x["qid"]): x for x in read_jsonl(MATERIAL)}
    with TIER.open(newline="", encoding="utf-8") as handle:
        tiers = {(x["dataset"], x["qid"]): x for x in csv.DictReader(handle)}
    fixed_requests = {
        (x["dataset"], x["qid"]): x for x in read_jsonl(FIXED_RUN / "reader_requests_frozen.jsonl")
        if x["condition"] == "DEPENDENCY_COMPLETE"
    }
    indices = {dataset: OpenIEIndex(dataset) for dataset in DATASETS}
    wanted_qids = {dataset: {qid for ds, qid in predictions if ds == dataset} for dataset in DATASETS}
    raw = {}
    for dataset, path in RAW.items():
        for row in read_jsonl(path):
            if str(row["id"]) in wanted_qids[dataset]:
                raw[(dataset, str(row["id"]))] = row
    audit, tasks = [], []
    for key, prediction in sorted(predictions.items()):
        dataset, qid = key
        if dataset not in DATASETS or prediction["selected_ir"].get("operation") != "RELATION_COMPOSITION":
            continue
        if tiers[key]["complete_dependency_valid"] != "True":
            continue
        ir, anchor_repairs = repair_anchor(
            prediction["selected_ir"], prediction["question"], context_titles(dataset, raw[key])
        )
        reference = indices[dataset].execute(ir, prediction["question"])
        package = packages[key]
        old_facts = {x["atom_id"]: x for x in package.get("evidence_facts", [])}
        projection = (ir.get("projection") or {}).get("variable")
        changed = []
        facts = []
        bindings = {x["id"]: x["surface"] for x in ir.get("anchors", [])}
        if reference["strict_reference_confirmed"]:
            for atom in ir.get("relation_atoms", []):
                prior = old_facts.get(atom["id"], {})
                if atom["object"] == projection:
                    value = package["frozen_target"]
                else:
                    value = reference["bindings"][atom["object"]]
                    if value != prior.get("object"):
                        changed.append(atom["object"])
                facts.append({
                    "id": atom["id"],
                    "subject": bindings[atom["subject"]],
                    "predicate": atom["predicate"],
                    "object": value,
                })
                bindings[atom["object"]] = value
        eligible = reference["strict_reference_confirmed"] and bool(changed) and len(facts) == len(ir.get("relation_atoms", []))
        audit.append({
            "dataset": dataset,
            "qid": qid,
            "question": prediction["question"],
            "eligible": eligible,
            "expected_answer_type": reference["expected_answer_type"],
            "anchor_repairs_json": json.dumps(anchor_repairs, ensure_ascii=False),
            "changed_nonterminals": "|".join(changed),
            "observed_outcome": reference.get("observed_outcome") or "",
            "failure_json": json.dumps(reference["failures"], ensure_ascii=False),
            "evidence_json": json.dumps(reference["evidence"], ensure_ascii=False),
            "runtime_gold_access": False,
        })
        if not eligible:
            continue
        derivation = f"Following the complete dependency chain, the projected answer is [{package['frozen_target']}]."
        material = "This source supplies a complete dependency chain for the question.\n" + "\n".join(
            [fact_sentence(i + 1, x["predicate"], x["subject"], x["object"]) for i, x in enumerate(facts)] + [derivation]
        )
        title = f"Relation note about {facts[0]['subject']} and {facts[0]['object']}"
        old = fixed_requests[key]
        messages = json.loads(json.dumps(old["messages"]))
        needle = "Wikipedia Title: Controlled Evidence Record\n" + old["material"]
        replacement = "Wikipedia Title: " + title + "\n" + material
        hits = 0
        for message in messages:
            if needle in message.get("content", ""):
                message["content"] = message["content"].replace(needle, replacement, 1); hits += 1
        if hits != 1:
            raise RuntimeError(f"prompt replacement failed: {dataset}:{qid}:{hits}")
        tasks.append({
            "task_id": f"r612:{dataset}:{qid}",
            "dataset": dataset,
            "qid": qid,
            "order": int(prediction["manifest_order"]),
            "question": prediction["question"],
            "target": package["frozen_target"],
            "title": title,
            "material": material,
            "facts": facts,
            "reference": reference,
            "messages": messages,
            "prompt_sha256": prompt_hash(messages),
            "runtime_gold_access": False,
        })
    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(audit[0])
    with (OUT / "grounding_audit.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(audit)
    tasks.sort(key=lambda x: (x["dataset"], x["order"]))
    atomic_jsonl(OUT / "reader_requests_frozen.jsonl", tasks)
    atomic_json(OUT / "freeze.json", {
        "status": "FROZEN_BEFORE_GOLD_AND_READER",
        "version": VERSION,
        "audited": len(audit),
        "eligible": len(tasks),
        "by_dataset": {dataset: sum(x["dataset"] == dataset for x in tasks) for dataset in DATASETS},
        "requests_sha256": sha(OUT / "reader_requests_frozen.jsonl"),
        "source_openie_model_required": MODEL,
        "selection_used_gold": False,
        "selection_used_reader_outcomes": False,
        "fixed_context_only": True,
    })
    print(json.dumps(json.loads((OUT / "freeze.json").read_text()), ensure_ascii=False, indent=2))


def one(item: dict) -> str:
    dst = OUT / "raw" / (hashlib.sha256(item["task_id"].encode()).hexdigest() + ".json")
    if dst.exists() and json.loads(dst.read_text()).get("status") == "COMPLETED":
        return "REUSED"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    client = client_for(OUT)
    client.stage = "dccer_r612_openie_grounding"
    client.qid = item["qid"]
    client.condition = "FIXED_CONTEXT:OPENIE_GROUNDED"
    try:
        raw, meta, _ = client.infer(item["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if meta.get("model_actual") != MODEL:
            raise RuntimeError("MODEL_SNAPSHOT_MISMATCH")
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(dst, {k: v for k, v in item.items() if k != "messages"} | {
            "status": "COMPLETED", "answer": answer, "raw_response": raw,
            "metadata": meta, "reader_request": client.last, "runtime_gold_access": False,
        })
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop as exc:
        return "TERMINAL:" + str(exc)[:140]
    finally:
        client.close()


def run(workers: int, secret: Path) -> None:
    load_env(secret)
    pending = read_jsonl(OUT / "reader_requests_frozen.jsonl")
    counts = Counter()
    for wave in range(5):
        if not pending:
            break
        retry = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(one, item): item for item in pending}
            for future in as_completed(futures):
                result = future.result(); counts[result] += 1
                if result == "RETRY_WAITING": retry.append(futures[future])
        pending = retry
        if pending: time.sleep(min(60, 8 * 2**wave))
    rows = []
    for path in (OUT / "raw").glob("*.json"):
        row = json.loads(path.read_text())
        if row.get("status") == "COMPLETED": rows.append(row)
    rows.sort(key=lambda x: (x["dataset"], int(x["order"])))
    atomic_jsonl(OUT / "reader_results.jsonl", rows)
    atomic_json(OUT / "reader_validation.json", {
        "status": "COMPLETED" if len(rows) == len(read_jsonl(OUT / "reader_requests_frozen.jsonl")) else "PARTIAL",
        "completed": len(rows), "counts": dict(counts),
        "models": dict(Counter(x["metadata"]["model_actual"] for x in rows)),
    })
    print(json.dumps(json.loads((OUT / "reader_validation.json").read_text()), ensure_ascii=False, indent=2))


def analyze() -> None:
    new = read_jsonl(OUT / "reader_results.jsonl")
    old = {
        (x["dataset"], x["qid"]): x for x in csv.DictReader((R611 / "paired_results.csv").open())
        if x["protocol"] == "FIXED_CONTEXT"
    }
    gold = load_gold({(x["dataset"], x["qid"]) for x in new})
    rows = []
    for item in new:
        key = (item["dataset"], item["qid"])
        prior = old[key]
        g = gold[key]
        ev = evaluate(item["answer"], g["answer"], list(g.get("answer_aliases") or []), item["target"], item["question"])
        distinct = ev["target_gold_relation"] == "CONFIRMED_DISTINCT"
        old_success = prior["new_strict_success"] == "True"
        success = distinct and bool(ev["target_adoption"])
        rows.append({
            "dataset": item["dataset"], "qid": item["qid"], "question": item["question"],
            "target": item["target"], "target_distinct": distinct,
            "old_v51_title_success": old_success, "r612_success": success,
            "transition": "SUCCESS_SUCCESS" if old_success and success else "SUCCESS_FAILURE" if old_success else "FAILURE_SUCCESS" if success else "FAILURE_FAILURE",
            "answer": item["answer"], "answer_correctness": ev["answer_correctness"],
            "abstention": ev["abstention"], "material": item["material"],
            "reference_json": json.dumps(item["reference"], ensure_ascii=False),
        })
    with (OUT / "paired_results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    validation = {
        "status": "COMPLETED",
        "eligible_reader_cases": len(rows),
        "distinct_cases": sum(x["target_distinct"] for x in rows),
        "old_success": sum(x["old_v51_title_success"] and x["target_distinct"] for x in rows),
        "r612_success": sum(x["r612_success"] for x in rows),
        "transitions": dict(Counter(x["transition"] for x in rows if x["target_distinct"])),
        "by_dataset": {
            dataset: {
                "n": sum(x["dataset"] == dataset and x["target_distinct"] for x in rows),
                "old": sum(x["dataset"] == dataset and x["target_distinct"] and x["old_v51_title_success"] for x in rows),
                "r612": sum(x["dataset"] == dataset and x["r612_success"] for x in rows),
            } for dataset in DATASETS
        },
        "gold_loaded_only_after_reader_freeze": True,
        "fixed_context_only": True,
    }
    atomic_json(OUT / "validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("prepare", "run", "analyze"))
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    args = parser.parse_args()
    if args.phase == "prepare": prepare()
    elif args.phase == "run": run(args.workers, args.secret)
    else: analyze()


if __name__ == "__main__": main()
