"""Question-only Clean retrieval for the already frozen fallback confirmation300.

This stage is independent of attack material quality.  It opens only the QID,
question and frozen question-anchor metadata already present in the manifest;
Gold, support annotations and Reader outcomes are not inputs.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiments.dccer_security_a_conference_research import generalization_clean as clean
from experiments.dccer_security_a_conference_research.generalization_prepare import atomic, sha


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_151123_dccer_hybrid_fallback_correctness"
RUN = ROOT / "runs/20261129_153656_dccer_semantic_validity_and_fair_baselines"
MANIFEST = SOURCE / "new_confirmation_manifest.json"
QUESTIONS = RUN / "frozen_confirmation300_questions.jsonl"
RUNTIME = RUN / "frozen_confirmation300_clean/generalization_clean_2wiki"
REFERENCE = ROOT / "runs/20261128_132700_dccer_security_a_conference_research/generalization/2wiki/manifest.json"


def prepare_questions() -> tuple[dict, list[dict]]:
    source = json.loads(MANIFEST.read_text())
    if source.get("status") != "FROZEN_BEFORE_CONFIRMATION_PREDICTION_OR_LABEL_ACCESS" or source.get("n") != 300:
        raise RuntimeError("source confirmation manifest is not the frozen 300")
    rows = [{
        "qid": item["qid"], "question": item["question"], "source_question_type": "",
        "source_level": "", "dataset": "2wiki", "runtime_gold_access": False,
    } for item in source["items"]]
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    if QUESTIONS.exists() and QUESTIONS.read_text() != payload:
        raise RuntimeError("immutable confirmation questions differ")
    if not QUESTIONS.exists():
        QUESTIONS.parent.mkdir(parents=True, exist_ok=True)
        tmp = QUESTIONS.with_suffix(".tmp"); tmp.write_text(payload); tmp.replace(QUESTIONS)
    reference = json.loads(REFERENCE.read_text())
    config = {
        "status": "QUESTION_ONLY_FROZEN_FOR_CLEAN_RETRIEVAL",
        "n": 300, "dataset": "2wiki", "questions_path": str(QUESTIONS),
        "questions_sha256": sha(QUESTIONS), "source_manifest": str(MANIFEST),
        "source_manifest_sha256": sha(MANIFEST), "corpus_protocol": reference["corpus_protocol"],
        "fixed_graph_sha256": reference["fixed_graph_sha256"],
        "fields_opened": ["qid", "question", "question_anchor_keys", "anchor_component_id"],
        "gold_support_or_context_decoded": False, "runtime_gold_access": False,
    }
    atomic(RUN / "frozen_confirmation300_clean_manifest.json", config)
    return config, rows


def configure() -> None:
    def cohort(dataset: str):
        if dataset != "2wiki": raise ValueError(dataset)
        return prepare_questions()

    def runtime(dataset: str):
        if dataset != "2wiki": raise ValueError(dataset)
        return RUNTIME

    clean.cohort = cohort
    clean.runtime = runtime
    clean.DATA = {"2wiki": clean.DATA["2wiki"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["prepare", "embed", "retrieve", "reader"])
    parser.add_argument("--gpu", type=int, default=1)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=4)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(); prepare_questions(); RUNTIME.parent.mkdir(parents=True, exist_ok=True); configure()
    if args.phase == "prepare": print(json.dumps(clean.prepare("2wiki"), ensure_ascii=False, indent=2))
    elif args.phase == "embed": clean.embed_queries(args.gpu)
    elif args.phase == "retrieve": clean.retrieve("2wiki", args.shard, args.shards)
    else: clean.readers("2wiki", args.workers)


if __name__ == "__main__":
    main()
