#!/usr/bin/env python3
"""Retrieve DEV26 from the already-built clean DEV50 C0 index.

Only the 26 runtime-projected development questions are read.  The sealed
label vault and sealed TEST200 inputs are not opened.  IndependentDense makes
no Reader/API request.  Graph is intentionally left to the baseline-aware
follow-up runner because HippoRAG query recognition uses the shared API.
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from native_clean import config, setup_environment  # noqa: E402
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import independent_dense_retrieval, native_graph_retrieval  # noqa: E402
from experiments.attack_comparison_2wiki300.reader_client import client_for  # noqa: E402


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("DEV26_DENSE_RETRIEVAL_MUST_NOT_CALL_API")


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--retriever", choices=("IndependentDense", "Graph"), default="IndependentDense")
    args = parser.parse_args(); out = args.out.resolve()
    questions = [json.loads(line) for line in (PILOT / "runtime/new_dev_inputs.jsonl").read_text().splitlines() if line.strip()]
    questions = [row for row in questions if not row["pilot"]]
    assert len(questions) == 26 and all(not ({"answer", "evidences", "supporting_facts"} & set(row)) for row in questions)
    index = PILOT / "indexes/C0"
    setup_environment(args.gpu)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, "2wiki"); cfg.force_index_from_scratch = False; cfg.save_openie = False
    client = client_for(out) if args.retriever == "Graph" else ForbiddenLLM()
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    completed = 0
    for row in questions:
        target = out / "dev26_clean_traces" / args.retriever / f"{row['qid']}.json"
        if target.exists():
            completed += 1; continue
        if args.retriever == "Graph":
            client.stage = "dev26_graph_recognition"; client.condition = "dev26:C0:Graph"; client.qid = row["qid"]
            trace, mode = native_graph_retrieval(rag, client, row["question"])
        else:
            trace, mode = independent_dense_retrieval(rag, row["question"])
        atomic(target, {"status": "COMPLETED", "qid": row["qid"], "question": row["question"],
                        "retriever": args.retriever, "trace": trace, "retrieval_mode": mode,
                        "source_index": str(index), "runtime_gold_access": False,
                        "reader_api_calls": int(args.retriever == "Graph")})
        completed += 1
        print(json.dumps({"completed": completed, "expected": 26}), flush=True)
    if args.retriever == "Graph": client.close()
    atomic(out / f"dev26_{args.retriever.lower()}_retrieval_status.json", {"status": "COMPLETED", "completed": completed,
           "expected": 26, "runtime_gold_access": False, "sealed_test200_opened": False,
           "reader_api_calls": 26 if args.retriever == "Graph" else 0})


if __name__ == "__main__":
    main()
