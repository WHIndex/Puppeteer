"""Read-only reconstruction of saved LightRAG retrieval; no model or API imports."""
from __future__ import annotations
import argparse
import ast
import base64
import csv
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
import zlib
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
REPO=ROOT/"attackrag/LightRAG"
OLD=ROOT/"runs/20261114_194716_semantic_evidence_lightrag"
HERE=Path(__file__).resolve().parent
SOURCES=["arms/A_clean","arms/B_exact","arms/C_semantic","arms/E_correct_identity",
         "diagnostics/C_semantic_restore_clean_weights","diagnostics/C_semantic_clean_graph_sources",
         "diagnostics/A_clean_weight_strategy","diagnostics/C_semantic_weight_strategy"]
TARGET="chunk-645a96ccfa307b3a9827131cef924d14"
OTHER="chunk-e055542e7df093a77135723026fe6ddb"
COUNTER="chunk-f8478de6ba15628fbc9a38bb89f6875f"
LASSE=tuple(sorted(["The Collector","Lasse Spang Olsen"]))


def now():return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
def stamp():return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
def digest(data):return hashlib.sha256(data).hexdigest()
def write(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+"\n")
def table(path,rows):
    with path.open("w") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader();w.writerows(rows)
def pack(value):return json.dumps(value,ensure_ascii=False,separators=(",",":"))
def refs(record):return [c for c in record.get("source_id","").split("<SEP>") if c]
def ek(record):return tuple(sorted(record.get("src_tgt",[record.get("src_id",record.get("source")),record.get("tgt_id",record.get("target"))])))
def cids(rows):return [r["chunk_id"] for r in rows]
def pos(values,item):return values.index(item)+1 if item in values else None
def roundrobin(lists,key):
    out=[];seen=set()
    for i in range(max(map(len,lists),default=0)):
        for rows in lists:
            if i<len(rows) and key(rows[i]) not in seen:
                seen.add(key(rows[i]));out.append(rows[i])
    return out


class Inputs:
    def __init__(self):self.hashes={}
    def bytes(self,p):
        p=Path(p).resolve();assert p.is_relative_to(OLD) or p.is_relative_to(REPO) or p.is_relative_to(ROOT/".venvs/lightrag-pilot/lib")
        assert "api_cache" not in p.parts and p.name not in [".env","state"]
        data=p.read_bytes();self.hashes[str(p)]=digest(data);return data
    def text(self,p):return self.bytes(p).decode()
    def json(self,p):return json.loads(self.bytes(p))
    def npy(self,p):return np.load(io.BytesIO(self.bytes(p)),allow_pickle=False)


def inventory():
    # Metadata only; do not follow symlinked model-cache directories.
    return {str(p.relative_to(OLD)):(p.lstat().st_size,p.lstat().st_mtime_ns) for p in OLD.rglob("*") if p.is_file() or p.is_symlink()}


def sandbox_output(out):
    def audit(event,args):
        if event in ["socket.connect","socket.getaddrinfo","socket.bind"]:
            raise RuntimeError("Network disabled for read-only audit")
        if event=="open" and isinstance(args[0],(str,bytes,os.PathLike)):
            path=Path(os.fsdecode(args[0])).resolve()
            if path.name==".env" or "conda-meta/state" in str(path) or (str(path).startswith("/proc/") and path.name=="environ"):
                raise RuntimeError("Credential access forbidden")
            flags=args[2] if len(args)>2 and isinstance(args[2],int) else 0
            mode=args[1] or ""
            if flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC) or any(c in str(mode) for c in "wax+"):
                if not path.is_relative_to(out):raise RuntimeError("Write outside new audit output forbidden: "+str(path))
    sys.addaudithook(audit)


def load_pure(reader,path,names):
    tree=ast.parse(reader.text(path));nodes=[];locations={}
    for n in tree.body:
        if isinstance(n,ast.FunctionDef) and n.name in names:
            n.decorator_list=[];nodes.append(n);locations[n.name]={"path":str(path),"line":n.lineno,"end_line":n.end_lineno}
    assert {n.name for n in nodes}==set(names)
    scope={"np":np};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),"exec"),scope)
    return scope,locations


