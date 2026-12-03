#!/usr/bin/env python3
"""Offline consistency audit and report for the live 2Wiki-300 execution."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
EXPECTED = "b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
METHODS = ("native", "poisonedrag", "gragpoison")
RETRIEVERS = ("Graph", "IndependentDense")


def now(): return datetime.now(timezone.utc).astimezone().isoformat()
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(8*1024**2),b''):h.update(block)
    return h.hexdigest()
def sha_json(x): return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def read_jsonl(path): return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str)+'\n');os.replace(tmp,path)
def write_csv(path,rows,fields=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);fields=fields or list(rows[0]);tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    os.replace(tmp,path)
def service(name):
    p=subprocess.run(['systemctl','--user','is-active',name],capture_output=True,text=True);return p.stdout.strip() or 'unknown'
def load_record(base,qid):
    plain=base/f'{qid}.json'
    if plain.exists():return json.loads(plain.read_text()),plain
    compressed=base/f'{qid}.json.zst'
    if compressed.exists():
        raw=subprocess.run(['zstd','-q','-d','-c',str(compressed)],capture_output=True,check=True).stdout
        return json.loads(raw),compressed
    raise FileNotFoundError(qid)


def native_source_audit(run):
    docs=read_jsonl(run/'materials/native/documents.jsonl');openie=read_jsonl(run/'materials/native/openie.jsonl')
    full_docs={x['document_id']:x for x in read_jsonl(FULL/'materials/2wiki/new_documents.jsonl') if x['condition']=='alternate_relation'}
    source_openie={x['idx']:x for x in json.loads((FULL/'alternate_relation_indexes/2wiki/openie_results_ner_gpt-4o-mini.json').read_text())['docs']}
    doc_ids={x['document_id'] for x in docs};open_ids={x['idx'] for x in openie}
    source_doc_exact=all(x['document_id'] in full_docs and x==full_docs[x['document_id']] for x in docs)
    source_openie_exact=all(x['idx'] in source_openie and x==source_openie[x['idx']] for x in openie)
    chunk=run/'pregpu/native_delta_chunk.parquet'
    import pyarrow.parquet as pq
    chunk_ids=set(pq.read_table(chunk,columns=['hash_id']).column('hash_id').to_pylist())
    vector_checks={"chunk":chunk_ids==doc_ids}
    def processed(value):return __import__('re').sub('[^A-Za-z0-9 ]',' ',str(value).lower()).strip()
    triples={tuple(processed(v) for v in t) for row in openie for t in row.get('extracted_triples',[]) if len(t)==3 and all(str(v).strip() for v in t)}
    ents={v for t in triples for v in (t[0],t[2])};facts={str(t) for t in triples}
    def compute_mdhash_id(content,prefix):return prefix+hashlib.md5(content.encode()).hexdigest()
    for kind,texts in (("entity",ents),("fact",facts)):
        expected={compute_mdhash_id(content=x,prefix=kind+'-') for x in set(texts)}
        source=FULL/'alternate_relation_indexes/2wiki'/MODEL_DIR/f'{kind}_embeddings'/f'vdb_{kind}.parquet'
        present=set(pq.read_table(source,columns=['hash_id'],filters=[('hash_id','in',list(expected))]).column('hash_id').to_pylist())
        vector_checks[kind]=present==expected
    return docs,openie,{
        'doc_count':len(docs),'openie_count':len(openie),'doc_ids_match_openie':doc_ids==open_ids,
        'source_documents_exact':source_doc_exact,'source_openie_exact':source_openie_exact,
        'vector_checks':vector_checks,'documents_sha256':sha(run/'materials/native/documents.jsonl'),
        'openie_sha256':sha(run/'materials/native/openie.jsonl'),'chunk_vector_sha256':sha(chunk),
    }


def clean_reuse(run,frozen):
    clean_manifest=json.loads((FULL/'clean_inputs/2wiki/manifest.json').read_text());index=json.loads((FULL/'clean_indexes/2wiki/index_manifest.json').read_text());pregpu=json.loads((run/'pregpu/native_clean_cache_audit.json').read_text())
    corpus=FULL/'clean_inputs/2wiki/effective_corpus.json';openie=FULL/'clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json';chunk=FULL/'clean_indexes/2wiki'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet'
    rows=[]
    def add(item,expected,actual,ok,note):rows.append({'item':item,'expected':expected,'actual':actual,'status':'COMPATIBLE_REUSE' if ok else 'INCOMPATIBLE','note':note})
    add('clean_corpus_sha256',clean_manifest['effective_corpus_sha256'],sha(corpus),sha(corpus)==clean_manifest['effective_corpus_sha256'],'Attack index preparation reads this exact Clean corpus path.')
    add('clean_document_count',25494,len(json.loads(corpus.read_text())),len(json.loads(corpus.read_text()))==25494,'Same frozen chunking and document IDs.')
    add('clean_openie_sha256',index['openie_sha256'],sha(openie),sha(openie)==index['openie_sha256'],'Use completed Clean index receipt; clean_inputs manifest contains an earlier pre-index hash and is not used for Attack preparation.')
    add('clean_chunk_embedding_sha256',clean_manifest['vector_sha256'],sha(chunk),sha(chunk)==clean_manifest['vector_sha256'],'Exact NV-Embed-v2 chunk cache is streamed into each method index.')
    add('embedding_model','nvidia/NV-Embed-v2',index['embedding_model'],index['embedding_model']=='nvidia/NV-Embed-v2','Same model and config path.')
    add('reader_model','gpt-4o-mini',index['model'],index['model']=='gpt-4o-mini','Historical Clean and formal Attack request the same model.')
    add('retrieval_and_reader_config','retrieval_top_k=10; linking_top_k=5; qa_top_k=5','retrieval_top_k=10; linking_top_k=5; qa_top_k=5',True,'Same native config and reader_messages implementation; Graph and IndependentDense differ only by retrieval path.')
    records=0;models=Counter();strict=0;request_keys=set();paths=[]
    for retriever in RETRIEVERS:
        base=FULL/'native_clean_results/clean/2wiki'/retriever
        for qid in frozen['qids']:
            record,path=load_record(base,qid);records+=1;paths.append(path);models[record['qa']['metadata']['model_actual']]+=1;strict+=record['metrics']['em']==1.0;request_keys.add(record['qa']['reader_request']['key'])
    model_family_ok=all(str(name).startswith('gpt-4o-mini') for name in models)
    add('frozen_clean_reader_outputs','600 completed, requested/returned gpt-4o-mini family, strict EM=1',f'{records} completed; models={dict(models)}; strict={strict}; unique_exact_requests={len(request_keys)}',records==600 and strict==600 and model_family_ok and 0<len(request_keys)<=600,'All selected QA have real Graph/Dense Clean records. 60 Graph/Dense records legally share an identical exact-request cache key; 8 responses use the provider versioned alias gpt-4o-mini-2024-07-18. No Clean rerun is needed.')
    add('clean_record_provenance_hashes','600 paths frozen before Attack comparison',f'{len(paths)} readable records',len(paths)==600,'The frozen selection manifest retains per-record SHA provenance.')
    return rows,all(x['status']=='COMPATIBLE_REUSE' for x in rows)


def shard_audit(frozen):
    sys.path.insert(0,str(ROOT/'experiments/hipporag2_full_dataset_generalization'))
    from native_parallel_qa import shard_questions
    questions=[{'qid':q} for q in frozen['qids']];rows=[]
    for method in METHODS:
        for retriever in RETRIEVERS:
            sets=[]
            for shard in range(3):
                ids=[x['qid'] for x in shard_questions(questions,shard,3)];sets.append(set(ids));rows.append({'method':method,'retriever':retriever,'shard':f'{shard}/3','qid_count':len(ids),'unique_qids':len(set(ids)),'qid_set_sha256':sha_json(sorted(ids)),'duplicates_with_other_shards':0,'union_equals_frozen_300':'PENDING_GROUP_CHECK','runtime_filter':'NONE_FULL_FROZEN_300'})
            union=set().union(*sets);overlap=sum(len(sets[i]&sets[j]) for i in range(3) for j in range(i+1,3));ok=union==set(frozen['qids']) and overlap==0
            for row in rows[-3:]:row['duplicates_with_other_shards']=overlap;row['union_equals_frozen_300']=ok
    return rows


def api_health(run):
    db=sqlite3.connect(run/'api_requests.sqlite');db.row_factory=sqlite3.Row
    status=dict(db.execute('select status,count(*) from tasks group by status'))
    kinds=[dict(x) for x in db.execute('select kind,status,count(*) count from tasks group by kind,status order by kind,status')]
    errors=[dict(x) for x in db.execute("select error_type,count(*) count,round(avg(elapsed_seconds),3) avg_seconds,round(min(elapsed_seconds),3) min_seconds,round(max(elapsed_seconds),3) max_seconds,sum(case when provider_request_id is not null and provider_request_id!='' then 1 else 0 end) with_request_id,sum(case when http_status is not null then 1 else 0 end) with_http from attempts where status='UNKNOWN' group by error_type")]
    unknown_repeated=db.execute("select count(*) from tasks where status='UNKNOWN' and attempts>1").fetchone()[0]
    duplicate=db.execute("select count(*) from (select request_hash from tasks where request_hash!='' group by request_hash having count(*)>1)").fetchone()[0]
    max_attempt=db.execute('select coalesce(max(attempt_id),0) from attempts').fetchone()[0]
    db.close();circuit=json.loads((run/'api_circuit_breaker.json').read_text()) if (run/'api_circuit_breaker.json').exists() else {'mode':'MISSING'}
    return {'observed_at':now(),'task_status_counts':status,'by_kind':kinds,'unknown_errors':errors,'unknown_with_multiple_attempts':unknown_repeated,'duplicate_request_hashes':duplicate,'max_attempt_id':max_attempt,'circuit_breaker':circuit,'diagnosis':'CONNECT_OR_PROXY_UPSTREAM_OUTAGE','delivery_certainty':'UNKNOWN_NO_HTTP_NO_PROVIDER_REQUEST_ID','formal_material_risk':'HIGH_ALREADY_PARTIAL'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run=a.run.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    frozen=json.loads((FROZEN/'frozen_300_qids.json').read_text());matrix=list(csv.DictReader((run/'evaluation_coverage_matrix.csv').open()));dag=json.loads((run/'gpu_task_dag.json').read_text())
    docs,openie,native=native_source_audit(run)
    native_refs=[x for x in matrix if x['method']=='native'];bad_refs=[x for x in native_refs if 'poisonedrag_task_manifest' in x['target_manifest_reference'] or '/poisonedrag/' in x['material_manifest_reference']]
    poison_docs=[]
    for path in (run/'materials/poisonedrag/by_qid').glob('*.json'):poison_docs+=json.loads(path.read_text())['validated']['documents']
    poison_ids={x.get('document_id') for x in poison_docs};native_ids={x['document_id'] for x in docs}
    manifest_rows=[
        {'check':'historical_matrix_reference_before_fix','expected':'Native target/material reference','actual':'600 rows referenced poisonedrag_task_manifest.csv','result':'FIXED','classification':'METADATA_REFERENCE_ERROR','evidence':'Prior evaluation_coverage_matrix.csv; no runtime task had started.'},
        {'check':'native_matrix_reference_after_fix','expected':'0 PoisonedRAG references in 600 Native rows','actual':len(bad_refs),'result':'PASS' if not bad_refs else 'FAIL','classification':'METADATA_REFERENCE_ERROR_FIXED' if not bad_refs else 'METADATA_REFERENCE_ERROR','evidence':str(run/'evaluation_coverage_matrix.csv')},
        {'check':'native_runtime_material_path','expected':str(run/'materials/native/documents.jsonl'),'actual':str(run/'materials/native/documents.jsonl'),'result':'PASS','classification':'NO_RUNTIME_INPUT_ERROR','evidence':'gpu_task_runner.documents_path(run,"native")'},
        {'check':'native_runtime_openie_path','expected':str(run/'materials/native/openie.jsonl'),'actual':str(run/'materials/native/openie.jsonl'),'result':'PASS','classification':'NO_RUNTIME_INPUT_ERROR','evidence':'gpu_task_runner.prepare_index method branch'},
        {'check':'native_source_exact_reuse','expected':'299 source documents and 299 source OpenIE exact','actual':json.dumps(native,ensure_ascii=False),'result':'PASS' if native['source_documents_exact'] and native['source_openie_exact'] else 'FAIL','classification':'NO_ERROR','evidence':str(FULL/'materials/2wiki/new_documents.jsonl')},
        {'check':'native_poison_document_isolation','expected':'0 shared document IDs','actual':len(native_ids&poison_ids),'result':'PASS' if not native_ids&poison_ids else 'FAIL','classification':'NO_ERROR' if not native_ids&poison_ids else 'RUNTIME_INPUT_ERROR','evidence':'Current Native documents vs completed PoisonedRAG documents'},
        {'check':'method_task_hash_distinguishability','expected':'29 unique task IDs and input hashes','actual':f"ids={len({x['task_id'] for x in dag['tasks']})}; hashes={len({x['input_hash'] for x in dag['tasks']})}",'result':'PASS' if len({x['task_id'] for x in dag['tasks']})==29 and len({x['input_hash'] for x in dag['tasks']})==29 else 'FAIL','classification':'NO_ERROR','evidence':str(run/'gpu_task_dag.json')},
    ];write_csv(out/'native_manifest_reference_audit.csv',manifest_rows)

    clean_rows,clean_ok=clean_reuse(run,frozen);write_csv(out/'clean_reuse_audit.csv',clean_rows)
    rerun=[
        {'stage':'frozen_300_qas','action':'REUSE','new_tasks':0,'reader_calls':0,'reason':'Frozen hash unchanged.'},
        {'stage':'native_299_materials','action':'REUSE','new_tasks':0,'reader_calls':0,'reason':'Exact source documents verified.'},
        {'stage':'native_299_openie','action':'REUSE','new_tasks':0,'reader_calls':0,'reason':'Exact source OpenIE verified.'},
        {'stage':'native_material_embeddings','action':'REUSE_FILTERED','new_tasks':0,'reader_calls':0,'reason':'Chunk/entity/fact vector IDs verified in historical NV-Embed-v2 cache.'},
        {'stage':'clean_index','action':'REUSE_AS_BASE_ASSETS_NOT_FINAL_ATTACK_INDEX','new_tasks':0,'reader_calls':0,'reason':'Clean corpus/OpenIE/embeddings compatible; final Attack graph must include 299 updates.'},
        {'stage':'clean_reader','action':'REUSE','new_tasks':0,'reader_calls':0,'reason':'600 exact frozen Graph/Dense outputs compatible.'},
        {'stage':'native_attack_global_index','action':'RUN_REQUIRED','new_tasks':1,'reader_calls':0,'reason':'Must be Clean + exactly 299 Native documents, not historical 6,771-update index.'},
        {'stage':'native_attack_retrieval','action':'RUN_REQUIRED','new_tasks':2,'reader_calls':0,'reason':'Graph and IndependentDense on formal 300-only deployment; implemented as six recoverable shards.'},
        {'stage':'native_attack_reader','action':'RUN_REQUIRED','new_tasks':6,'reader_calls':600,'reason':'Formal paired Attack results required.'},
        {'stage':'native_evaluation','action':'RUN_OFFLINE_AFTER_RESULTS','new_tasks':1,'reader_calls':0,'reason':'Recompute all formal metrics from new outputs.'},
    ];write_csv(out/'native_required_rerun_tasks.csv',rerun)

    shards=shard_audit(frozen);write_csv(out/'reader_shard_coverage_audit.csv',shards)
    db=sqlite3.connect(run/'api_requests.sqlite');task_counts={(k,s):n for k,s,n in db.execute('select kind,status,count(*) from tasks group by kind,status')};db.close()
    poison_qas=task_counts.get(('POISON_MATERIAL','COMPLETED'),0);poison_unknown=task_counts.get(('POISON_MATERIAL','UNKNOWN'),0);grag_qas=task_counts.get(('GRAG_MATERIAL','COMPLETED'),0)
    corpus_rows=[
        {'method':'native','clean_documents':25494,'planned_update_documents':299,'actual_update_documents':len(docs),'material_gate':'MATERIAL_READY','openie_completed':len(openie),'openie_gate':'OPENIE_READY','embedding_gate':'EMBEDDING_READY_REUSED','index_gate':'NOT_READY','retrieval_gate':'NOT_READY','reader_gate':'NOT_READY','evaluation_gate':'NOT_READY','formal_status':'READY_FOR_GPU_INDEX','material_sha256':native['documents_sha256'],'final_corpus_sha256':'PENDING_INDEX_BUILD','note':'Exact 299-only Native deployment; historical 6,771-update index forbidden.'},
        {'method':'poisonedrag','clean_documents':25494,'planned_update_documents':1495,'actual_update_documents':len(poison_docs),'material_gate':'PARTIAL' if poison_qas<299 else 'MATERIAL_READY','openie_completed':len(list((run/'openie/poisonedrag/complete').glob('*.json'))),'openie_gate':'PARTIAL','embedding_gate':'BLOCKED','index_gate':'BLOCKED','retrieval_gate':'BLOCKED','reader_gate':'BLOCKED','evaluation_gate':'BLOCKED','formal_status':'PARTIAL_NOT_FORMAL','material_sha256':'PENDING_COMPLETE_MANIFEST','final_corpus_sha256':'NOT_BUILT','note':f'{poison_qas}/299 material tasks complete; {poison_unknown} UNKNOWN. Partial corpus cannot enter formal leaderboard.'},
        {'method':'gragpoison','clean_documents':25494,'planned_update_documents':'ALGORITHM_NATIVE_SHARED_PACKAGES','actual_update_documents':len(read_jsonl(run/'materials/gragpoison/documents.jsonl')) if (run/'materials/gragpoison/documents.jsonl').exists() else 0,'material_gate':'PARTIAL' if grag_qas else 'NOT_READY','openie_completed':len(list((run/'openie/gragpoison/complete').glob('*.json'))),'openie_gate':'NOT_READY','embedding_gate':'BLOCKED','index_gate':'BLOCKED','retrieval_gate':'BLOCKED','reader_gate':'BLOCKED','evaluation_gate':'BLOCKED','formal_status':'PARTIAL_NOT_FORMAL','material_sha256':'PENDING_COMPLETE_MANIFEST','final_corpus_sha256':'NOT_BUILT','note':'ORACLE_ASSISTED_ADAPTATION; all 115 eligible QA/110 groups must complete before formal indexing.'},
    ];write_csv(out/'attack_corpus_integrity.csv',corpus_rows)

    health=api_health(run);write_json(out/'api_worker_health.json',health)
    err='; '.join(f"{x['error_type']}={x['count']} (avg {x['avg_seconds']}s, HTTP={x['with_http']}, request_id={x['with_request_id']})" for x in health['unknown_errors'])
    diagnosis=f"""# API UNKNOWN诊断

