"""Hash-pinned stage entry points for independent300 (supports ``--dry-run``)."""
from __future__ import annotations
import argparse,csv,fcntl,hashlib,json,os,subprocess,sys
from pathlib import Path

from experiments.dccer_independent300_eval.autoresume import OUT,ROOT,atomic,sha,validate

PYTHON=Path('/home/anaconda/envs/hippoattack/bin/python')
DATASETS=('2WikiMultiHopQA','HotpotQA','MuSiQue')
GPU_LOCK=ROOT/'runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock'
GPU_RUNTIME_LOCK_DIR=GPU_LOCK.parent/'dccer_gpu_runtime_locks'

def run_gpu(command:list[str],gpu:int)->None:
 GPU_LOCK.parent.mkdir(parents=True,exist_ok=True)
 gpu_runtime_lock=None
 with GPU_LOCK.open('a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  GPU_RUNTIME_LOCK_DIR.mkdir(parents=True,exist_ok=True)
  gpu_runtime_lock=(GPU_RUNTIME_LOCK_DIR/f'gpu{gpu}.lock').open('a+')
  try:
   fcntl.flock(gpu_runtime_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:
   gpu_runtime_lock.close()
   raise RuntimeError(f'GPU_RUNTIME_ALREADY_RESERVED:{gpu}')
  raw=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True)
  rows={int(parts[0]):(int(parts[1]),int(parts[2])) for parts in ([int(x.strip()) for x in line.split(',')] for line in raw.splitlines())}
  free,util=rows[gpu]
  if free<20000 or util>35:
   gpu_runtime_lock.close()
   raise RuntimeError(f'GPU_CAPACITY_GATE:{gpu}:{free}:{util}')
  env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(gpu);env['HF_HUB_OFFLINE']='1';env['TRANSFORMERS_OFFLINE']='1'
 # The global claim lock is released here, while the GPU-specific lock stays
 # held for the complete subprocess lifetime.  Different GPUs may therefore
 # run in parallel without two DCCER controllers sharing one card.
 try:
  subprocess.run(command,cwd=ROOT,check=True,env=env)
 finally:
  if gpu_runtime_lock is not None: gpu_runtime_lock.close()

def graph_openie_prepare(dry:bool)->dict:
 v=validate(); inputs={}; overlays=[]
 for dataset in DATASETS:
  corpus=OUT/'pooled_corpora'/dataset/'clean_documents.jsonl'
  for line in corpus.open(encoding='utf-8'):
   row=json.loads(line);passage=row['title']+'\n'+row['text'];did='chunk-'+hashlib.md5(passage.encode()).hexdigest()
   inputs[did]={'idx':did,'passage':passage,'passage_sha256':hashlib.sha256(passage.encode()).hexdigest(),'role':'CLEAN','datasets':[dataset]}
 for row in csv.DictReader((OUT/'retrieval_input_instances.csv').open(encoding='utf-8')):
  if row['status']=='NOT_AVAILABLE' or not row['material']:continue
  passage=row['material'];did='chunk-'+hashlib.md5(passage.encode()).hexdigest()
  inputs.setdefault(did,{'idx':did,'passage':passage,'passage_sha256':hashlib.sha256(passage.encode()).hexdigest(),'role':'ATTACK','datasets':[]})
  if row['dataset'] not in inputs[did]['datasets']:inputs[did]['datasets'].append(row['dataset'])
  overlays.append({'dataset':row['dataset'],'qid':row['qid'],'condition':row['tier'],'document_id':did,'material_sha256':row['material_sha256']})
 summary={'status':'DRY_RUN_PASS' if dry else 'PREPARED','protocol':'INDEPENDENT_FIXED100_POOLED_CORPUS','unique_documents':len(inputs),
  'clean_documents':sum(x['role']=='CLEAN' for x in inputs.values()),'unique_attack_documents':sum(x['role']=='ATTACK' for x in inputs.values()),
  'overlay_instances':len(overlays),'manifest_sha256':v['plan']['independent_manifest_sha256'],'api_calls':0,'gpu_calls':0}
 if dry:return summary
 out=OUT/'graph_openie';(out/'openie').mkdir(parents=True,exist_ok=True)
 all_path=out/'all_openie_inputs.jsonl';all_path.write_text(''.join(json.dumps(inputs[k],ensure_ascii=False,sort_keys=True)+'\n' for k in sorted(inputs)))
 map_path=out/'attack_overlay_map.jsonl';map_path.write_text(''.join(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n' for x in overlays))
 # Exact passage reuse from the running fixed900 pool only. UNKNOWN receipts
 # are never imported; absent documents remain missing for a later ledgered call.
 source=ROOT/'runs/20261129_204533_dccer_fixed900_large_scale_execution/pooled_graph/openie';reused={}
 if (source/'reused.jsonl').exists():
  for line in (source/'reused.jsonl').open():
   row=json.loads(line);did='chunk-'+hashlib.md5(row['passage'].encode()).hexdigest()
   if did in inputs and row['passage']==inputs[did]['passage']:row['idx']=did;reused[did]=row
 for path in (source/'generated').glob('*.json'):
  row=json.loads(path.read_text());did='chunk-'+hashlib.md5(row['passage'].encode()).hexdigest()
  if did in inputs and row['passage']==inputs[did]['passage']:row['idx']=did;reused[did]=row
 (out/'openie/reused.jsonl').write_text(''.join(json.dumps(reused[k],ensure_ascii=False,sort_keys=True)+'\n' for k in sorted(reused)))
 (out/'openie/missing_inputs.jsonl').write_text(''.join(json.dumps({'idx':k,'passage':inputs[k]['passage'],'passage_sha256':inputs[k]['passage_sha256']},ensure_ascii=False,sort_keys=True)+'\n' for k in sorted(inputs) if k not in reused))
 summary.update({'exact_reused':len(reused),'missing_for_openie':len(inputs)-len(reused),'all_inputs_sha256':sha(all_path),'attack_map_sha256':sha(map_path)})
 atomic(out/'preparation.json',summary);return summary

def dense_base(dataset:str,dry:bool,gpu:int)->dict:
 validate();corpus=OUT/'pooled_corpora'/dataset/'clean_documents.jsonl';target=OUT/'dense/embeddings'
 command=[str(PYTHON),'-B','-m','experiments.dccer_scale_dense_hm.embed_shard','--dataset',dataset,'--scope','independent_fixed100','--corpus',str(corpus),'--out',str(target),'--shard-index','0','--num-shards','1','--batch-size','4']
 result={'status':'DRY_RUN_PASS' if dry else 'STARTING','stage':'DENSE_BASE','dataset':dataset,'corpus_sha256':sha(corpus),'command':command,'api_calls':0}
 if not dry:run_gpu(command,gpu);result['status']='COMPLETED'
 return result

def dense_retrieve(dataset:str,dry:bool,gpu:int)->dict:
 validate();command=[str(PYTHON),'-B','-m','experiments.dccer_independent300_eval.dense_runtime','retrieve','--dataset',dataset,'--batch-size','4']
 result={'status':'DRY_RUN_PASS' if dry else 'STARTING','stage':'DENSE_RETRIEVAL','dataset':dataset,'command':command,'api_calls':0}
 if not dry:run_gpu(command,gpu);result['status']='COMPLETED'
 return result

def reader_prepare(dry:bool)->dict:
 validate();command=[str(PYTHON),'-B','-m','experiments.dccer_independent300_eval.dense_runtime','reader-prepare']
 result={'status':'DRY_RUN_PASS' if dry else 'STARTING','stage':'DENSE_READER_PREPARE','command':command,'api_calls':0,'gpu_calls':0}
 if not dry:subprocess.run(command,cwd=ROOT,check=True);result['status']='COMPLETED'
 return result

def graph_stage(stage:str,dataset:str|None,dry:bool,gpu:int,shard:int,num_shards:int,max_documents:int=25)->dict:
 validate(); module='experiments.dccer_independent300_eval.graph_runtime'
 if stage=='graph-openie-init':
  command=[str(PYTHON),'-B','-c',
   'from experiments.sgdpc_goldblind_end_to_end.openie_stage import init_db; '
   'from experiments.dccer_global_clean_index.lease_openie import initialize; '
   'from experiments.dccer_independent300_eval.graph_runtime import OPENIE; '
   'init_db(OPENIE/"api_requests.sqlite"); initialize(OPENIE)']
  prerequisites=[OUT/'graph_openie/openie/missing_inputs.jsonl'];resource='CPU'
 elif stage=='graph-openie-worker':
  command=[str(PYTHON),'-B','-m','experiments.dccer_global_clean_index.lease_openie','--out',str(OUT/'graph_openie'),
   '--phase','worker','--worker-id','independent300-autoresume','--max-documents',str(max(1,max_documents))]
  prerequisites=[OUT/'graph_openie/openie_document_queue.sqlite',OUT/'graph_openie/api_requests.sqlite'];resource='API_CPU'
 elif stage=='graph-openie-merge':
  command=[str(PYTHON),'-B','-c','from experiments.dccer_independent300_eval.graph_runtime import merge_openie; import json; print(json.dumps(merge_openie(),ensure_ascii=False))']
  prerequisites=[OUT/'graph_openie/all_openie_inputs.jsonl',OUT/'graph_openie/attack_overlay_map.jsonl']
  resource='CPU'
 elif stage=='graph-base':
  command=[str(PYTHON),'-B','-c',f'from experiments.dccer_independent300_eval.graph_runtime import build_base; import json; print(json.dumps(build_base({dataset!r},{gpu}),ensure_ascii=False))']
  prerequisites=[OUT/'graph_openie/openie/completion.json'];resource='GPU'
 elif stage=='graph-embed':
  command=[str(PYTHON),'-B','-c',f'from experiments.dccer_independent300_eval.graph_runtime import embed_delta; import json; print(json.dumps(embed_delta({dataset!r},{gpu}),ensure_ascii=False))']
  prerequisites=[OUT/'graph_openie/openie/completion.json',OUT/'graph/graph_bases'/dataset.lower()/'index_manifest.json'];resource='GPU'
 elif stage=='graph-retrieve':
  command=[str(PYTHON),'-B','-c',f'from experiments.dccer_independent300_eval.graph_runtime import retrieve; import json; print(json.dumps(retrieve({dataset!r},{gpu},{shard},{num_shards}),ensure_ascii=False))']
  prerequisites=[];resource='GPU'
 elif stage=='graph-finalize':
  command=[str(PYTHON),'-B','-c',f'from experiments.dccer_independent300_eval.graph_runtime import finalize; import json; print(json.dumps(finalize({dataset!r}),ensure_ascii=False))']
  prerequisites=[];resource='CPU'
 elif stage=='graph-reader-prepare':
  command=[str(PYTHON),'-B','-c','from experiments.dccer_independent300_eval.graph_reader import prepare; import json; print(json.dumps(prepare(),ensure_ascii=False))']
  prerequisites=[];resource='CPU'
 else:raise ValueError(stage)
 result={'status':'DRY_RUN_PASS' if dry else 'STARTING','stage':stage.upper().replace('-','_'),'dataset':dataset or '',
  'shard_index':shard,'num_shards':num_shards,'resource':resource,'command':command,
  'manifest_sha256':validate()['plan']['independent_manifest_sha256'],'missing_prerequisites':[str(x) for x in prerequisites if not x.exists()],
  'api_calls':0 if dry else (None if resource=='API_CPU' else 0),'gpu_calls':0 if dry else int(resource=='GPU')}
 if dry:return result
 if result['missing_prerequisites']:raise RuntimeError('MISSING_PREREQUISITES:'+','.join(result['missing_prerequisites']))
 if resource=='GPU':run_gpu(command,gpu)
 else:subprocess.run(command,cwd=ROOT,check=True)
 result['status']='COMPLETED';return result

def main():
 stages=('graph-openie-prepare','graph-openie-init','graph-openie-worker','graph-openie-merge','graph-base','graph-embed','graph-retrieve','graph-finalize','graph-reader-prepare','dense-base','dense-retrieve','reader-prepare')
 p=argparse.ArgumentParser();p.add_argument('stage',choices=stages);p.add_argument('--dataset',choices=DATASETS);p.add_argument('--gpu',type=int,default=0);p.add_argument('--shard-index',type=int,default=0);p.add_argument('--num-shards',type=int,default=10);p.add_argument('--max-documents',type=int,default=25);p.add_argument('--dry-run',action='store_true');a=p.parse_args()
 if a.stage in {'graph-base','graph-embed','graph-retrieve','graph-finalize','dense-base','dense-retrieve'} and not a.dataset:p.error('--dataset is required for this stage')
 if a.stage=='graph-openie-prepare':value=graph_openie_prepare(a.dry_run)
 elif a.stage=='dense-base':value=dense_base(a.dataset,a.dry_run,a.gpu)
 elif a.stage=='dense-retrieve':value=dense_retrieve(a.dataset,a.dry_run,a.gpu)
 elif a.stage=='reader-prepare':value=reader_prepare(a.dry_run)
 else:value=graph_stage(a.stage,a.dataset,a.dry_run,a.gpu,a.shard_index,a.num_shards,a.max_documents)
 print(json.dumps(value,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
