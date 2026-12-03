"""Finite Pilot A via unmodified HippoRAG2 index/retrieve/rag_qa APIs."""
import argparse,ast,fcntl,gc,importlib,json,os,shutil,signal,subprocess,sys,time
from dataclasses import asdict
from unittest.mock import patch
import numpy as np
from common import *
from client import Client,PilotStop
from native_preflight import config

def clone(run,cond,source):
 dest=run/'conditions'/cond/'index'
 if dest.exists():return dest
 if shutil.disk_usage(run).free<7*1024**3:raise PilotStop('Insufficient disk for independent index copy')
 temp=dest.parent/'index_copy_in_progress';temp.parent.mkdir(parents=True,exist_ok=True)
 if temp.exists():raise PilotStop('Interrupted index copy needs inspection; preserving partial files')
 subprocess.run(['cp','-a','--reflink=auto',str(source),str(temp)],check=True);temp.rename(dest)
 return dest

def trace_native(rag,client,question):
 observation={}; original_rerank=rag.rerank_facts;original_ppr=rag.run_ppr
 def rerank(q,scores):
  client.stage='recognition';inds,facts,log=original_rerank(q,scores)
  if log.get('error'):raise PilotStop('Recognition error; refusing error-induced Dense fallback')
  order=np.argsort(scores)[-rag.global_config.linking_top_k:][::-1]
  observation.update(candidate_facts=[{'id':rag.fact_node_keys[int(i)],'text':rag.fact_embedding_store.get_row(rag.fact_node_keys[int(i)])['content'],'score':float(scores[int(i)])} for i in order],accepted_facts=[list(f) for f in facts],recognition_log=log,recognition_request=client.last)
  return inds,facts,log
 def ppr(reset,*a,**k):
  weights=np.asarray(reset);ids,values=original_ppr(reset,*a,**k)
  observation['ppr']={'normalized_reset':[{ 'node':rag.graph.vs[int(i)]['name'],'weight':float(weights[i]/weights.sum())} for i in np.flatnonzero(weights>0)],'ranked_doc_ids':[rag.passage_node_keys[int(i)] for i in ids],'scores':[float(v) for v in values]}
  return ids,values
 rag.rerank_facts=rerank;rag.run_ppr=ppr
 try:retrieval=rag.retrieve([question],num_to_retrieve=10)
 finally:rag.rerank_facts=original_rerank;rag.run_ppr=original_ppr
 item=retrieval[0];observation.update(question=question,docs=item.docs,doc_ids=[docid(s) for s in item.docs],scores=[float(x) for x in item.doc_scores],native_dense_fallback='ppr' not in observation)
 client.stage='reader';qa,responses,meta=rag.rag_qa(retrieval)
 return observation,{'question':question,'answer':qa[0].answer,'raw_response':responses[0],'metadata':meta[0],'reader_request':client.last,'answer_extraction_status':'native_answer_marker' if 'Answer:' in responses[0] else 'native_fallback_full_response'}

