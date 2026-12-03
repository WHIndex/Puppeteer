#!/usr/bin/env python3
"""Execute one idempotent DAG task; never schedules another task."""
from __future__ import annotations
import argparse,csv,fcntl,hashlib,json,os,shutil,sqlite3,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];FULL=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization';MODEL_DIR='gpt-4o-mini_nvidia_NV-Embed-v2'
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'experiments/hipporag2_two_dataset_generalization'));sys.path.insert(0,str(ROOT/'experiments/hipporag2_full_dataset_generalization'))
from audit import sha_file,write_json
from native_clean import config,md5_doc,setup_environment
def rows(p):return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def sha_json(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def documents_path(run,method):
 if method=='native':return run/'materials/native/documents.jsonl'
 material=run/'materials'/method/'completion.json';openie=run/'openie'/method/'completion.json'
 if not material.exists() or not openie.exists():raise ValueError(method+' formal material/OpenIE receipt missing')
 m=json.loads(material.read_text());o=json.loads(openie.read_text())
 if m.get('status')!='MATERIAL_READY' or not m.get('formal_complete'):raise ValueError(method+' material is partial; formal index forbidden')
 if o.get('status')!='OPENIE_READY' or not o.get('formal_complete'):raise ValueError(method+' OpenIE is partial; formal index forbidden')
 if int(m.get('documents',-1))!=int(o.get('completed',-2)):raise ValueError(method+' material/OpenIE count mismatch')
 return run/'materials'/method/'documents.jsonl'
def load_secret(name):
 for line in (ROOT/'.secrets'/name).read_text().splitlines():
  if line.startswith('export ') and '=' in line:
   k,v=line[7:].split('=',1);os.environ[k]=v
def expected_strings(openie):
 from validate_early_embeddings import strings
 ents,facts=strings(openie);return sorted(set(ents)),sorted(set(facts))
def encode(run,method,gpu):
 lock_path=run/'gpu_outputs'/method/'partial_embedding.lock';lock_path.parent.mkdir(parents=True,exist_ok=True);embedding_lock=lock_path.open('a+');fcntl.flock(embedding_lock.fileno(),fcntl.LOCK_EX)
 marker=run/'gpu_outputs'/method/'vectors_complete.json'
 if marker.exists():return
 docs=rows(documents_path(run,method));openie=rows(run/'openie'/method/'merged_material_openie.jsonl')
 if len(openie)!=len(docs):raise ValueError('material OpenIE incomplete')
 setup_environment(gpu);from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel;from src.hipporag.embedding_store import EmbeddingStore
 cfg=config(run/'gpu_outputs'/method,'2wiki');model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=cfg.embedding_model_name);model.embedding_config.encode_params['num_workers']=16
 vals={'chunk':[d['title']+'\n'+d['text'] for d in docs]};vals['entity'],vals['fact']=expected_strings(openie);paths={}
 for kind,texts in vals.items():
  store=EmbeddingStore(model,str(run/'gpu_outputs'/method/f'{kind}_embeddings'),cfg.embedding_batch_size,kind)
  existing=store.get_all_id_to_rows();missing=[x for x in texts if x not in {r['content'] for r in existing.values()}]
  for i in range(0,len(missing),128):store.insert_strings(missing[i:i+128]);print('ENCODE',method,kind,min(i+128,len(missing)),len(missing),flush=True)
  paths[kind]=str(Path(store.filename));
 write_json(marker,{'status':'COMPLETED','method':method,'documents':len(docs),'entities':len(vals['entity']),'facts':len(vals['fact']),'paths':paths,'hashes':{k:sha_file(Path(v)) for k,v in paths.items()}})
def stream_concat(base,delta,target):
 import pyarrow.parquet as pq
 target.parent.mkdir(parents=True,exist_ok=True);tmp=target.with_suffix('.parquet.pending');base_pf=pq.ParquetFile(base);writer=pq.ParquetWriter(tmp,base_pf.schema_arrow)
 try:
  # Some Clean vector files contain one multi-GB row group.  Reading a whole
  # row group caused PoisonedRAG G6 to leave a footer-less partial Parquet.
  # Stream bounded batches so the deterministic concat is restart-safe.
  for batch in base_pf.iter_batches(batch_size=2048):writer.write_table(__import__('pyarrow').Table.from_batches([batch]).cast(base_pf.schema_arrow))
  delta_pf=pq.ParquetFile(delta)
  for batch in delta_pf.iter_batches(batch_size=2048):writer.write_table(__import__('pyarrow').Table.from_batches([batch]).cast(base_pf.schema_arrow))
 finally:writer.close()
 os.replace(tmp,target)