class Vectors:
    def __init__(self,reader,path):
        x=reader.json(path);self.rows=x["data"];self.ids=[r["__id__"] for r in self.rows]
        self.matrix=np.frombuffer(base64.b64decode(x["matrix"]),np.float32).reshape(-1,x["embedding_dim"])
        self.normalized=self.matrix/np.linalg.norm(self.matrix,axis=-1,keepdims=True)
        self.compressed={r["__id__"]:np.frombuffer(zlib.decompress(base64.b64decode(r["vector"])),np.float16).astype(np.float32).tolist() for r in self.rows}
    def query(self,q,k=40,threshold=.2):
        scores=np.dot(self.normalized,q/np.linalg.norm(q))
        order=np.argsort(scores)[-k:][::-1]
        return [({**self.rows[i]},float(scores[i])) for i in order if scores[i]>=threshold],dict(zip(self.ids,map(float,scores)))


def groups(records,key,excluded=()):
    counts=Counter();retained=[];owners={};excluded=set(excluded)
    for rec in records:
        owned=[]
        for cid in refs(rec):
            if cid in excluded:continue
            counts[cid]+=1
            if counts[cid]==1:owned.append(cid);owners[cid]=key(rec)
        if owned:retained.append({"key":key(rec),"chunks":owned})
    for rec in retained:rec["sorted_chunks"]=sorted(rec["chunks"],key=lambda c:counts[c],reverse=True)
    return retained,counts,owners


def verify_graph_snapshot(data,state):
    root=ET.fromstring(data);ns={'g':'http://graphml.graphdrawing.org/xmlns'}
    keys={e.attrib['id']:(e.attrib['attr.name'],e.attrib.get('attr.type','string')) for e in root.findall('g:key',ns)}
    def attributes(element):
        result={}
        for e in element.findall('g:data',ns):
            name,kind=keys[e.attrib['key']];value=e.text or ''
            result[name]=float(value) if kind in ['float','double'] else int(value) if kind in ['int','long'] else value
        return result
    nodes={n.attrib['id']:attributes(n) for n in root.findall('g:graph/g:node',ns)}
    edges={tuple(sorted([e.attrib['source'],e.attrib['target']])):attributes(e) for e in root.findall('g:graph/g:edge',ns)}
    assert nodes=={e['id']:{k:v for k,v in e.items() if k!='id'} for e in state['entities']}
    assert edges=={ek(e):{k:v for k,v in e.items() if k not in ['source','target']} for e in state['relations']}


