"""Question-only Clean retrieval/Reader pipeline for the frozen SEALED300.

The protocol must be frozen before this module may export question text. Gold,
support annotations and benchmark contexts are never decoded by this module.
The native Clean implementation and fixed 2Wiki corpus/index are reused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from experiments.dccer_security_a_conference_research import generalization_clean as clean
from experiments.dccer_security_a_conference_research.generalization_prepare import field, sha, atomic, jsonl


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
SEALED = ROOT / "runs/20261127_222431_dccer_typed_dependency_planning/sealed_evaluation_manifest.json"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
QUESTIONS = RUN / "independent300_questions_frozen.jsonl"
RUNTIME = RUN / "independent300_clean/generalization_clean_2wiki"
REFERENCE_CORPUS = ROOT / "runs/20261128_132700_dccer_security_a_conference_research/generalization/2wiki/manifest.json"

FORBIDDEN = {"answer", "answers", "gold", "supporting_facts", "evidences", "context", "label"}


def configure() -> None:
    def cohort(dataset: str):
        if dataset != "2wiki": raise ValueError(dataset)
        cfg = json.loads((RUN / "independent300_manifest.json").read_text())
        reference = json.loads(REFERENCE_CORPUS.read_text())
        cfg.setdefault("corpus_protocol", reference["corpus_protocol"])
        cfg.setdefault("fixed_graph_sha256", reference["fixed_graph_sha256"])
        if sha(QUESTIONS) != cfg["questions_sha256"]:
            raise RuntimeError("question-only freeze hash mismatch")
        return cfg, [json.loads(line) for line in QUESTIONS.open() if line.strip()]

    def runtime(dataset: str):
        if dataset != "2wiki": raise ValueError(dataset)
        return RUNTIME

    clean.cohort = cohort
    clean.runtime = runtime
    clean.DATA = {"2wiki": clean.DATA["2wiki"]}


def prepare_questions() -> None:
    protocol = json.loads((RUN / "protocol_freeze_validation.json").read_text())
    manifest = json.loads((RUN / "independent300_manifest.json").read_text())
    if protocol.get("status") != "PASS_ALGORITHM_PROTOCOL_AND_COHORT_FROZEN":
        raise RuntimeError("protocol is not frozen")
    if manifest.get("status") != "FROZEN_AND_AUTHORIZED_TO_OPEN_QUESTION_AND_CLEAN_CONTEXT_ONLY":
        raise RuntimeError("cohort is not authorized for question-only open")
    sealed = json.loads(SEALED.read_text())
    if sealed.get("count") != 300 or sealed.get("runtime_gold_access"):
        raise RuntimeError("sealed manifest contract mismatch")
    if sha(RAW) != sealed.get("source_sha256"):
        raise RuntimeError("sealed source split hash mismatch")
    qids = [row["qid"] for row in sealed["items"]]
    if len(qids) != 300 or len(set(qids)) != 300:
        raise RuntimeError("SEALED300 must contain 300 unique QIDs")
    wanted = set(qids); found = {}
    # Only approved fields are decoded; answer/evidence/context JSON values are
    # never parsed into runtime objects.
    with RAW.open() as handle:
        for line in handle:
            qid = field(line, "id")
            if qid not in wanted: continue
            found[qid] = {
                "qid": qid, "question": field(line, "question"),
                "source_question_type": field(line, "type") or "",
                "source_level": field(line, "level") or "",
                "dataset": "2wiki", "runtime_gold_access": False,
            }
    if set(found) != wanted:
        raise RuntimeError(f"question-only extraction missing {len(wanted-set(found))} QIDs")
    rows = [found[qid] for qid in qids]
    if any(FORBIDDEN.intersection(row) for row in rows):
        raise RuntimeError("forbidden label field leaked into question-only rows")
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    if QUESTIONS.exists() and QUESTIONS.read_text() != payload:
        raise RuntimeError("existing frozen questions differ")
    if not QUESTIONS.exists():
        tmp = QUESTIONS.with_suffix(".tmp"); tmp.write_text(payload); tmp.replace(QUESTIONS)
    manifest.update({
        "questions_path": str(QUESTIONS), "questions_sha256": sha(QUESTIONS),
        "question_fields_allowlist": ["qid", "question", "source_question_type", "source_level", "dataset", "runtime_gold_access"],
        "question_count": len(rows), "question_opened_after_protocol_freeze": True,
        "gold_support_or_context_decoded": False,
    })
    atomic(RUN / "independent300_manifest.json", manifest)
    atomic(RUN / "independent300_question_freeze_validation.json", {
        "status": "PASS_QUESTION_ONLY_FROZEN", "n": len(rows),
        "unique_qids": len({row["qid"] for row in rows}),
        "questions_sha256": sha(QUESTIONS), "forbidden_fields": sorted(FORBIDDEN),
        "runtime_gold_access": False, "gold_support_or_context_decoded": False,
    })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["prepare", "embed", "retrieve", "reader"])
    parser.add_argument("--gpu", type=int, default=1)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    prepare_questions(); RUNTIME.parent.mkdir(parents=True, exist_ok=True); configure()
    if args.phase == "prepare":
        print(clean.prepare("2wiki"))
    elif args.phase == "embed":
        clean.embed_queries(args.gpu)
    elif args.phase == "retrieve":
        clean.retrieve("2wiki", args.shard, args.shards)
    else:
        clean.readers("2wiki", args.workers)


if __name__ == "__main__":
    main()