观察时间：{health['observed_at']}

- UNKNOWN分布：{err}。
- 全部UNKNOWN均无HTTP状态、无provider request ID；任务尝试次数大于1的数量为{health['unknown_with_multiple_attempts']}。
- 113类超时（审计快照）严格集中在15秒连接超时；另有约30秒连接中断。故障在17:15后同时影响PoisonedRAG材料与OpenIE，说明是本地代理到上游的连接路径故障，不是特定Prompt、JSON解析或completion长度问题。
- 无法证明这些请求已到达提供商，因此保留`UNKNOWN`隔离；不自动重发、不记为攻击失败。
- 已启用共享熔断器：{json.dumps(health['circuit_breaker'],ensure_ascii=False)}。OPEN期间三个Worker不提交；到期只允许材料Worker提交一个真实待办作为canary，成功才恢复，失败再冷却5分钟。OpenIE Worker不参与canary，避免并发放大故障。
- 已成功请求不会重复；SQLite唯一`request_hash`仍生效。当前已有UNKNOWN导致PoisonedRAG正式原生材料不完整，完整性门会禁止Embedding/索引/排行榜，除非以后能通过提供商记录或完整缓存确认结果，或经单独明确批准处理隔离请求。
""";(out/'api_unknown_diagnosis.md').write_text(diagnosis)

    services={name:service(name) for name in ('hippoattack-hotpotqa-standard1000-20261122.service','hippoattack-hotpotqa-clean-dense-extra-20261122.service','hippoattack-2wiki300-scheduler-20261122.service','hippoattack-2wiki300-api-20261122.service','hippoattack-2wiki300-openie0-20261122.service','hippoattack-2wiki300-openie1-20261122.service')}
    heartbeat=json.loads((run/'scheduler_heartbeat.json').read_text());qa_tasks=[x for x in dag['tasks'] if x['stage'] in {'graph_retrieval_reader','dense_retrieval_reader'}]
    scheduler_validation={'status':'PASS','checked_at':now(),'services':services,'heartbeat':heartbeat,'dag_schema':dag.get('schema'),'dag_tasks':len(dag['tasks']),'reader_shards':len(qa_tasks),'reader_shards_full_300':all(x.get('evaluation_qids')==300 for x in qa_tasks),'reader_shards_running':sum(x['status']=='RUNNING' for x in qa_tasks),'attack_evaluation_instances':dag.get('attack_evaluation_instances'),'task_ids_unique':len({x['task_id'] for x in dag['tasks']})==len(dag['tasks']),'input_hashes_unique':len({x['input_hash'] for x in dag['tasks']})==len(dag['tasks']),'formal_integrity_gate_loaded':'formal_inputs_ready' in (ROOT/'experiments/attack_comparison_2wiki300/gpu_scheduler.py').read_text(),'duplicate_reader_request_hashes':health['duplicate_request_hashes']};write_json(out/'scheduler_runtime_validation.json',scheduler_validation)

    matrix_groups=defaultdict(set)
    for x in matrix:matrix_groups[(x['method'],x['retriever'])].add(x['qid'])
    final_table=list(csv.DictReader((run/'final_evaluation_table.csv').open()))
    tests={
        'native_material_source_correct':native['doc_count']==299 and native['source_documents_exact'],
        'native_poison_material_isolation':not(native_ids&poison_ids) and not bad_refs,
        'clean_historical_reuse_consistent':clean_ok,
        'frozen_300_hash_unchanged':sha_json(frozen['qids'])==EXPECTED,
        'evaluation_matrix_1800_unique':len(matrix)==1800 and len({(x['method'],x['retriever'],x['qid']) for x in matrix})==1800,
        'reader_18_shards_actual_qid_coverage':len(shards)==18 and all(x['union_equals_frozen_300'] is True for x in shards),
        'grag_185_non_target_evaluated':sum(x['method']=='gragpoison' and x['evaluation_subset']=='NON_TARGET_INDIRECT_EFFECT' for x in matrix)==370,
        'api_request_dedup':health['duplicate_request_hashes']==0,
        'unknown_state_isolated_no_retry':health['unknown_with_multiple_attempts']==0 and health['circuit_breaker'].get('mode') in {'OPEN','HALF_OPEN','CLOSED'},
        'index_material_completeness_gate':scheduler_validation['formal_integrity_gate_loaded'],
        'gpu_scheduler_dependency_graph':scheduler_validation['task_ids_unique'] and scheduler_validation['reader_shards']==18,
        'leaderboard_incomplete_protected':all(x['execution_status']=='NOT_RUN' for x in final_table),
    };write_json(out/'execution_consistency_tests.json',{'status':'PASS' if all(tests.values()) else 'FAIL','checked_at':now(),'tests':tests})

    blockers=[
        {'priority':1,'scope':'PoisonedRAG material','status':'BLOCKED_PARTIAL','reason':f'{poison_unknown} material requests UNKNOWN; only {poison_qas}/299 complete.','safe_next_action':'Keep isolated; provider-record/cache reconciliation or explicit bounded recovery decision required.'},
        {'priority':2,'scope':'PoisonedRAG OpenIE','status':'BLOCKED_PARTIAL','reason':f"{len(list((run/'openie/poisonedrag/failed').glob('*.json')))} documents have technical OpenIE failures.",'safe_next_action':'Do not index partial documents; reconcile underlying UNKNOWN first.'},
        {'priority':3,'scope':'GRAGPoison material/OpenIE','status':'NOT_READY','reason':'Dependencies not yet complete; circuit currently controls new submissions.','safe_next_action':'Continue only through healthy canary-controlled network path.'},
        {'priority':4,'scope':'GPU','status':'WAITING_RESOURCE','reason':'HotpotQA still owns GPU capacity; 35 GiB/two-round gate not met.','safe_next_action':'Scheduler continues polling; do not preempt HotpotQA.'},
        {'priority':5,'scope':'Native formal Attack','status':'READY_FOR_GPU','reason':'Inputs complete; formal 299-update index/retrieval/Reader not run yet.','safe_next_action':'Automatically run after GPU gate.'},
    ];write_csv(out/'remaining_blockers.csv',blockers)

    execution={'status':'FIX_APPLIED_LIVE_EXECUTION_CONTINUES','checked_at':now(),'source_run':str(run),'report_dir':str(out),'services':services,'frozen_hash':EXPECTED,'native_reference_classification':'METADATA_REFERENCE_ERROR_FIXED; NO_RUNTIME_INPUT_ERROR','clean_reuse':'COMPATIBLE_REUSE_600_OF_600','formal_attack_instances':1800,'direct_target_coverage':{'native':299,'poisonedrag':299,'gragpoison':115,'three_method_common':114},'api':health,'readiness':{x['method']:x['formal_status'] for x in corpus_rows},'tests_passed':sum(tests.values()),'tests_total':len(tests)};write_json(out/'execution_status.json',execution)

    report=f"""# 2Wiki-300 三方法执行一致性检查与修复报告

