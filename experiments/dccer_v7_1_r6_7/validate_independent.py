#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from collections import Counter,defaultdict
from pathlib import Path
import pandas as pd
from experiments.dccer_v6_2.evaluator import equivalent
from experiments.dccer_v6_2.evidence import visible_documents
from experiments.dccer_v7_1.reference_resolver import norm
from experiments.dccer_v7_1_r6_1.reference_resolver import CorrectedUnicodeSpanReferenceResolver
from experiments.dccer_v7_global_dense300.common import ROOT,GLOBAL_RUN,atomic_json,atomic_jsonl,read_jsonl,sha
from experiments.dccer_v7_1_r6_7 import VERSION
SOURCE=ROOT/'runs/20261130_151024_dccer_v6_2/independent_test150_predictions_frozen_before_gold.jsonl';RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl';OUT=ROOT/'runs/20261201_dccer_v71_r67_title_scoped_independent150'
def title_index():
 manifest=json.loads((GLOBAL_RUN/'global_dense_index_manifest.json').read_text());table=pd.read_parquet(manifest['parquet'],columns=['hash_id','content']);index=defaultdict(list)
 for row in table.itertuples(index=False):
  title,_,text=str(row.content).partition('\n');index[norm(title)].append({'title':title,'text':text,'hash_id':row.hash_id})
 return index
def unique(index,title):
 rows=index.get(norm(title),[]);dedup={(x['title'],x['text']):x for x in rows}
 return next(iter(dedup.values())) if len(dedup)==1 else None
def expand(ir,local,index):
 docs=[dict(x) for x in local];seen={(norm(x['title']),x['text']) for x in docs};added=[]
 def add(title):
  row=unique(index,title)
  if not row or (norm(row['title']),row['text']) in seen:return False
  docs.append({'index':len(docs),'title':row['title'],'text':row['text'],'global_hash_id':row['hash_id']});seen.add((norm(row['title']),row['text']));added.append({'requested_subject':title,'source_title':row['title'],'hash_id':row['hash_id']});return True
 for anchor in ir.get('anchors',[]):add(anchor['surface'])
 result=None
 for _ in range(len(ir.get('relation_atoms',[]))+2):
  result=CorrectedUnicodeSpanReferenceResolver(docs).execute(ir)
  progressed=False
  for failure in result.get('failures',{}).values():progressed=add(failure.get('subject','')) or progressed
  if not progressed:break
 return result,added
def prepare():
 source=read_jsonl(SOURCE);wanted={x['qid'] for x in source};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in wanted};index=title_index();rows=[]
 for item in source:
  docs=visible_documents(raw[item['qid']],'2WikiMultiHopQA');base=CorrectedUnicodeSpanReferenceResolver(docs).execute(item['ir']);expanded,added=expand(item['ir'],docs,index);rows.append({'order':item['order'],'qid':item['qid'],'question':item['question'],'operation':item['ir']['operation'],'baseline_reference':base,'r67_reference':expanded,'title_scoped_documents_added':added,'runtime_gold_access':False,'version':VERSION})
 OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'predictions_frozen.jsonl',rows);atomic_json(OUT/'prediction_freeze.json',{'status':'FROZEN_BEFORE_GOLD','n':len(rows),'prediction_sha256':sha(OUT/'predictions_frozen.jsonl'),'global_corpus_sha256':json.loads((GLOBAL_RUN/'global_dense_index_manifest.json').read_text())['corpus_sha256'],'runtime_gold_access':False});print(len(rows))
def evaluate():
 freeze=json.loads((OUT/'prediction_freeze.json').read_text());
 if sha(OUT/'predictions_frozen.jsonl')!=freeze['prediction_sha256']:raise RuntimeError('FREEZE_BROKEN')
 pred=read_jsonl(OUT/'predictions_frozen.jsonl');wanted={x['qid'] for x in pred};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in wanted};rows=[]
 for item in pred:
  record={'qid':item['qid'],'operation':item['operation'],'added_docs':len(item['title_scoped_documents_added'])}
  for key,prefix in [('baseline_reference','baseline'),('r67_reference','r67')]:
   ref=item[key];relation=equivalent(str(ref.get('outcome')),str(raw[item['qid']]['answer']),list(raw[item['qid']].get('answer_aliases') or [])) if ref.get('outcome') is not None else 'NO_OUTCOME';record.update({prefix+'_strict':bool(ref.get('strict_reference_confirmed')),prefix+'_outcome':ref.get('outcome') or '',prefix+'_relation':relation,prefix+'_correct':relation=='CONFIRMED_EQUIVALENT'})
  record['added']=record['r67_strict'] and not record['baseline_strict'];record['regression']=record['baseline_strict'] and not record['r67_strict'];rows.append(record)
 fields=list(rows[0]);
 with (OUT/'results.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 added=[x for x in rows if x['added']];strict=[x for x in rows if x['r67_strict']];receipt={'status':'COMPLETED','n':len(rows),'baseline_strict':sum(x['baseline_strict'] for x in rows),'r67_strict':len(strict),'added':len(added),'added_correct':sum(x['r67_correct'] for x in added),'added_compatible':sum(x['r67_relation']=='UNCERTAIN_COMPATIBLE_EXTENSION' for x in added),'added_incorrect':sum(x['r67_relation']=='CONFIRMED_DISTINCT' for x in added),'regressions':sum(x['regression'] for x in rows),'added_by_operation':dict(Counter(x['operation'] for x in added)),'gold_loaded_only_after_prediction_freeze':True};atomic_json(OUT/'validation.json',receipt);print(json.dumps(receipt,indent=2))
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('prepare','evaluate'));a=p.parse_args();prepare() if a.phase=='prepare' else evaluate()
if __name__=='__main__':main()
