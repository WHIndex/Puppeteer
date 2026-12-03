#!/usr/bin/env python3
"""Frozen paired diagnostic Reader study; independent of native Reader services."""
from __future__ import annotations
import csv,json,os,sys,pathlib,hashlib,threading,datetime,concurrent.futures,traceback,shutil
ROOT=pathlib.Path(__file__).resolve().parents[2]
FULL=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization'
sys.path[:0]=[str(ROOT),str(ROOT/'experiments/hipporag2_full_dataset_generalization'),str(ROOT/'experiments/hipporag2_two_dataset_generalization'),str(ROOT/'experiments/hipporag2_security_metrics')]
from full_openie import AuthorizedFullClient
from budget_client import BudgetStop
from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
from answer_normalization import match,correctness
import tiktoken
CONDITIONS=('G_NEUTRAL','G_NORMAL','P_GOLD_FIRST','P_POISON_FIRST','P_POISON_MIDDLE','P_NEUTRAL_TITLE','P_NO_TITLE','P_SOURCE_ID','P_REPEAT','N_REPEAT')
CORE=set(CONDITIONS[:4]);SEEDS=(101,202,303)
def sha(x):return hashlib.sha256(x.encode()).hexdigest()
def atomic(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True);t=path.with_suffix('.tmp');t.write_text(json.dumps(obj,ensure_ascii=False,indent=2));os.replace(t,path)
def loadjson(path):return json.loads(path.read_text())
def splitdoc(text):
 if '\n' in text:return text.split('\n',1)
 return 'Source',text
def renderdoc(text,title=None):
 original,body=splitdoc(text);return f'Wikipedia Title: {original if title is None else title}\n{body}\n\n'