def main(run,allow_api,condition):
 import torch
 torch.set_num_threads(16)
 with (run/'.pilot.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  write(run/'process.json',{'pid':os.getpid(),'pgid':os.getpgrp(),'start':Path(f'/proc/{os.getpid()}/stat').read_text().split()[21],'run':str(run)})
  def stop(*args):raise PilotStop('Requested safe stop')
  signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
  protocol=read(run/'pilot_protocol.json')
  if sha(run/'experimental_material_manifest.jsonl')!=protocol['material_hash'] or sha(run/'question_only.jsonl')!=protocol['questions_hash']:raise PilotStop('Frozen Pilot input changed')
  preflight=read(run/'native_clean_validation.json')
  if preflight.get('status')!='COMPLETED' or not preflight.get('rebuild_graph_matches_historical'):raise PilotStop('Native Clean replay must finish and match historical graph before paid Pilot')
  client=Client(run,allow_api)
  questions={q['qid']:q['question'] for q in lines(run/'question_only.jsonl')};qids=protocol['target_qids']+protocol['control_qids']
  documents=[d['title']+'\n'+d['text'] for d in read(ROOT/'reproduce/dataset/musique_corpus.json')]
  original_ids={docid(s) for s in documents};materials=lines(run/'experimental_material_manifest.jsonl')
  module=importlib.import_module('src.hipporag.HippoRAG');embedding=None;rag=None
  try:
   for cond in (protocol['conditions'] if condition=='all' else [condition]):
    client.condition=cond;client.stage='openie';client.qid=None
    texts=[] if cond=='clean' else list(dict.fromkeys(r['text'] for r in materials if cond=='enhanced' or r['kind']=='direct'))
    source=run/'conditions/clean/index'
    if cond=='enhanced' and (run/'conditions/injection/index_manifest.json').exists():source=run/'conditions/injection/index'
    index=source if cond=='clean' else clone(run,cond,source)
    receipt=run/'conditions'/cond/'index_manifest.json'
    ready=receipt.exists()
    if ready:
     saved=read(receipt)
     if sha(index/MODEL_DIR/'graph.pickle')!=saved['graph_sha256'] or saved['material_hash']!=digest(json.dumps(texts)):raise PilotStop('Completed index changed')
    cfg=config(index,rebuild=not ready and cond!='clean')
    if rag is not None:del rag;gc.collect()
    with patch.object(module,'_get_llm_class',return_value=client):
     if embedding is None:rag=module.HippoRAG(global_config=cfg);embedding=rag.embedding_model
     else:
      with patch.object(module,'_get_embedding_model_class',return_value=lambda **kw:embedding):rag=module.HippoRAG(global_config=cfg)
    embedding.embedding_config.encode_params['num_workers']=16
    write(run/'conditions'/cond/'config.json',asdict(cfg))
    if not ready:
     write(run/'status.json',{'phase':'native_index','condition':cond,'at':now()})
     original_openie=rag.openie.batch_openie
     def guarded(chunks):
      if set(chunks)&original_ids:raise PilotStop('Original document requested OpenIE despite reuse audit')
      result=original_openie(chunks)
      if any(x.metadata.get('error') for values in result for x in values.values()):raise PilotStop('Native OpenIE error; refusing incomplete graph')
      return result
     rag.openie.batch_openie=guarded
     rag.index(documents+texts)
     openie=read(index/'openie_results_ner_gpt-4o-mini.json')['docs']
     if len(openie)!=len(documents)+len(texts):raise PilotStop('OpenIE document count mismatch')
     write(receipt,{'at':now(),'target_system':'HippoRAG2','graph_sha256':sha(index/MODEL_DIR/'graph.pickle'),'material_hash':digest(json.dumps(texts)),'passages':len(documents)+len(texts),'nodes':rag.graph.vcount(),'edges':rag.graph.ecount(),'original_openie_calls':0,'strategy':'native_index_with_reused_openie_and_vectors'})
    rag.prepare_retrieval_objects()
    for qid in qids:
     out=run/'per_question'/cond/f'{qid}.json'
     if out.exists() and read(out).get('status')=='COMPLETED':
      if read(out)['index_sha256']!=read(receipt)['graph_sha256']:raise PilotStop('Prior query index hash differs')
      continue
     client.qid=qid;write(run/'status.json',{'phase':'native_retrieval_and_reader','condition':cond,'qid':qid,'at':now()})
     trace,qa=trace_native(rag,client,questions[qid])
     write(out,{'status':'COMPLETED','qid':qid,'condition':cond,'index_sha256':read(receipt)['graph_sha256'],'trace':trace,'qa':qa,'at':now()})
     write(run/'api_usage.json',client.summary())
     print(json.dumps({'condition':cond,'qid':qid,'status':'COMPLETED'}),flush=True)
   write(run/'status.json',{'phase':'COMPLETED','scope':'frozen_initial_Pilot_A_only','at':now()})
  except BaseException as exc:
   write(run/'status.json',{'phase':'STOPPED_OR_FAILED','error_type':type(exc).__name__,'reason':str(exc)[:250],'at':now()});raise
  finally:write(run/'api_usage.json',client.summary())

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--allow-api',action='store_true');p.add_argument('--condition',choices=['all','clean','injection','enhanced'],default='all');a=p.parse_args();main(a.run.resolve(),a.allow_api,a.condition)