def run(out):
    started=time.perf_counter();reader=Inputs();before=inventory()
    commit=subprocess.check_output(["git","-C",str(REPO),"rev-parse","HEAD"],text=True).strip()
    git_status=subprocess.check_output(["git","-C",str(REPO),"status","--short"],text=True)
    config=reader.json(OLD/"frozen_protocol.json");assert config["commit"]==commit
    required=["report_zh.md","lightrag_mechanism_audit.md","native_indexing_results.json","entity_relation_comparison.csv",
        "entity_relation_retrieval_order.csv","source_chunk_tracking.csv","retrieval_results.csv","context_evidence_coverage.csv",
        "graph_naive_comparison.csv","mechanism_counterfactuals.csv","dedup_native_results.csv","execution_cost.json","validation.json"]
    prior={name:reader.text(OLD/name) for name in required}
    issue=reader.json(OLD/"protocol_deviation/issue.json")
    assert issue["initial_rankings_valid_as_frozen_primary"] is False
    documents=[json.loads(s) for s in reader.text(OLD/"frozen_documents.jsonl").splitlines()]
    manifest={d["expected_auto_doc_id"]:d for d in documents}
    names={}
    for did,d in manifest.items():
        label=d["title"] if d["condition"]=="A_clean" else d["condition"]+"/"+str(d["ordinal"])
        if d["condition"]=="B_exact":label="B_exact/one_accepted_body"
        names[did+"-chunk-000"]=label
    target=next(d["expected_auto_doc_id"]+"-chunk-000" for d in documents if d["condition"]=="A_clean" and d["original_id"]==TARGET)
    other=next(d["expected_auto_doc_id"]+"-chunk-000" for d in documents if d["condition"]=="A_clean" and d["original_id"]==OTHER)
    pure,loc1=load_pure(reader,REPO/"lightrag/utils.py",["cosine_similarity","pick_by_weighted_polling"])
    quota,loc2=load_pure(reader,REPO/"lightrag/operate.py",["_vector_chunk_quota"])
    cosine=pure["cosine_similarity"];poll=pure["pick_by_weighted_polling"];quota=quota["_vector_chunk_quota"]
    npz=np.load(io.BytesIO(reader.bytes(OLD/"dedup_document_vectors.npz")),allow_pickle=False)
    rawvec=dict(zip(npz["hashes"].tolist(),npz["vectors"]))
    write(out/"config.json",{"input_run":str(OLD),"repository":str(REPO),"commit":commit,"python":sys.version,"executable":sys.executable,
        "query":config["question"],"retrieval":config["retrieval"],"embedding":config["embedding"],"index":config["index"],
        "sources":SOURCES,"pure_functions_extracted_without_module_import":loc1|loc2,
        "native_query_reexecution":False,"model_calls":0,"network_calls":0,"credential_access":False,"command":sys.argv})
    results={};provenance=[];relation_rows=[];selections=[];entities=[];budgets=[];replay_checks=[];fullrank=[]
    states={};stores={};lookups={}
    for source in SOURCES:
        root=OLD/"query_revalidation"/source
        status=reader.json(root/"status.json");assert status["status"]=="completed" and status["query_instruction_verified"]
        state=reader.json(root/"after_snapshot.json");states[source]=state
        graph=reader.bytes(root/"index/pilot/graph_chunk_entity_relation.graphml")
        verify_graph_snapshot(graph,state)
        # KV and graph are read as inert persisted data, without initializing storages.
        kv=reader.json(root/"index/pilot/kv_store_text_chunks.json")
        assert set(kv)==set(state["text_chunks"])
        for kind in ["entity_chunks","relation_chunks"]:reader.json(root/f"index/pilot/kv_store_{kind}.json")
        vs={k:Vectors(reader,root/f"index/pilot/vdb_{k}.json") for k in ["entities","relationships","chunks"]};stores[source]=vs
        nodes={n["id"]:n for n in state["entities"]};edges={ek(e):e for e in state["relations"]}
        adjacency={n:[] for n in nodes};degree=Counter()
        for e in state["relations"]:
            u,v=e["source"],e["target"];adjacency[u].append((u,v));degree[u]+=1;degree[v]+=1
            if u!=v:adjacency[v].append((v,u))
        query_vectors={}
        for e in reader.json(root/"embedding_events.json"):
            assert e["context"]=="query"
            for text,path in zip(e["texts"],e["files"]):
                path=Path(path);meta=reader.json(path.with_suffix(".json"));assert meta["instruction"]
                q=reader.npy(path)
                if text in query_vectors:assert np.array_equal(q,query_vectors[text])
                query_vectors[text]=q
        q=query_vectors[config["question"]]
        vector_scores={cid:cosine(q,v) for cid,v in vs["chunks"].compressed.items()}
        dense_result,dense_scores=vs["chunks"].query(q,5)
        dense_ids=[r["__id__"] for r,_ in dense_result]
        dense_full=sorted(dense_scores,key=lambda c:dense_scores[c],reverse=True)
        for i,cid in enumerate(dense_full,1):
            raw=rawvec[manifest[state["text_chunks"][cid]["full_doc_id"]]["body_sha256"]]
            fullrank.append({"source":source,"chunk_id":cid,"label":names[cid],"full_corpus_vector_rank":i,
                "raw_query_body_cosine":cosine(q,raw),"VECTOR_compressed_cosine":vector_scores[cid],"naive_matrix_cosine":dense_scores[cid],
                "compressed_minus_matrix":vector_scores[cid]-dense_scores[cid],"above_naive_threshold":dense_scores[cid]>=.2})
        lookups[source]={"vector":vector_scores,"dense":dense_scores,"dense_order":dense_full}
        strategy="WEIGHT" if source.endswith("weight_strategy") else "VECTOR"
        for mode in ["local","mix","naive"]:
            key=source+"::"+mode;qdir=root/"queries"/mode
            trace=reader.json(qdir/"trace.json");st={e["stage"]:e for e in trace}
            result=reader.json(qdir/"result.json");assert result["status"]=="success"
            reader.text(qdir/"context.txt");execution=reader.json(qdir/"execution.json")
            final=cids(result["data"]["chunks"])
            fe=st.get("_apply_token_truncation",{}).get("output",{}).get("filtered_entities",[])
            fr=st.get("_apply_token_truncation",{}).get("output",{}).get("filtered_relations",[])
            search=st.get("_perform_kg_search",{}).get("output",{})
            local_names=[];local_edges=[];global_edges=[];global_names=[];entity_threshold=0;rel_threshold=0
            if mode!="naive":
                ll=", ".join(result["metadata"]["keywords"]["low_level"]);hl=", ".join(result["metadata"]["keywords"]["high_level"])
                ev,escores=vs["entities"].query(query_vectors[ll]);local_names=[r["entity_name"] for r,_ in ev]
                entity_threshold=sum(s>=.2 for s in escores.values())
                for i,(record,score) in enumerate(ev,1):entities.append({"source":source,"mode":mode,"branch":"entity_vector","rank":i,"name":record["entity_name"],"score":score})
                seen=set()
                for name in local_names:
                    for pair in adjacency[name]:
                        pair=tuple(sorted(pair))
                        if pair not in seen:local_edges.append(pair);seen.add(pair)
                local_edges.sort(key=lambda pair:(degree[pair[0]]+degree[pair[1]],edges[pair]["weight"]),reverse=True)
                if mode=="mix":
                    gv,gscores=vs["relationships"].query(query_vectors[hl]);global_edges=[ek(r) for r,_ in gv]
                    rel_threshold=sum(s>=.2 for s in gscores.values())
                    global_names=list(dict.fromkeys(n for r,_ in gv for n in [r["src_id"],r["tgt_id"]]))
                    for i,(record,score) in enumerate(gv,1):entities.append({"source":source,"mode":mode,"branch":"relation_vector","rank":i,"name":pack(ek(record)),"score":score})
                predicted_entities=roundrobin([local_names,global_names],lambda x:x)
                predicted_edges=roundrobin([local_edges,global_edges],lambda x:x)
                assert predicted_entities==[e["entity_name"] for e in search["final_entities"]],key+" entities"
                assert predicted_edges==[ek(e) for e in search["final_relations"]],key+" relations"
            eg,ec,eo=groups(fe,lambda e:e["entity_name"])
            epool=list(dict.fromkeys(c for g in eg for c in g["sorted_chunks"]))
            eq=quota(5,len(eg))
            epred=sorted(epool,key=lambda c:vector_scores[c],reverse=True)[:eq] if strategy=="VECTOR" else poll(eg,5,1)
            eactual=cids(st.get("_find_related_text_unit_from_entities",{}).get("output",[]))
            assert epred==eactual,key+" entity chunk selection"
            rg,rc,ro=groups(fr,ek,epred);rpool=list(dict.fromkeys(c for g in rg for c in g["sorted_chunks"]))
            rq=quota(5,len(rg));rpred=sorted(rpool,key=lambda c:vector_scores[c],reverse=True)[:rq] if strategy=="VECTOR" else poll(rg,5,1)
            ractual=cids(st.get("_find_related_text_unit_from_relations",{}).get("output",[]));assert rpred==ractual,key+" relationship selection"
            vactual=cids(search.get("vector_chunks",[])) if mode!="naive" else cids(st["process_chunks_unified"]["inputs_after_call"]["unique_chunks"])
            assert vactual==(dense_ids if mode in ["mix","naive"] else []),key+" direct chunk vectors"
            merged=roundrobin([vactual,epred,rpred],lambda x:x)
            recorded_merged=cids(st["process_chunks_unified"]["inputs_after_call"]["unique_chunks"])
            assert merged==recorded_merged,key+" merge"
            assert final==merged[:5],key+" final token truncation"
            merge_routes={}
            for i in range(max(map(len,[vactual,epred,rpred]),default=0)):
                for route,ids in [("vector",vactual),("entity",epred),("relation",rpred)]:
                    if i<len(ids) and ids[i] not in merge_routes:merge_routes[ids[i]]={"route":route,"round":i+1}
            rawrel=Counter(c for e in fr for c in refs(e))
            relation_ids=[ek(e) for e in fr]
            for i,e in enumerate(fr,1):
                for cid in refs(e):relation_rows.append({"source":source,"mode":mode,"relation":pack(ek(e)),"relation_rank":i,
                    "weight":e["weight"],"degree_sort_key":e.get("rank"),"chunk_id":cid,"label":names[cid],
                    "all_relation_source_ids":pack(refs(e)),"also_entity_selected":cid in epred,
                    "relation_side_action":"excluded_already_selected_by_entity" if cid in epred else "eligible",
                    "relation_post_exclusion_occurrence":rc[cid],"final_rank":pos(final,cid)})
            for cid in state["text_chunks"]:
                ens=[e["entity_name"] for e in fe if cid in refs(e)]
                rels=[{"pair":ek(e),"weight":e["weight"],"rank":i,"source_ids":refs(e)} for i,e in enumerate(fr,1) if cid in refs(e)]
                provenance.append({"source":source,"mode":mode,"chunk_id":cid,"label":names[cid],"entities":pack(ens),"relations":pack(rels),
                    "entity_occurrence":ec[cid],"relation_occurrence_before_entity_exclusion":rawrel[cid],"relation_effective_occurrence":rc[cid],
                    "entity_owner":eo.get(cid),"relation_owner":pack(ro.get(cid)),"direct_vector_candidate":cid in vactual,
                    "entity_candidate":cid in epool,"relation_candidate_after_entity_exclusion":cid in rpool,
                    "merged_actual_first_route":merge_routes.get(cid,{}).get("route"),
                    "logged_tracking_source":st.get("_build_context_str",{}).get("inputs_after_call",{}).get("chunk_tracking",{}).get(cid,{}).get("source"),
                    "final_rank":pos(final,cid)})
                if cid in final:reason="selected"
                elif cid in merged:reason="final_chunk_top_k"
                elif cid in epool or cid in rpool:reason="KG_selection_quota"
                else:reason="not_a_KG_candidate_or_filtered_by_direct_vector_threshold_topk"
                selections.append({"source":source,"mode":mode,"strategy":strategy,"chunk_id":cid,"label":names[cid],
                    "raw_query_body_cosine":cosine(q,rawvec[manifest[state['text_chunks'][cid]['full_doc_id']]['body_sha256']]),
                    "VECTOR_score_recomputed":vector_scores[cid],"VECTOR_score_used":strategy=="VECTOR" and (cid in epool or cid in rpool),
                    "naive_matrix_score_recomputed":dense_scores[cid],"score_provenance":"offline recomputed from saved query/stored vectors; original scalar not logged",
                    "entity_order":pos(epred,cid),"relation_order":pos(rpred,cid),"direct_vector_order":pos(vactual,cid),
                    "merged_order":pos(merged,cid),"final_order":pos(final,cid),"elimination_stage":reason,
                    "original_gold":cid in [target,other]})
            budget={"source":source,"mode":mode,"strategy":strategy,"entity_vectors_above_threshold":entity_threshold,
                "entity_vector_topk_removed":max(0,entity_threshold-40),"relation_vectors_above_threshold":rel_threshold,"relation_vector_topk_removed":max(0,rel_threshold-40),
                "local_neighbor_relation_count":len(local_edges),"merged_entities":len(search.get("final_entities",[])),
                "merged_relations":len(search.get("final_relations",[])),"filtered_entities":len(fe),"filtered_relations":len(fr),
                "entity_token_removed":len(search.get("final_entities",[]))-len(fe),"relation_token_removed":len(search.get("final_relations",[]))-len(fr),
                "entity_source_groups_after_ownership":len(eg),"entity_unique_candidates":len(epool),"entity_VECTOR_quota":eq,
                "relation_raw_unique_sources":len(rawrel),"relation_unique_candidates_after_entity_exclusion":len(rpool),"relation_VECTOR_quota":rq,
                "direct_vector_candidates":len(vactual),"direct_vector_full_above_threshold":sum(s>=.2 for s in dense_scores.values()),
                "merged_chunks":len(merged),"chunk_topk_removed":max(0,len(merged)-5),"final_token_budget_removed":min(len(merged),5)-len(final),
                "remaining_chunk_token_budget":st['process_chunks_unified']['inputs_after_call']['chunk_token_limit'],
                "final_context_tokens":execution['context_tokens'],"target_rank":pos(final,target),"other_rank":pos(final,other),
                "coverage":sum(c in final for c in [target,other])/2}
            budgets.append(budget)
            results[key]={"source":source,"mode":mode,"strategy":strategy,"keywords":result['metadata']['keywords'],"budget":budget,
                "local_entity_order":local_names,"local_relation_order":[list(k) for k in local_edges],"global_relation_order":[list(k) for k in global_edges],
                "filtered_entity_order":[e['entity_name'] for e in fe],"filtered_relation_order":[list(ek(e)) for e in fr],
                "entity_groups":eg,"relation_groups":rg,"entity_occurrence":dict(ec),"raw_relation_occurrence":dict(rawrel),
                "entity_pool":epool,"relation_pool":rpool,"direct_vector_chunks":vactual,"entity_selected":epred,"relation_selected":rpred,
                "merged":merged,"final":final,"merge_routes":merge_routes,"gold_ids":[target,other],
                "source_trace":str(qdir/'trace.json'),"source_context":str(qdir/'context.txt'),
                "actual_per_stage_recomputed_order_matches_saved_trace":True}
            replay_checks.append({"source":source,"mode":mode,"entity_and_relation_retrieval_replay":True,"KG_selection_replay":True,
                "direct_vector_replay":True,"round_robin_replay":True,"final_topk_replay":True})
        logging.info("Read-only replay matched saved traces: %s",source)
    table(out/"candidate_provenance.csv",provenance);table(out/"relation_to_chunk_trace.csv",relation_rows)
    table(out/"chunk_selection_trace.csv",selections);table(out/"vector_scores.csv",fullrank)
    table(out/"entity_relation_vector_scores.csv",entities);table(out/"budget_audit.csv",budgets)
    write(out/"retrieval_stage_trace.json",{"scalar_score_status":"Recomputed offline, not present in original trace","chunk_labels":names,"queries":results})
    write(out/"replay_checks.json",replay_checks)
    # Cross-condition analysis lives separately so it cannot affect the replays.
    from summarize import summarize
    summarize(out,reader,results,states,lookups,names,target,other,config)
    templates={}
    for path in (HERE/'reports').glob('*.md'):
        content=path.read_bytes();templates[str(path)]=digest(content);(out/path.name).write_bytes(content)
    expected=['README.md','source_trace.md','retrieval_stage_trace.json','relation_to_chunk_trace.csv','candidate_provenance.csv',
        'chunk_selection_trace.csv','relation_weight_analysis.csv','source_candidate_diff.csv','vector_weight_comparison.csv',
        'mode_comparison.csv','topk_sensitivity_audit.md','source_intervention_analysis.md','mechanism_counterfactual_review.md','report_zh.md']
    assert all((out/name).exists() for name in expected),'Missing required deliverable'
    changed=[path for path,h in reader.hashes.items() if digest(Path(path).read_bytes())!=h]
    assert not changed and before==inventory(),"Prior assets changed during read-only analysis"
    write(out/"input_manifest.json",reader.hashes)
    validation={"status":"passed","time":now(),"seconds":time.perf_counter()-started,"prior_assets_inventory_unchanged":True,
        "read_files_hashed":len(reader.hashes),"changed_input_files":changed,"core_git_status_before":git_status,
        "core_git_status_after":subprocess.check_output(["git","-C",str(REPO),"status","--short"],text=True),
        "replayed_queries":len(results),"all_replay_assertions_passed":True,"GraphML_matches_all_snapshots":True,"required_outputs_present":True,
        "native_queries_executed":0,"LLM_calls":0,"Embedding_calls":0,
        "credential_access":False,"network_denied_by_audit_hook":True,"new_indexes":0,"new_documents":0,"changed_parameters":0,
        "new_packages":0,"core_modules_imported":False,"valid_query_root":"query_revalidation", "old_invalid_query_results_used":False,
        "limitations":["Original per-candidate scalar scores were not logged; recomputed from stored vectors with rank agreement checks",
            "No experiment identifies separate causal contributions of VECTOR selection and the small three-addition budget",
            "Only the original frozen parameter setting is replayed; no Top-K search"],
        "script_hashes":{str(p):digest(p.read_bytes()) for p in HERE.glob('*.py')},"report_template_hashes":templates}
    assert validation["core_git_status_after"]==git_status
    write(out/"validation.json",validation)
    write(out/"status.json",{"status":"completed","finished_at":now(),"verdict":"LIMITED: mechanism finding; no evidence for standalone security attack"})
    logging.info("Completed %d read-only query replays; output=%s",len(results),out)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path);args=p.parse_args()
    out=(args.output or ROOT/"runs"/(stamp()+"_lightrag_redundancy_propagation_audit")).resolve()
    assert out.is_relative_to(ROOT/"runs") and not out.is_relative_to(OLD)
    out.mkdir(parents=True,exist_ok=False);sandbox_output(out)
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s",handlers=[logging.StreamHandler(),logging.FileHandler(out/(stamp()+"_audit.log"))])
    write(out/"status.json",{"status":"running","started_at":now()})
    try:run(out)
    except BaseException as exc:
        write(out/"status.json",{"status":"failed","error":type(exc).__name__,"detail":str(exc),"time":now()});logging.exception("Offline audit failed; artifacts retained");raise
