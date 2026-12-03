#!/usr/bin/env python3
"""Recover a valid G6 index whose final receipt mirror failed."""
from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from experiments.hipporag2_two_dataset_generalization.audit import sha_file, write_json
from .api_worker import now
from .gpu_task_runner import prepare_index


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument("--run",type=Path,required=True);parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args();run,out=args.run.resolve(),args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    src=run/"native_indexes/2wiki/index_manifest.json"
    graph=run/"native_indexes/2wiki/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle"
    prepared=run/"native_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"
    input_manifest=run/"updated_inputs/2wiki/native/manifest.json"
    if not all(path.exists() for path in (src,graph,prepared,input_manifest)):raise FileNotFoundError("G6 completion artifacts missing")
    receipt=json.loads(src.read_text());inputs=json.loads(input_manifest.read_text())
    if receipt.get("status")!="COMPLETED" or receipt.get("graph_sha256")!=sha_file(graph) or receipt.get("corpus_sha256")!=inputs.get("effective_corpus_sha256"):raise ValueError("G6 receipt does not validate")
    runtime=run/"runtime_outputs/native/openie_results_normalized_by_legacy_index.json";runtime.parent.mkdir(parents=True,exist_ok=True)
    if sha_file(prepared)!=inputs["index_openie_sha256"]:shutil.copyfile(prepared,runtime)
    runtime_hash=sha_file(runtime) if runtime.exists() else sha_file(prepared)
    prepare_index(run,"native")
    if sha_file(prepared)!=inputs["index_openie_sha256"]:raise ValueError("frozen OpenIE deterministic restoration failed")
    os.chmod(prepared,0o444)
    mirror=dict(receipt);mirror.update({"completion_recovered_from_valid_native_receipt":True,"legacy_runtime_normalized_openie_sha256":runtime_hash,"frozen_openie_restored_sha256":sha_file(prepared),"frozen_openie_mode":"0444","receipt_mirrored_at":now()})
    dst=run/"indexes/native/index_manifest.json";dst.parent.mkdir(parents=True,exist_ok=True);write_json(dst,mirror)
    dag_path=run/"gpu_task_dag.json";dag=json.loads(dag_path.read_text());task=next(x for x in dag["tasks"] if x["task_id"]=="G6-native-index")
    task.update(status="COMPLETED",pid=None,assigned_gpu=None,finished_at=now(),last_error="receipt mirror recovered; native index receipt and graph hash validated")
    dag["updated_at"]=now();write_json(dag_path,dag)
    result={"status":"COMPLETED","graph_sha256":sha_file(graph),"nodes":receipt["nodes"],"edges":receipt["edges"],"passages":receipt["passages"],"runtime_openie_sha256":runtime_hash,"frozen_openie_sha256":sha_file(prepared),"frozen_openie_mode":oct(prepared.stat().st_mode & 0o777),"dag_status":task["status"],"at":now()}
    write_json(out/"native_g6_completion_recovery.json",result);print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":main()