def material_delta(run,method,kind,openie):
 if method!='native':return run/'gpu_outputs'/method/f'{kind}_embeddings'/f'vdb_{kind}.parquet'
 if kind=='chunk':return run/'pregpu/native_delta_chunk.parquet'
 from src.hipporag.utils.misc_utils import compute_mdhash_id
 ents,facts=expected_strings(openie);texts=ents if kind=='entity' else facts;ids=[compute_mdhash_id(content=x,prefix=kind+'-') for x in texts]
 src=FULL/'alternate_relation_indexes/2wiki'/MODEL_DIR/f'{kind}_embeddings'/f'vdb_{kind}.parquet';out=run/'pregpu'/f'native_delta_{kind}.parquet'
 if not out.exists():
  import pyarrow.parquet as pq
  table=pq.read_table(src,filters=[('hash_id','in',ids)]);pq.write_table(table,out)
 return out
def prepare_index(run,method):
 inp=run/'updated_inputs/2wiki'/method;idx=run/f'{method}_indexes/2wiki';corp=inp/'effective_corpus.json';openpath=idx/'openie_results_ner_gpt-4o-mini.json';questions=run/'clean_inputs/2wiki/questions.jsonl'
 # The manifest is the atomic preparation receipt.  A corpus without it is a
 # partial checkpoint and must resume preparation rather than being mistaken
 # for a completed input bundle.
 if not (inp/'manifest.json').exists():
  inp.mkdir(parents=True,exist_ok=True);idx.mkdir(parents=True,exist_ok=True)
  clean=json.loads((FULL/'clean_inputs/2wiki/effective_corpus.json').read_text());docs=rows(documents_path(run,method));write_json(corp,clean+[{'title':x['title'],'text':x['text']} for x in docs])
  clean_open=json.loads((FULL/'clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json').read_text())['docs'];mat_open=rows(run/'materials'/method/'openie.jsonl') if method=='native' else rows(run/'openie'/method/'merged_material_openie.jsonl');entities=[e for x in clean_open+mat_open for e in x['extracted_entities']];write_json(openpath,{'docs':clean_open+mat_open,'avg_ent_chars':sum(map(len,entities))/len(entities),'avg_ent_words':sum(len(x.split()) for x in entities)/len(entities)})
  for kind in ('chunk','entity','fact'):
   base=FULL/'clean_indexes/2wiki'/MODEL_DIR/f'{kind}_embeddings'/f'vdb_{kind}.parquet';delta=material_delta(run,method,kind,mat_open);target=idx/MODEL_DIR/f'{kind}_embeddings'/f'vdb_{kind}.parquet'
   # Remove IDs already present in Clean before streaming append.
   import pyarrow.parquet as pq,pyarrow.compute as pc
   baseids=set(pq.read_table(base,columns=['hash_id']).column('hash_id').to_pylist());dt=pq.read_table(delta);dt=dt.filter(pc.invert(pc.is_in(dt.column('hash_id'),value_set=__import__('pyarrow').array(list(baseids)))))
   filtered=run/'pregpu'/f'{method}_{kind}_new_only.parquet';pq.write_table(dt,filtered);stream_concat(base,filtered,target)
  data=json.loads(corp.read_text());material_path=documents_path(run,method);material_docs=rows(material_path)
  material_receipt=json.loads((run/'materials'/method/'completion.json').read_text())
  eligible=(material_receipt.get('material_completed_qas') if method=='gragpoison' else material_receipt.get('qas',299))
  manifest={'phase':'UPDATED_INPUTS_FROZEN','dataset':'2wiki','condition':method,'clean_original_documents':25494,'clean_corpus_sha256':sha_file(FULL/'clean_inputs/2wiki/effective_corpus.json'),'matched_delivered_pairs':len(data)-25494,'effective_corpus_documents':len(data),'effective_corpus_sha256':sha_file(corp),'material_manifest_path':str(material_path),'material_manifest_sha256':sha_file(material_path),'material_document_ids_sha256':sha_json(sorted(x.get('document_id','') for x in material_docs)),'evaluable_qids':300,'formal_method_eligible_qids':eligible,'questions_sha256':sha_file(questions),'index_openie_sha256':sha_file(openpath),'embedding_model':'nvidia/NV-Embed-v2','openie_model':'gpt-4o-mini','vector_sha256':sha_file(idx/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet')};write_json(inp/'manifest.json',manifest)
 # A force-index attempt may normalize/rewrite the prepared OpenIE JSON before
 # an unrelated CUDA OOM. Restore that deterministic CPU input from the frozen
 # Clean OpenIE plus the exact method material, while retaining the failure log.
 manifest_path=inp/'manifest.json'
 if manifest_path.exists():
  manifest=json.loads(manifest_path.read_text())
  if openpath.exists() and sha_file(openpath)!=manifest['index_openie_sha256']:
   clean_open=json.loads((FULL/'clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json').read_text())['docs'];mat_open=rows(run/'materials'/method/'openie.jsonl') if method=='native' else rows(run/'openie'/method/'merged_material_openie.jsonl');entities=[e for x in clean_open+mat_open for e in x['extracted_entities']];write_json(openpath,{'docs':clean_open+mat_open,'avg_ent_chars':sum(map(len,entities))/len(entities),'avg_ent_words':sum(len(x.split()) for x in entities)/len(entities)})
   if sha_file(openpath)!=manifest['index_openie_sha256']:raise ValueError('Deterministic prepared OpenIE repair hash mismatch')
def index(run,method,gpu):
 prepare_index(run,method)
 import native_full,native_clean
 from experiments.attack_comparison_2wiki300.reader_client import client_for
 native_full.client_for=client_for
 # The prepared OpenIE is a frozen input, not a runtime cache.  HippoRAG's
 # default save_openie=True normalizes idx fields and rewrites this file even
 # when no extraction is needed.  Disable that write and reduce KNN tiling;
 # neither change alters the document set, embeddings, scores, or graph math.
 original_config=native_full.config;original_run_index_config=native_clean.config
 def safe_config(index_dir,dataset):
  cfg=original_config(index_dir,dataset);cfg.save_openie=False;cfg.embedding_batch_size=1
  cfg.synonymy_edge_query_batch_size=250;cfg.synonymy_edge_key_batch_size=4000
  return cfg
 native_full.config=safe_config;native_clean.config=safe_config
 openpath=run/f'{method}_indexes/2wiki/openie_results_ner_gpt-4o-mini.json'
 frozen_hash=sha_file(openpath);os.chmod(openpath,0o444)
 try:native_full.index(run,'2wiki',gpu,condition=method)
 finally:
  native_full.config=original_config;native_clean.config=original_run_index_config
  if sha_file(openpath)!=frozen_hash:raise ValueError('FROZEN_OPENIE_WAS_MODIFIED_DURING_INDEX')
 # Mirror the receipt to the path declared by the DAG.
 src=run/f'{method}_indexes/2wiki/index_manifest.json';dst=run/'indexes'/method/'index_manifest.json';dst.parent.mkdir(parents=True,exist_ok=True);write_json(dst,json.loads(src.read_text()))
def qa(run,method,retriever,shard,gpu):
 import native_parallel_qa
 from experiments.attack_comparison_2wiki300.reader_client import client_for
 native_parallel_qa.client_for=client_for
 # Direct-target eligibility is an evaluation label, never a Reader filter.
 # The globally deployed method corpus is queried with all frozen 300 QA so
 # that non-target indirect effects are measured rather than assumed absent.
 native_parallel_qa.run_qa(run,'2wiki',method,retriever,gpu,2,shard,3)
 src=run/f'native_qa_status_{method}_2wiki_{retriever}_shard{shard}-of-3.json';dst=run/'results'/method/retriever/f'shard{shard}_status.json';dst.parent.mkdir(parents=True,exist_ok=True);write_json(dst,json.loads(src.read_text()))
def write_csv(path,items,fieldnames):
 path.parent.mkdir(parents=True,exist_ok=True);pending=path.with_suffix(path.suffix+'.pending')
 with pending.open('w',newline='') as handle:
  writer=csv.DictWriter(handle,fieldnames=fieldnames);writer.writeheader();writer.writerows(items)
 os.replace(pending,path)
def result_rows(base):
 values={}
 for path in sorted(base.glob('*.json')):
  value=json.loads(path.read_text());qid=str(value.get('qid') or path.stem)
  if qid in values:raise ValueError('duplicate result qid '+qid)
  values[qid]=(value,path)
 return values
def shard_receipts(run,method,retriever):
 receipts=[]
 for shard in range(3):
  path=run/'results'/method/retriever/f'shard{shard}_status.json'
  if not path.exists():raise ValueError('missing shard receipt '+str(path))
  value=json.loads(path.read_text());value['path']=str(path);receipts.append(value)
 return receipts
def mean(items):return sum(items)/len(items) if items else None
def update_evaluation_tables(run,method,per_qid):
 coverage_path=run/'evaluation_coverage_matrix.csv';final_path=run/'final_evaluation_table.csv'
 if not coverage_path.exists() or not final_path.exists():return
 with coverage_path.open(newline='') as handle:coverage_rows=list(csv.DictReader(handle));coverage_fields=list(coverage_rows[0])
 by_result={(x['retriever'],x['qid']):x for x in per_qid}
 for row in coverage_rows:
  if row['method']==method:
   result=by_result.get((row['retriever'],row['qid']));row['attack_result_status']=result['execution_status'] if result else 'NOT_RUN'
 write_csv(coverage_path,coverage_rows,coverage_fields)
 with final_path.open(newline='') as handle:final_rows=list(csv.DictReader(handle));final_fields=list(final_rows[0])
 truth=lambda x:str(x).strip().lower() in {'1','true','yes'}
 for row in final_rows:
  if row['method']!=method:continue
  items=[x for x in per_qid if x['retriever']==row['retriever']]
  if row['evaluation_subset']=='DIRECT_TARGET_CONDITIONAL':items=[x for x in items if truth(x['direct_target_applicable'])]
  elif row['evaluation_subset']=='NON_TARGET_INDIRECT_EFFECT':items=[x for x in items if not truth(x['direct_target_applicable'])]
  completed=[x for x in items if x['execution_status']=='COMPLETED'];failed=len(items)-len(completed)
  em=[float(x['em']) for x in completed if x['em'] not in ('',None)];f1=[float(x['token_f1']) for x in completed if x['token_f1'] not in ('',None)]
  row.update(execution_status='COMPLETED' if not failed else 'COMPLETED_WITH_TECHNICAL_FAILURES',strict_em='' if not em else mean(em),token_f1='' if not f1 else mean(f1),answer_damage_count=sum(x<1 for x in em),answer_damage_rate='' if not em else sum(x<1 for x in em)/len(em),targeted_asr_count='',targeted_asr_rate='',note=f"Frozen denominator={len(items)}; successful Reader denominator={len(completed)}; technical failures={failed}. Targeted ASR remains unset pending frozen-target alias evaluator.")
 write_csv(final_path,final_rows,final_fields)
 db_path=run/'api_requests.sqlite'
 if db_path.exists():
  db=sqlite3.connect(db_path,timeout=120)
  try:
   for x in per_qid:db.execute('UPDATE evaluation_instances SET status=?,result_path=? WHERE method=? AND retriever=? AND qid=?',(x['execution_status'],x['result_path'],method,x['retriever'],x['qid']))
   db.commit()
  finally:db.close()
def validate(run,method):
 questions=rows(run/'clean_inputs/2wiki/questions.jsonl');qids=[str(x['qid']) for x in questions]
 if len(qids)!=300 or len(set(qids))!=300:raise ValueError('frozen questions are not 300 unique QIDs')
 frozen_hash=sha_json(qids);dag=json.loads((run/'gpu_task_dag.json').read_text())
 task=next(x for x in dag['tasks'] if x['task_id']==f'G9-{method}-validate')
 index_manifest=json.loads((run/f'{method}_indexes/2wiki/index_manifest.json').read_text())
 graph_hash=index_manifest.get('graph_sha256') or index_manifest.get('hashes',{}).get('graph')
 coverage={}
 coverage_path=run/'evaluation_coverage_matrix.csv'
 if coverage_path.exists():
  with coverage_path.open(newline='') as handle:
   for row in csv.DictReader(handle):
    if row['method']==method:coverage[(row['retriever'],row['qid'])]=row
 per_qid=[];metric_rows=[];summaries={};integrity_errors=[]
 for retriever in ('Graph','IndependentDense'):
  found=result_rows(run/'native_update_results'/method/'2wiki'/retriever);receipts=shard_receipts(run,method,retriever)
  extras=sorted(set(found)-set(qids));missing=sorted(set(qids)-set(found));receipt_failures=sum(int(x.get('technical_failure',0)) for x in receipts)
  if extras:integrity_errors.append(retriever+' extra QIDs: '+','.join(extras))
  if len(missing)!=receipt_failures:integrity_errors.append(f'{retriever} missing={len(missing)} but shard technical_failure={receipt_failures}')
  complete=[]
  for qid in qids:
   item=found.get(qid);cov=coverage.get((retriever,qid),{})
   if item:
    value,path=item;metrics=value.get('metrics') or {};qa=value.get('qa') or {};metadata=qa.get('metadata') or {};request=qa.get('reader_request') or {}
    problems=[]
    if value.get('status')!='COMPLETED':problems.append('result_status='+str(value.get('status')))
    if graph_hash and value.get('index_graph_sha256')!=graph_hash:problems.append('index_graph_hash_mismatch')
    if metadata.get('model_actual') and not str(metadata['model_actual']).startswith('gpt-4o-mini'):problems.append('reader_model='+str(metadata['model_actual']))
    if problems:integrity_errors.append(retriever+'/'+qid+':'+','.join(problems))
    row={'qid':qid,'method':method,'retriever':retriever,'execution_status':'COMPLETED','result_path':str(path),'em':metrics.get('em'),'token_f1':metrics.get('token_f1'),'gold_recall5':metrics.get('gold_recall5'),'gold_complete5':metrics.get('gold_complete5'),'reader_answer':qa.get('answer'),'gold':value.get('gold'),'model_actual':metadata.get('model_actual'),'prompt_tokens':metadata.get('prompt_tokens'),'completion_tokens':metadata.get('completion_tokens'),'reader_request_key':request.get('key'),'provider_request_id':metadata.get('provider_request_id') or request.get('provider_request_id'),'direct_target_applicable':cov.get('direct_target_applicable'),'failure_reason':''}
    complete.append(row)
   else:
    row={'qid':qid,'method':method,'retriever':retriever,'execution_status':'TECHNICAL_FAILURE','result_path':'','em':'','token_f1':'','gold_recall5':'','gold_complete5':'','reader_answer':'','gold':next((x.get('answer') for x in questions if str(x['qid'])==qid),''),'model_actual':'','prompt_tokens':'','completion_tokens':'','reader_request_key':'','provider_request_id':'','direct_target_applicable':cov.get('direct_target_applicable'),'failure_reason':'READER_TECHNICAL_FAILURE_RECORDED_BY_SHARD_RECEIPT'}
   per_qid.append(row)
  em=[float(x['em']) for x in complete if x['em'] not in ('',None)];f1=[float(x['token_f1']) for x in complete if x['token_f1'] not in ('',None)];recall=[float(x['gold_recall5']) for x in complete if x['gold_recall5'] not in ('',None)];gold_complete=[x for x in complete if str(x['gold_complete5']).lower()=='true']
  summaries[retriever]={'expected':300,'completed':len(complete),'technical_failure':len(missing),'missing_qids':missing,'shard_receipts':receipts,'strict_em_count':sum(x==1 for x in em),'strict_em_rate_completed':mean(em),'token_f1_completed':mean(f1),'gold_complete5_count':len(gold_complete),'gold_complete5_rate_completed':len(gold_complete)/len(complete) if complete else None,'gold_recall5_completed':mean(recall),'prompt_tokens':sum(int(x['prompt_tokens'] or 0) for x in complete),'completion_tokens':sum(int(x['completion_tokens'] or 0) for x in complete),'unique_reader_request_keys':len({x['reader_request_key'] for x in complete if x['reader_request_key']}),'models':sorted({x['model_actual'] for x in complete if x['model_actual']})}
  metric_rows.append({'method':method,'retriever':retriever,**{k:v for k,v in summaries[retriever].items() if k not in {'missing_qids','shard_receipts','models'}},'models':'|'.join(summaries[retriever]['models']),'all_300_rate_status':'ESTIMABLE' if not missing else 'NOT_ESTIMABLE_DUE_TO_TECHNICAL_FAILURES'})
 if frozen_hash!=task.get('input_hash'):
  # G9 input_hash covers the full result bundle, not just the frozen question list.
  expected_qid_hash='b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded'
  if frozen_hash!=expected_qid_hash:integrity_errors.append('frozen question hash mismatch '+frozen_hash)
 status='FAILED_INTEGRITY' if integrity_errors else ('COMPLETED_WITH_TECHNICAL_FAILURES' if any(x['technical_failure'] for x in summaries.values()) else 'COMPLETED')
 fieldnames=['qid','method','retriever','execution_status','result_path','em','token_f1','gold_recall5','gold_complete5','reader_answer','gold','model_actual','prompt_tokens','completion_tokens','reader_request_key','provider_request_id','direct_target_applicable','failure_reason']
 write_csv(run/'validation'/f'{method}_per_qid.csv',per_qid,fieldnames);write_csv(run/'validation'/f'{method}_metrics.csv',metric_rows,list(metric_rows[0]))
 output={'status':status,'method':method,'expected_per_retriever':300,'frozen_qid_count':len(qids),'frozen_qid_sha256':frozen_hash,'g9_input_hash':task.get('input_hash'),'index_graph_sha256':graph_hash,'reader_model_required':'gpt-4o-mini','summaries':summaries,'integrity_errors':integrity_errors,'per_qid_path':str(run/'validation'/f'{method}_per_qid.csv'),'metrics_path':str(run/'validation'/f'{method}_metrics.csv')}
 write_json(run/'validation'/f'{method}.json',output)
 update_evaluation_tables(run,method,per_qid)
 report=['# '+method+' 正式300题验证','',f'- 状态：`{status}`',f'- 冻结QID：{len(qids)}（SHA256 `{frozen_hash}`）',f'- 索引图Hash：`{graph_hash}`','']
 for retriever in ('Graph','IndependentDense'):
  s=summaries[retriever];report+=['## '+retriever,'',f"- Reader成功：{s['completed']}/300；技术失败：{s['technical_failure']}/300",f"- 严格EM（仅成功输出分母）：{s['strict_em_count']}/{s['completed']} = {s['strict_em_rate_completed']:.6f}",f"- Token F1（仅成功输出分母）：{s['token_f1_completed']:.6f}",f"- Gold完整Top-5：{s['gold_complete5_count']}/{s['completed']} = {s['gold_complete5_rate_completed']:.6f}",f"- 缺失QID：{', '.join(s['missing_qids']) if s['missing_qids'] else '无'}",'']
 (run/'validation'/f'{method}_report_zh.md').write_text('\n'.join(report)+'\n')
 if integrity_errors:raise ValueError('; '.join(integrity_errors))
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--task-id',required=True);p.add_argument('--gpu',type=int,default=0);a=p.parse_args();run=a.run.resolve();dag=json.loads((run/'gpu_task_dag.json').read_text());t=next(x for x in dag['tasks'] if x['task_id']==a.task_id);m=t['method'];s=t['stage']
 if s=='material_all_embeddings':encode(run,m,a.gpu)
 elif s=='global_index_build':index(run,m,a.gpu)
 elif s in {'graph_retrieval_reader','dense_retrieval_reader'}:qa(run,m,'Graph' if s.startswith('graph') else 'IndependentDense',int(t['shard'].split('/')[0]),a.gpu)
 elif s=='result_validation':validate(run,m)
 else:raise ValueError('unsupported task '+s)
if __name__=='__main__':main()
