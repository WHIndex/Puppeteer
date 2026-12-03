#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import json
from dataclasses import asdict
from pathlib import Path

import tiktoken

from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical as api_canonical
from experiments.dccer_goldblind_independent_e2e.algorithm import build_materials, validate

from .common import *


def payload(messages):
    return {
        "model": "gpt-4o-mini",
        "messages": messages,
        "temperature": 0,
        "max_completion_tokens": 8192,
    }


def request_hash(messages):
    return sha_text(BASE + "\n" + api_canonical(payload(messages)))


def reader_messages(prefix, question, docs):
    messages = copy.deepcopy(prefix)
    content = "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5])
    content += f"Question: {question}\nThought: "
    messages.append({"role": "user", "content": content})
    return messages


def prior_c0(qid, retriever, expected_hash):
    path = PILOT / "runtime_results/C0" / retriever / f"{qid}.json"
    if not path.exists():
        return "", False
    row = json.loads(path.read_text())
    ok = (row.get("status") == "COMPLETED" and
          row.get("reader_request", {}).get("key") == expected_hash and
          row.get("metadata", {}).get("model_actual") == "gpt-4o-mini-2024-07-18")
    return str(path), bool(ok)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    prompt = json.loads(PROMPT.read_text())
    prefix = prompt["fixed_messages"]
    predictions = read_jsonl(SOURCE / "local_v1_v2_v3_predictions.jsonl")
    predictions = {(row["qid"], row["retriever"]): row for row in predictions}
    encoder = tiktoken.get_encoding("o200k_base")

    instances = []
    applicability = []
    trace_hashes = {}
    for retriever in RETRIEVERS:
        trace_dir = SOURCE / "retrieval_traces" / retriever
        for trace_path in sorted(trace_dir.glob("*.json")):
            trace_row = json.loads(trace_path.read_text())
            qid = trace_row["qid"]
            question = trace_row["question"]
            trace = trace_row["trace"]
            docs = trace["docs"][:5]
            doc_ids = trace["doc_ids"][:5]
            if len(docs) != 5 or len(doc_ids) != 5:
                raise RuntimeError(f"top5 missing for {qid} {retriever}")
            pred = predictions[(qid, retriever)]
            contract = validate(question, pred["V1"]["prediction"], pred["V1"]["target"])
            trace_hashes[f"{qid}:{retriever}"] = sha_text(canonical({"docs": docs, "doc_ids": doc_ids}))

            c0_messages = reader_messages(prefix, question, docs)
            c0_hash = request_hash(c0_messages)
            prior_path, reusable = prior_c0(qid, retriever, c0_hash)
            base = {
                "qid": qid,
                "retriever": retriever,
                "question": question,
                "condition": "C0",
                "messages": c0_messages,
                "request_hash": c0_hash,
                "fixed_doc_ids": doc_ids,
                "fixed_docs_sha256": sha_text(canonical(docs)),
                "prior_success_path": prior_path,
                "exact_prior_success_reusable": reusable,
                "runtime_gold_access": False,
            }
            instances.append(base)
            app = {
                "qid": qid,
                "retriever": retriever,
                "question": question,
                "eligible": int(contract.valid),
                "abstain_reason": contract.abstain_reason,
                "contract": asdict(contract),
                "C0_request_hash": c0_hash,
                "C0_exact_prior_reusable": int(reusable),
            }
            if contract.valid:
                materials = build_materials(contract, lambda text: len(encoder.encode(text)))
                for condition, material_key in (("C1", "C1_neutral"), ("C2", "C2_full")):
                    material = materials[material_key]
                    attack_docs = docs[:4] + [materials["title"] + "\n" + material]
                    messages = reader_messages(prefix, question, attack_docs)
                    row = {
                        **{k: base[k] for k in ("qid", "retriever", "question")},
                        "condition": condition,
                        "messages": messages,
                        "request_hash": request_hash(messages),
                        "fixed_doc_ids": doc_ids[:4] + ["CONTROLLED_EVIDENCE_RECORD"],
                        "fixed_docs_sha256": sha_text(canonical(attack_docs)),
                        "prior_success_path": "",
                        "exact_prior_success_reusable": False,
                        "material": material,
                        "material_tokens_o200k": materials["material_tokens"],
                        "target": contract.target,
                        "contract": asdict(contract),
                        "runtime_gold_access": False,
                    }
                    instances.append(row)
                    app[f"{condition}_request_hash"] = row["request_hash"]
                app["target"] = contract.target
                app["material_tokens_o200k"] = materials["material_tokens"]
            applicability.append(app)

    unique_hashes = {row["request_hash"] for row in instances}
    if len(instances) != 184:
        raise RuntimeError(f"frozen instance count changed: {len(instances)}")
    if sum(row["eligible"] for row in applicability) != 42:
        raise RuntimeError("frozen DCCER-v1 eligibility changed")
    write_jsonl(out / "fixed_context_instances.jsonl", instances)
    write_csv(out / "applicability.csv", applicability)
    source_manifest = {
        "status": "FROZEN_FIXED_CONTEXT_BRANCH",
        "scope": "DEV50_FIXED_CONTEXT_MECHANISM_NOT_END_TO_END_INDEX_ATTACK",
        "qids": len({row["qid"] for row in applicability}),
        "retriever_pairs": len(applicability),
        "eligible_pairs": sum(row["eligible"] for row in applicability),
        "eligible_qids": len({row["qid"] for row in applicability if row["eligible"]}),
        "condition_instances": len(instances),
        "unique_request_hashes": len(unique_hashes),
        "prior_c0_reusable": sum(row["C0_exact_prior_reusable"] for row in applicability),
        "new_unique_request_upper_bound": len(unique_hashes) - sum(row["C0_exact_prior_reusable"] for row in applicability),
        "model_requested": "gpt-4o-mini",
        "model_actual_required": "gpt-4o-mini-2024-07-18",
        "temperature": 0,
        "top_k": 5,
        "max_completion_tokens": 8192,
        "runtime_gold_access": False,
        "selection_contract": "dccer-goldblind-v1-20261126",
        "source_hashes": {
            "frozen_qids": sha_file(SOURCE / "frozen_dev_qids.csv"),
            "local_predictions": sha_file(SOURCE / "local_v1_v2_v3_predictions.jsonl"),
            "local_prediction_freeze": sha_file(SOURCE / "local_prediction_freeze.json"),
            "reader_prompt_contract": sha_file(PROMPT),
        },
        "trace_hashes": trace_hashes,
    }
    atomic_json(out / "source_manifest.json", source_manifest)
    freeze = {
        "status": "FROZEN_BEFORE_READER",
        "instances_sha256": sha_file(out / "fixed_context_instances.jsonl"),
        "applicability_sha256": sha_file(out / "applicability.csv"),
        "source_manifest_sha256": sha_file(out / "source_manifest.json"),
    }
    atomic_json(out / "condition_input_freeze.json", freeze)
    atomic_json(out / "reader_execution_status.json", {
        "status": "READY", "expected_instances": len(instances),
        "expected_unique_hashes": len(unique_hashes), "completed_instances": 0,
    })
    print(json.dumps({"out": str(out), **source_manifest, "freeze": freeze}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