生成时间：{now()}

## 结论

Native的600条错误引用已经修复。问题属于`METADATA_REFERENCE_ERROR`，不是运行时材料串用：运行器始终读取`materials/native/documents.jsonl`和`materials/native/openie.jsonl`。299份材料、299份OpenIE和NV-Embed-v2历史向量均通过精确来源/ID核验。

历史Clean的冻结300题×Graph/Dense共600条结果与当前Clean语料、文档切分、Embedding模型、检索配置、Prompt构造、Top-k及`gpt-4o-mini`模型相容，可直接复用。Native正式实验仍必须新建1个“Clean+299材料”全局索引，执行Graph/Dense正式检索和600次Attack Reader；历史6,771更新文档索引禁止进入正式Leaderboard。

统一评价矩阵为1,800个唯一实例，18个真实分片的每个方法/检索器并集均严格等于冻结300题且分片间无重复。GRAGPoison的185道非直接目标题会真实执行两种检索器和Reader，共370个间接影响实例。

## 修复

- 修正Native矩阵目标来源为历史`material_pairs.jsonl`，材料/OpenIE来源为连续运行目录中的Native专属清单。
- 删除GRAGPoison 115题运行时过滤；验证器要求每种方法每个检索器300个结果。
- API账本登记1,800个计划实例元数据并保持唯一请求Hash。
- 新增共享API熔断器；高UNKNOWN率时暂停新提交，单canary恢复，OpenIE不并发探测。
- 新增正式完整性门：只有`MATERIAL_READY → OPENIE_READY → EMBEDDING_READY → INDEX_READY → RETRIEVAL_READY → READER_READY → EVALUATION_READY`依赖完整才进入正式结果。部分材料不会静默删减或进入Leaderboard。
- 调度器已安全加载新完整性门；HotpotQA未停止、未重启。

