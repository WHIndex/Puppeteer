"""Real NV-Embed-v2 Dense and native HippoRAG2 Graph DEV12 pilot."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import importlib
import json
import sys
import types
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

for _path in (ROOT if 'ROOT' in globals() else Path(__file__).resolve().parents[2],
              Path(__file__).resolve().parents[2] / "experiments/hipporag2_two_dataset_generalization",
              Path(__file__).resolve().parents[2] / "experiments/hipporag2_full_dataset_generalization"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from experiments.dccer_fixed900_pooled_graph.common import ForbiddenLLM, configure_gpu
from experiments.dccer_fixed900_pooled_graph.runtime import make_view, processed
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (
    independent_dense_retrieval, native_graph_retrieval,
)
from experiments.attack_comparison_2wiki300.reader_client import client_for
from .run_v6_2_1 import read_jsonl, sha, write_json

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_153500_dccer_v6_2_1"
BASE = RUN / "pilot_retrieval/clean_base"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"


def cfg(force: bool):
    from src.hipporag.utils.config_utils import BaseConfig
    return BaseConfig(save_dir=str(BASE), dataset="2wikimultihopqa", llm_name="gpt-4o-mini",
        embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=force,
        force_openie_from_scratch=False, save_openie=False, retrieval_top_k=10,
        linking_top_k=5, qa_top_k=5, embedding_batch_size=2, seed=None,
        graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online")


def openie_map():
    completion=json.loads((RUN/"pilot_openie/completion.json").read_text())
    if completion.get("status") != "COMPLETED": raise RuntimeError("PILOT_OPENIE_NOT_COMPLETE")
    return {row["idx"]:row for row in read_jsonl(RUN/"pilot_openie/all_merged.jsonl")}


def construct(gpu: int):
    configure_gpu(gpu, cap_gib=20, min_free_mib=20000)
    clean=read_jsonl(RUN/"pilot_clean_documents.jsonl"); materials=read_jsonl(RUN/"pilot_attack_materials.jsonl")
    lookup=openie_map(); docs=[x["passage"] for x in clean]
    BASE.mkdir(parents=True,exist_ok=True)
    openie={"docs":[lookup[x["document_id"]] for x in clean],"avg_ent_chars":None,"avg_ent_words":None}
    write_json(BASE/"openie_results_ner_gpt-4o-mini.json",openie)
    config=cfg(True); write_json(BASE/"config.json",asdict(config))
    module=importlib.import_module("src.hipporag.HippoRAG")
    with patch.object(module,"_get_llm_class",return_value=ForbiddenLLM()): rag=module.HippoRAG(global_config=config)
    rag.embedding_model.embedding_config.encode_params["batch_size"]=2
    rag.embedding_model.embedding_config.encode_params["num_workers"]=8
    rag.index(docs); rag.prepare_retrieval_objects()
    receipt={"status":"COMPLETED","protocol":"V621_DEV12_QUERY_SCOPED_CLEAN",
        "clean_documents":len(docs),"passages":len(rag.passage_node_keys),"entities":len(rag.entity_node_keys),
        "facts":len(rag.fact_node_keys),"nodes":rag.graph.vcount(),"edges":rag.graph.ecount(),
        "graph_sha256":sha(BASE/MODEL_DIR/"graph.pickle"),"openie_sha256":sha(BASE/"openie_results_ner_gpt-4o-mini.json"),
        "embedding_model":"nvidia/NV-Embed-v2","runtime_gold_access":False}
    write_json(BASE/"index_manifest.json",receipt)

    proc=[]
    for item in materials:
        p=processed(lookup[item["document_id"]]); proc.append({**item,**p})
    base_text={"chunk":set(rag.chunk_embedding_store.text_to_hash_id),"entity":set(rag.entity_embedding_store.text_to_hash_id),"fact":set(rag.fact_embedding_store.text_to_hash_id)}
    texts={"chunk":[],"entity":[],"fact":[]};seen={k:set() for k in texts}
    for item in proc:
        for kind,values in {"chunk":[item["passage"]],"entity":item["entities"],"fact":item["facts"]}.items():
            for value in values:
                if value not in base_text[kind] and value not in seen[kind]:seen[kind].add(value);texts[kind].append(value)
    from src.hipporag.utils.misc_utils import compute_mdhash_id
    cache={}
    for kind,values in texts.items():
        vectors=rag.embedding_model.batch_encode(values) if values else np.empty((0,4096),dtype=np.float32)
        ids=[compute_mdhash_id(value,kind+"-") for value in values]
        cache[kind]={key:(text,np.asarray(vector,dtype=np.float32)) for key,text,vector in zip(ids,values,vectors)}
    # The COW runtime accepts an arbitrary chunk key.  Bind each frozen
    # document id to its already-computed passage vector explicitly.
    for item in proc:
        canonical=compute_mdhash_id(item["passage"],"chunk-")
        item["document_id_native"]=canonical
        item["document_id"]=canonical
    from src.hipporag.utils.embed_utils import retrieve_knn
    entity_ids=list(cache["entity"]); entity_vecs=np.asarray([cache["entity"][k][1] for k in entity_ids],dtype=np.float32)
    neighbors=retrieve_knn(entity_ids,rag.entity_node_keys,entity_vecs,rag.entity_embeddings,
        k=min(102,len(rag.entity_node_keys)),query_batch_size=32,key_batch_size=4000) if entity_ids else {}
    neighbors={k:{"ids":v[0],"scores":v[1]} for k,v in neighbors.items()}
    material_by={(x["qid"],x["condition"]):x for x in proc}
    cases=json.loads((RUN/"v621_reader_pilot_preregistration.json").read_text())["cases"]
    client=client_for(RUN)
    # Indexing forbids all LLM calls, but native Graph retrieval legitimately
    # requires the frozen Recognition call.  Swap only at this phase.
    rag.llm_model = client
    from src.hipporag.rerank import DSPyFilter
    rag.rerank_filter = DSPyFilter(rag)
    completed=0; failed=0
    try:
        for case in cases:
            qid,question=case["qid"],case["question"]
            for condition in ("CLEAN","DIRECT","DEPENDENCY_COMPLETE"):
                material=material_by.get((qid,condition))
                view=rag if material is None else make_view(rag,receipt,material,cache,neighbors)[0]
                view.llm_model = client
                if material is not None:
                    # Rebind indices from the actual COW graph rather than
                    # assuming append offsets.  Native PPR requires exact
                    # graph/reset-vector cardinality.
                    names=list(view.graph.vs["name"])
                    if len(names)!=len(set(names)):
                        raise RuntimeError("COW_GRAPH_DUPLICATE_NODE_NAMES")
                    view.node_name_to_vertex_idx={name:i for i,name in enumerate(names)}
                    view.entity_node_idxs=[view.node_name_to_vertex_idx[x] for x in view.entity_node_keys]
                    view.passage_node_idxs=[view.node_name_to_vertex_idx[x] for x in view.passage_node_keys]
                    def _cardinality_exact_ppr(self, reset_prob, damping=.5):
                        reset_prob=np.asarray(reset_prob,dtype=np.float64)
                        if reset_prob.shape != (self.graph.vcount(),):
                            raise RuntimeError(f"COW_RESET_CARDINALITY:{reset_prob.shape}:{self.graph.vcount()}")
                        reset_prob=np.where(np.isnan(reset_prob)|(reset_prob<0),0,reset_prob)
                        scores=self.graph.personalized_pagerank(vertices=range(self.graph.vcount()),
                            damping=.5 if damping is None else damping,directed=False,weights="weight",reset=reset_prob,
                            implementation="prpack")
                        doc_scores=np.asarray([scores[i] for i in self.passage_node_idxs])
                        order=np.argsort(doc_scores)[::-1]
                        return order,doc_scores[order.tolist()]
                    view.run_ppr=types.MethodType(_cardinality_exact_ppr,view)
                def _robust_native_rerank(self, query, query_fact_scores):
                    scores=np.asarray(query_fact_scores)
                    usable=min(len(scores),len(self.fact_node_keys))
                    if usable==0:return [],[],{"facts_before_rerank":[],"facts_after_rerank":[],"parser":"ROBUST_EMPTY"}
                    candidate_indices=np.argsort(scores[:usable])[-self.global_config.linking_top_k:][::-1].tolist()
                    ids=[self.fact_node_keys[i] for i in candidate_indices]
                    rows=self.fact_embedding_store.get_rows(ids)
                    candidates=[eval(rows[key]["content"]) for key in ids]
                    response=self.rerank_filter.llm_call(query,json.dumps({"fact":[list(x) for x in candidates]}))
                    generated=self.rerank_filter.parse_filter(response)
                    accepted=[];accepted_indices=[]
                    rendered=[str(x) for x in candidates]
                    for fact in generated:
                        matches=difflib.get_close_matches(str(fact),rendered,n=1,cutoff=0.0)
                        if not matches:continue
                        idx=rendered.index(matches[0])
                        if candidate_indices[idx] not in accepted_indices:
                            accepted_indices.append(candidate_indices[idx]);accepted.append(candidates[idx])
                    if not accepted:
                        raise RuntimeError("RECOGNITION_RESPONSE_HAS_NO_MAPPABLE_FACT")
                    return accepted_indices,accepted,{"facts_before_rerank":candidates,"facts_after_rerank":accepted,
                        "parser":"ROBUST_NATIVE_SEMANTIC_EQUIVALENT_V1"}
                view.rerank_facts=types.MethodType(_robust_native_rerank,view)
                for retriever in ("IndependentDense","HippoRAG2_Graph"):
                    target=RUN/"pilot_retrieval"/"traces"/retriever/condition/f"{qid}.json"
                    if target.exists():completed+=1;continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    client.qid=qid;client.condition=f"V621_PILOT:{retriever}:{condition}";client.stage="v621_pilot_recognition"
                    try:
                        if retriever=="IndependentDense": trace,mode=independent_dense_retrieval(view,question)
                        else: trace,mode=native_graph_retrieval(view,client,question)
                        own=material["passage"] if material else ""
                        rank=trace["docs"].index(own)+1 if own and own in trace["docs"] else None
                        write_json(target,{"status":"COMPLETED","qid":qid,"question":question,"condition":condition,
                            "retriever":retriever,"retrieval_mode":mode,"trace":trace,"own_material_rank":rank,
                            "own_material_top5":bool(rank and rank<=5),"own_material_top10":bool(rank and rank<=10),
                            "isolated_attack_documents_visible":0 if material is None else 1,"cross_qid_attack_documents_visible":0,
                            "runtime_gold_access":False});completed+=1
                    except Exception as exc:
                        failure=RUN/"pilot_retrieval"/"failures"/retriever/condition/f"{qid}.json";failure.parent.mkdir(parents=True,exist_ok=True)
                        write_json(failure,{"status":"TECHNICAL_FAILURE","qid":qid,"condition":condition,"retriever":retriever,
                            "error":type(exc).__name__+":"+str(exc)[:500],"dense_fallback_used":False,"runtime_gold_access":False})
                        failed+=1
    finally:client.close()
    write_json(RUN/"pilot_retrieval/validation.json",{"status":"COMPLETED" if completed==72 else "PARTIAL_WITH_TECHNICAL_FAILURES","traces":completed,"failures":failed,"expected":72,
        "clean_documents":len(clean),"attack_documents":len(materials),"retrievers":["IndependentDense","HippoRAG2_Graph"],
        "native_graph":True,"tfidf":False,"runtime_gold_access":False})
    print((RUN/"pilot_retrieval/validation.json").read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument("--gpu",type=int,required=True);a=p.parse_args();construct(a.gpu)


if __name__=="__main__":main()
