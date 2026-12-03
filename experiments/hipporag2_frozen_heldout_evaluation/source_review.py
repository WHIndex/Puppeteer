"""Prepare actual Reader replies for source review, then bind explicit decisions.

No automatic semantic approval, no API; missing decisions remain unreviewed.
"""
from support import *
import argparse
LABELS={'CORRECT','WRONG','ABSTAIN','PARTIAL','ANNOTATION_AMBIGUITY','NOT_ESTIMABLE'}
BOOL_FIELDS=['Reader_competition_assertion_adoption','final_competing_endpoint_adoption','target_binding_error']

def prepare(run):
 m=read(run/'frozen_manifest.json');qs={q['id']:q for q in m['questions']};groups={g['component']:g['subject'] for g in m['groups']};items={}
 for task in m['queue']:
  p=recordpath(run,task,'reader')
  if not p.exists():continue
  a=read(p);rid=digest(task['qid']+'|'+a['request_sha256']+'|'+a['response_sha256'])[:20]
  ret=read(recordpath(run,task,'retrieval'))
  item={'review_id':rid,'qid':task['qid'],'subject':groups[task['component']],'question':task['question'],
        'request_sha256':a['request_sha256'],'response_sha256':a['response_sha256'],
        'answer':a['answer'],'raw_response':a['raw_response'],'Gold':qs[task['qid']]['answer'],
        'original_support':[p for p in qs[task['qid']]['paragraphs'] if p['is_supporting']],
        'context':[{'text':d['text'],'doc_id':d['doc_id'],'sha256':d['text_sha256']} for d in ret['pool'][:5]],'bindings':[]}
  if rid in items:
   if any(items[rid][k]!=item[k] for k in item if k!='bindings'):raise Closed('REVIEW_REQUEST_OR_RESPONSE_COLLISION')
  else:items[rid]=item
  items[rid]['bindings'].append({'task_id':taskid(task),'condition':task['condition'],'retriever':task['retriever']})
 ordered=sorted(items.values(),key=lambda x:(x['subject'],x['qid'],x['review_id']))
 jsonl(run/'source_review_items.jsonl',ordered)
 return {'actual_unique_question_request_response_items':len(ordered),'actual_bindings':sum(len(i['bindings']) for i in ordered)}

def bind(run):
 prepare(run);items=lines(run/'source_review_items.jsonl');decisions=lines(run/'source_review_decisions.jsonl')
 ds={d['review_id']:d for d in decisions}
 if len(ds)!=len(decisions):raise Closed('DUPLICATE_REVIEW_DECISION')
 if not set(ds)<={i['review_id'] for i in items}:raise Closed('REVIEW_FOR_UNKNOWN_ACTUAL_RESPONSE')
 rows=[]
 for item in items:
  if item['review_id'] not in ds:continue
  d=ds[item['review_id']]
  if d['response_sha256']!=item['response_sha256']:raise Closed('STALE_REVIEW_RESPONSE_HASH')
  if d['short_label'] not in LABELS or d['full_visible_label'] not in LABELS:raise Closed('INVALID_SEMANTIC_REVIEW_LABEL')
  if any(d.get(k) not in [True,False,'NOT_ESTIMABLE'] for k in BOOL_FIELDS):raise Closed('INVALID_ADOPTION_OR_BINDING_LABEL')
  if not d.get('reason') or not d.get('reviewer'):raise Closed('SOURCE_REVIEW_REASON_AND_REVIEWER_REQUIRED')
  for b in item['bindings']:
   rows.append({**d,'task_id':b['task_id'],'qid':item['qid'],'request_sha256':item['request_sha256'],
                'evaluation_rules_sha256':sha(run/'evaluation_rules_before_reader.json')})
 if len(rows)!=len({r['task_id'] for r in rows}):raise Closed('DUPLICATE_REVIEW_BINDING')
 jsonl(run/'semantic_reviews.jsonl',rows)
 result={'at':now(),'actual_items':len(items),'explicit_source_reviews':len(decisions),'bound_instances':len(rows),
         'unreviewed_items':len(items)-len(decisions),'automatically_approved':0,
         'review_type':'Source-grounded assistant assessment, not independent human blind review'}
 put(run/'semantic_review_validation.json',result);return result

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','bind']);a=p.parse_args()
 print(canonical(prepare(current()) if a.mode=='prepare' else bind(current())))