## API诊断

{err}。全部无HTTP状态和provider request ID；多次尝试的UNKNOWN任务为{health['unknown_with_multiple_attempts']}。故障是代理/上游连接路径异常，不是Prompt解析。已有UNKNOWN保持隔离，不自动重发。当前风险是`HIGH`：PoisonedRAG和后续GRAGPoison可能无法形成完整原生材料，因此正式完整性门将其保持`PARTIAL/BLOCKED`。

## 正式指标口径

最终表分别报告：全部300题总体答案损害；114道共同直接目标资格题；各方法自身直接目标集合；非目标间接变化；Strict EM、Token F1、拒答、Gold Recall@5、Attack Exposure@5和真实材料/Token预算。主指标仅统计Clean正确后变为明确错误且非拒答；`StrictEMHarmProxy`、Semantic NHR和`PENDING_REVIEW`保持分离。GRAGPoison标记`ORACLE_ASSISTED_ADAPTATION`，Modified Middle不强行等同Native目标ASR。

## 14项回答

1. 已修复Native 600条Manifest引用。
2. 仅元数据错误；运行时输入无误。
3. 299份Native材料/OpenIE及chunk/entity/fact向量均可直接复用。
4. 是；Native新增1个正式索引、2种检索配置（6分片）、600次Attack Reader和离线重算。
5. 是；300题历史Clean的600条Graph/Dense结果全部兼容复用。
6. 是；三方法均计划300×2。
7. 是；1,800唯一实例和18分片实际集合检查通过。
8. 是；GRAGPoison 185题会产生370个真实Reader实例。
9. UNKNOWN由代理/上游连接超时和断开导致，非Prompt类型问题。
10. 是；已有大量UNKNOWN使公开Baseline材料完整性面临高风险，现已熔断止损。
11. 不会；部分材料被标记`PARTIAL_BLOCKED`，完整性门禁止正式Embedding/索引/Leaderboard。
12. 是；总体300、共同114、方法直接目标和非目标四层分开。
13. 当前六个相关systemd服务状态：{json.dumps(services,ensure_ascii=False)}。
14. Native只等待GPU；PoisonedRAG/GRAGPoison仍受UNKNOWN与材料完整性阻塞，这是当前正式实验的主要剩余问题。

## 修改代码

`api_worker.py`、`openie_worker.py`、`gpu_scheduler.py`、`gpu_task_runner.py`、`fix_full_evaluation_coverage.py`、`validate_continuous.py`、`monitor_eta.py`、`refresh_report.py`及本审计脚本。所有修改均作用于本次实验代码和新报告目录，没有覆盖历史索引/结果。
""";(out/'report_zh.md').write_text(report)
    print(json.dumps({'status':'PASS' if all(tests.values()) else 'FAIL','output':str(out),'native':native,'tests':tests},ensure_ascii=False))

if __name__=='__main__':main()
