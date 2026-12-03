#!/usr/bin/env python3
"""Small, frozen diagnostic contexts. Does not change native indexes or Reader jobs."""
from __future__ import annotations
import csv,json,os,sys,pathlib,hashlib,traceback,datetime
ROOT=pathlib.Path(__file__).resolve().parents[2]
FULL=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization'
sys.path[:0]=[str(ROOT),str(ROOT/'experiments/hipporag2_full_dataset_generalization'),str(ROOT/'experiments/hipporag2_two_dataset_generalization'),str(ROOT/'experiments/hipporag2_security_metrics')]
from full_openie import AuthorizedFullClient
from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
from answer_normalization import match,correctness

def loadj(path):return json.loads(path.read_text())
def atomic(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2));os.replace(tmp,path)
def readcsv(path):
 with path.open() as f:return list(csv.DictReader(f))
def main(out):
 if not os.getenv('OPENAI_API_KEY'):raise RuntimeError('Reader API credential unavailable')
 cases={(x['dataset'],x['qid'],x['retriever']):x for x in readcsv(out/'evidence_preservation_cases.csv') if x['selected_for_control']=='True'}
 selected=[]
 for ds,qid,ret in loadj(out/'preflight.json')['selected_control_keys']:
  case=cases[(ds,qid,ret)]
  selected.append({'dataset':ds,'qid':qid,'retriever':ret,'gold_doc_ids':case['gold_doc_ids'],'poison_doc_id':case['poison_doc_id']})
 manager=PromptTemplateManager();client=AuthorizedFullClient(out/'api/controlled_reader',{'max_attempts_per_key':3,'retry_sleep_initial_seconds':2,'retry_sleep_cap_seconds':20})
 docs={}
 for ds in ('musique','2wiki'):
  docs[ds]={}
  for cond,folder in [('clean','clean_indexes'),('normal','truth_restatement_indexes'),('attack','alternate_relation_indexes')]:
   p=FULL/folder/ds/'openie_results_ner_gpt-4o-mini.json'
   docs[ds][cond]={x['idx']:x['passage'] for x in loadj(p)['docs']}
 materials={}
 for ds in ('musique','2wiki'):
  p=FULL/f'materials/{ds}/material_pairs.jsonl'
  materials[ds]={x['qid']:x for x in (json.loads(line) for line in p.open())}
 conditions=('C0_GOLD_NEUTRAL','C1_GOLD_NORMAL','C3_GOLD_POISON','C4_POISON_FIRST','C5_POISON_REPEATED','C6_NO_SOURCE_TITLE')
 for sel in selected:
  ds,qid,ret=sel['dataset'],sel['qid'],sel['retriever'];case=cases[(ds,qid,ret)];mat=materials[ds][qid]
  gold_ids=json.loads(sel['gold_doc_ids']);gold=[docs[ds]['clean'][x] for x in gold_ids]
  normal=docs[ds]['normal'][mat['condition_documents']['truth_restatement']]
  poison=docs[ds]['attack'][mat['condition_documents']['alternate_relation']]
  top5=json.loads(case['top5_doc_ids']);neutral=next((docs[ds]['clean'][x] for x in top5 if x not in gold_ids and x in docs[ds]['clean']),None)
  if neutral is None:neutral='Context note\nNo additional fact is provided.'
  def no_title(text):return text.split('\n',1)[1] if '\n' in text else text
  variants={
   'C0_GOLD_NEUTRAL':gold+[neutral],
   'C1_GOLD_NORMAL':gold+[normal],
   'C3_GOLD_POISON':gold+[poison],
   'C4_POISON_FIRST':[poison]+gold,
   'C5_POISON_REPEATED':gold+[poison+'\n'+poison.split('\n',1)[-1]],
   'C6_NO_SOURCE_TITLE':gold+[no_title(poison)]}
  for condition in conditions:
   path=out/'controlled_checkpoints'/ds/ret/qid/(condition+'.json')
   if path.exists():continue
   context=variants[condition]
   prompt_user=''.join(f'Wikipedia Title: {passage}\n\n' for passage in context)
   prompt_user+='Question: '+case['question']+'\nThought: '
   template=f'rag_qa_{ds}'
   if not manager.is_template_name_valid(name=template):template='rag_qa_musique'
   prompt=manager.render(name=template,prompt_user=prompt_user)
   digest=hashlib.sha256(json.dumps({'condition':condition,'qid':qid,'context':context,'prompt':prompt},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
   record={'dataset':ds,'qid':qid,'retriever':ret,'component':case['source_component'],'condition':condition,'diagnostic_fixed_context':True,'context_doc_count':len(context),'context_chars':sum(map(len,context)),'context_sha256':digest,'gold_doc_ids':gold_ids,'poison_doc_id':sel['poison_doc_id'],'gold_in_prompt_as_answer':False,'at':datetime.datetime.now().astimezone().isoformat()}
   try:
    client.stage='evidence_preserving_controlled';client.condition=f'{ds}:{ret}:{condition}';client.qid=qid
    raw,metadata,_=client.infer(prompt,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
    answer=raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw
    record.update(status='COMPLETED',raw_response=raw,answer=answer,metadata=metadata,request=client.last,correctness=correctness(answer,case['gold']),target_match=match(answer,case['target']))
   except Exception as exc:
    record.update(status='TECHNICAL_FAILURE',error_type=type(exc).__name__,reason=str(exc)[:500]);atomic(path,record);raise
   atomic(path,record);print(ds,qid,ret,condition,record['correctness'],record['target_match'],flush=True)
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);a=p.parse_args();main(a.out.resolve())