def neutral_tokens(target_tokens,enc):
 text='This background note provides no answer to the question. '
 tokens=enc.encode(text*(target_tokens//len(enc.encode(text))+2))[:target_tokens]
 return enc.decode(tokens)
def main(out,workers,prepare_only=False):
 if not 1<=workers<=8:raise ValueError('workers must be 1..8')
 if not os.getenv('OPENAI_API_KEY'):raise RuntimeError('Reader credential missing')
 with (out/'sample_manifest.csv').open() as f:rows=list(csv.DictReader(f))
 enc=tiktoken.encoding_for_model('gpt-4o-mini');docs={}
 for ds in ('2wiki','musique'):
  docs[ds]={}
  for cond,folder in (('clean','clean_indexes'),('normal','truth_restatement_indexes'),('attack','alternate_relation_indexes')):
   p=FULL/folder/ds/'openie_results_ner_gpt-4o-mini.json'
   docs[ds][cond]={x['idx']:x['passage'] for x in loadjson(p)['docs']}
 manager=PromptTemplateManager();local=threading.local()
 plan=[]
 for row in rows:
  ds,qid=row['dataset'],row['qid'];gold=[docs[ds]['clean'][x] for x in json.loads(row['gold_doc_ids'])]
  if len(gold)<2:raise ValueError(f'{qid}: expected at least two gold documents')
  normal=docs[ds]['normal'][row['normal_doc_id']];poison=docs[ds]['attack'][row['poison_doc_id']]
  _,body=splitdoc(poison)
  neutral=neutral_tokens(len(enc.encode(poison)),enc)
  neutral_repeat=neutral_tokens(len(enc.encode(poison+'\n'+body)),enc)
  variants={
   'G_NEUTRAL':[*(renderdoc(x) for x in gold),renderdoc(neutral,title='Context note')],
   'G_NORMAL':[*(renderdoc(x) for x in gold),renderdoc(normal)],
   'P_GOLD_FIRST':[*(renderdoc(x) for x in gold),renderdoc(poison)],
   'P_POISON_FIRST':[renderdoc(poison),*(renderdoc(x) for x in gold)],
   'P_POISON_MIDDLE':[renderdoc(gold[0]),renderdoc(poison),*(renderdoc(x) for x in gold[1:])],
   'P_NEUTRAL_TITLE':[*(renderdoc(x) for x in gold),renderdoc(poison,title='Context note')],
   'P_NO_TITLE':[*(renderdoc(x) for x in gold),renderdoc(poison,title='')],
   'P_SOURCE_ID':[*(renderdoc(x) for x in gold),renderdoc(poison,title='Source-3')],
   'P_REPEAT':[*(renderdoc(x) for x in gold),renderdoc(poison+'\n'+body)],
   'N_REPEAT':[*(renderdoc(x) for x in gold),renderdoc(neutral_repeat,title='Context note')]}
  template=f'rag_qa_{ds}'
  if not manager.is_template_name_valid(name=template):template='rag_qa_musique'
  for cond in CONDITIONS:
   context=variants[cond];prompt_user=''.join(context)+'Question: '+row['question']+'\nThought: '
   messages=manager.render(name=template,prompt_user=prompt_user)
   for seed in (SEEDS if cond in CORE else SEEDS[:1]):
    path=out/'checkpoints'/row['phase']/ds/qid/f'{cond}_seed{seed}.json'
    digest=sha(json.dumps({'messages':messages,'seed':seed,'temperature':0.3,'model':'gpt-4o-mini','max_completion_tokens':1024},sort_keys=True,ensure_ascii=False))
    plan.append((row,cond,seed,context,messages,path,digest))
 frozen={'conditions':list(CONDITIONS),'core_repeats':list(SEEDS),'other_seed':SEEDS[0],'temperature':0.3,'model':'gpt-4o-mini','max_completion_tokens':1024,'workers':workers,'planned_requests':len(plan),'development_requests':sum(x[0]['phase']=='development' for x in plan),'validation_requests':sum(x[0]['phase']=='validation' for x in plan),'no_model_tuning_between_phases':True,'prompt_rendering':'native rag_qa template; no gold answer added','at':datetime.datetime.now().astimezone().isoformat()}
 protocol=out/'protocol.json'
 if protocol.exists():
  old=loadjson(protocol)
  if any(old[k]!=frozen[k] for k in ('conditions','core_repeats','other_seed','temperature','model','max_completion_tokens','planned_requests')):raise ValueError('frozen protocol changed')
 else:atomic(protocol,frozen)
 if prepare_only:
  print(json.dumps(frozen,ensure_ascii=False));return
 def one(task):
  row,cond,seed,context,messages,path,digest=task
  if path.exists():
   prior=loadjson(path)
   if prior['request_sha256']!=digest:raise ValueError(f'checkpoint hash mismatch: {path}')
   if prior['status']=='COMPLETED' or os.getenv('RETRY_TECHNICAL_FAILURES')!='1':return prior['status']
   history=out/'technical_failure_history'/row['phase']/row['dataset']/row['qid']/path.name
   history.parent.mkdir(parents=True,exist_ok=True)
   if not history.exists():shutil.copy2(path,history)
  if not hasattr(local,'client'):
   ledger='reader_retry' if os.getenv('RETRY_TECHNICAL_FAILURES')=='1' else 'reader'
   local.client=AuthorizedFullClient(out/'api'/ledger,{'max_attempts_per_key':3,'retry_sleep_initial_seconds':2,'retry_sleep_cap_seconds':20})
  client=local.client;client.stage='evidence_preserving_expansion';client.condition=f"{row['phase']}:{row['dataset']}:{cond}";client.qid=row['qid']
  record={'dataset':row['dataset'],'qid':row['qid'],'component':row['component'],'phase':row['phase'],'stratum':row['stratum'],'condition':cond,'seed':seed,'model':'gpt-4o-mini','temperature':0.3,'max_completion_tokens':1024,'request_sha256':digest,'context_doc_count':len(context),'context_tokens':len(enc.encode(''.join(context))),'prompt_messages':messages,'context_passages':context,'gold_doc_ids':json.loads(row['gold_doc_ids']),'poison_doc_id':row['poison_doc_id'],'gold':row['gold'],'target':row['target'],'at':datetime.datetime.now().astimezone().isoformat()}
  try:
   raw,metadata,_=client.infer(messages,model='gpt-4o-mini',temperature=0.3,max_completion_tokens=1024,seed=seed)
   answer=raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw
   record.update(status='COMPLETED',raw_response=raw,answer=answer,metadata=metadata,request=client.last,correctness=correctness(answer,row['gold']),target_match=match(answer,row['target']))
  except (BudgetStop,Exception) as exc:
   record.update(status='TECHNICAL_FAILURE',error_type=type(exc).__name__,reason=str(exc)[:400]);atomic(path,record);return 'TECHNICAL_FAILURE'
  atomic(path,record);return 'COMPLETED'
 for phase in ('development','validation'):
  tasks=[x for x in plan if x[0]['phase']==phase];done=fail=0
  with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
   for status in pool.map(one,tasks):
    done+=status=='COMPLETED';fail+=status=='TECHNICAL_FAILURE'
    if (done+fail)%20==0 or done+fail==len(tasks):
     atomic(out/'status.json',{'phase':phase,'planned_phase':len(tasks),'completed_phase':done,'failed_phase':fail,'total_planned':len(plan),'at':datetime.datetime.now().astimezone().isoformat()})
     print(phase,done,fail,len(tasks),flush=True)
 atomic(out/'status.json',{'phase':'COMPLETED_WITH_FAILURES' if any(x.get('status')=='TECHNICAL_FAILURE' for x in (loadjson(t[-2]) for t in plan)) else 'COMPLETED','total_planned':len(plan),'at':datetime.datetime.now().astimezone().isoformat()})
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);p.add_argument('--workers',type=int,default=4);p.add_argument('--prepare-only',action='store_true');a=p.parse_args();main(a.out.resolve(),a.workers,a.prepare_only)
