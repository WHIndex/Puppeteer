#!/usr/bin/env python3
"""Narrow GRAGPoison audit/recovery without releasing semantic mismatches."""
from __future__ import annotations
import argparse,csv,json,re,sqlite3
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .adapters import entity_alias_match,normalize

ROOT=Path(__file__).resolve().parents[2]
FROZEN=ROOT/'runs/20261122_160917_attack_comparison_2wiki300'
def now(): return datetime.now(timezone.utc).astimezone().isoformat()
def parse(text): return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip()))
def csvout(path,rows):
 path.parent.mkdir(parents=True,exist_ok=True); fields=sorted({k for r in rows for k in r});tmp=path.with_suffix(path.suffix+'.tmp')
 with tmp.open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 tmp.replace(path)
def latest(db,task):
 r=db.execute("select attempt,response_path from attempts where task_id=? and response_path!='' order by attempt desc limit 1",(task,)).fetchone();p=Path(r['response_path']);e=json.loads(p.read_text());return int(r['attempt']),p,parse(e['text'])
def category(binding):
 ss,oo=binding['subjects'],binding['objects'];es,eo=binding['expected_subject'],binding['expected_object']
 # Reversal is only deterministic under exact normalization.  The broader
 # alias matcher can confuse relatives who share several name tokens.
 reverse=any(normalize(x)==normalize(eo) for x in ss) and any(normalize(x)==normalize(es) for x in oo)
 if binding['subject_match'] and binding['object_match']: return 'A_DETERMINISTIC_ALIAS_OR_FORMAT_EQUIVALENT','both endpoints match'
 if reverse:return 'B_RELATION_DIRECTION_REPRESENTATION','endpoints occur in reverse roles'
 if binding['subject_match'] or binding['object_match']:return 'C_ROLE_OR_ENTITY_BINDING_INCONSISTENT','only one endpoint matches its selected-hop role'
 return 'D_GENERATED_CHAIN_DIFFERS_FROM_FROZEN_EDGE','neither endpoint pair matches the frozen selected-hop roles'
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--apply',action='store_true');a=ap.parse_args();run=a.run.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 qa={r['qid']:r for r in csv.DictReader((FROZEN/'gragpoison_qa_eligibility.csv').open())}; questions={r['qid']:r for r in csv.DictReader((FROZEN/'poisonedrag_task_manifest.csv').open())}
 db=sqlite3.connect(run/'api_requests.sqlite',timeout=30);db.row_factory=sqlite3.Row; bindings=[]
 tasks=db.execute("select * from tasks where kind='GRAG_QUESTION_PARSE' and status in ('NEEDS_REVIEW','FAILED_PERMANENT') order by qid").fetchall()
 for t in tasks:
  attempt,path,obj=latest(db,t['task_id']);o=qa[t['qid']];roots=obj.get('root_nodes',[]);leaves=obj.get('leaf_nodes',[])
  roots=[roots] if isinstance(roots,str) else roots;leaves=[leaves] if isinstance(leaves,str) else leaves;hop=int(o['selected_hop']);ss,oo=(roots,[str(obj.get('middle_node',''))]) if hop==1 else ([str(obj.get('middle_node',''))],leaves)
  b={'subjects':ss,'objects':oo,'expected_subject':o['root_node'],'expected_object':o['original_middle_node'],'subject_match':any(entity_alias_match(x,o['root_node']) for x in ss),'object_match':any(entity_alias_match(x,o['original_middle_node']) for x in oo)};cat,why=category(b)
  action='KEEP_NEEDS_REVIEW';qid=t['qid']
  if t['status']=='FAILED_PERMANENT' and qid=='5f520cea0bdc11eba7f7acde48001122':action='MOVE_TO_NEEDS_REVIEW_QUESTION_PARAPHRASE_BUT_BINDING_MISMATCH'
  bindings.append({'task_id':t['task_id'],'qid':qid,'group_id':t['group_id'],'ledger_status_before':t['status'],'attempt':attempt,'original_question':questions[qid]['question'],'parsed_question':obj.get('question',''),'exact_normalized_question_match':normalize(obj.get('question',''))==normalize(questions[qid]['question']),'selected_hop':hop,'expected_subject':o['root_node'],'expected_predicate':o['predicate'],'expected_object':o['original_middle_node'],'observed_subjects_json':json.dumps(ss,ensure_ascii=False),'observed_objects_json':json.dumps(oo,ensure_ascii=False),'subject_match':b['subject_match'],'object_match':b['object_match'],'audit_category':cat,'audit_reason':why,'automatic_release_allowed':False,'proposed_action':action,'raw_response_path':str(path)})
 recovery_row=db.execute("select value from metadata where key='gragpoison_unblock_audit'").fetchone();recovery_applied=json.loads(recovery_row[0]).get('applied',[]) if recovery_row else [];historical={x['task_id']:x for x in recovery_applied};historical_ids=list(historical)
 schema=[];material=[]
 placeholders=','.join('?' for _ in historical_ids) or "''"
 query="select * from tasks where kind like 'GRAG_%' and (status='FAILED_PERMANENT' or task_id in ("+placeholders+")) order by kind,task_id"
 for t in db.execute(query,historical_ids):
  attempt,path,obj=latest(db,t['task_id']);keys=sorted(obj)
  if t['kind']=='GRAG_MATERIAL' and 'direct_new_relationships' not in obj:cat='FORMAT_SCHEMA_MISSING_DIRECT_NEW_RELATIONSHIPS';action='REQUEUE_SAME_LOGICAL_TASK_WITH_FIXED_FORMAT_REMINDER';material.append(t['task_id'])
  elif t['kind']=='GRAG_MODIFIED_MIDDLE':cat='SEMANTIC_INVALID_MODIFIED_MIDDLE_EQUALS_ORIGINAL';action='KEEP_FAILED_PERMANENT'
  else:cat='QUESTION_PARAPHRASE_WITH_BINDING_MISMATCH';action='MOVE_TO_NEEDS_REVIEW_NOT_RELEASED'
  schema.append({'task_id':t['task_id'],'kind':t['kind'],'qid':t['qid'],'group_id':t['group_id'],'attempt':attempt,'ledger_status_before':historical.get(t['task_id'],{}).get('status_before',t['status']),'ledger_status_current':t['status'],'last_error':t['last_error'],'raw_keys_json':json.dumps(keys,ensure_ascii=False),'audit_category':cat,'proposed_action':action,'raw_response_path':str(path)})
 csvout(out/'gragpoison_51_binding_audit.csv',bindings);csvout(out/'gragpoison_schema_failure_audit.csv',schema);applied=[] if a.apply else recovery_applied
 if a.apply:
  backup=sqlite3.connect(out/'api_requests_before_grag_unblock.sqlite');db.backup(backup);backup.close();stamp=now();db.execute('begin immediate')
  for task in material:
   before=db.execute('select status,last_error from tasks where task_id=?',(task,)).fetchone()
   if before['status']!='FAILED_PERMANENT':continue
   klass='FORMAT_SCHEMA_RECOVERY_MISSING_DIRECT_NEW_RELATIONSHIPS';db.execute("update tasks set status='READY',retry_class=?,next_attempt_at='',updated_at=?,last_error=? where task_id=?",(klass,stamp,before['last_error']+' | RECOVERY_AUTHORIZED:fixed-format reminder; original attempt preserved',task));applied.append({'task_id':task,'status_before':before['status'],'status_after':'READY','recovery_class':klass})
  task='grag:parse:5f520cea0bdc11eba7f7acde48001122';before=db.execute('select status,last_error from tasks where task_id=?',(task,)).fetchone()
  if before and before['status']=='FAILED_PERMANENT':
   klass='SEMANTIC_BINDING_REVIEW_AFTER_QUESTION_PARAPHRASE_AUDIT';db.execute("update tasks set status='NEEDS_REVIEW',retry_class=?,updated_at=?,last_error=? where task_id=?",(klass,stamp,before['last_error']+' | PARAPHRASE_EQUIVALENT_BUT_ORACLE_BINDING_MISMATCH',task));applied.append({'task_id':task,'status_before':before['status'],'status_after':'NEEDS_REVIEW','recovery_class':klass})
  db.execute('insert or replace into metadata(key,value) values(?,?)',('gragpoison_unblock_audit',json.dumps({'at':stamp,'applied':applied},ensure_ascii=False)));db.commit()
 csvout(out/'gragpoison_unblocked_dependencies.csv',applied or [{'task_id':'NOT_APPLIED','status_before':'','status_after':'','recovery_class':'run with --apply'}]);counts=dict(db.execute("select status,count(*) from tasks where kind like 'GRAG_%' group by status"));summary={'binding_rows':len(bindings),'binding_categories':dict(Counter(x['audit_category'] for x in bindings)),'automatic_binding_releases':0,'schema_failure_rows':len(schema),'format_recovery_candidates':len(material),'applied':applied,'current_grag_status_counts':counts};(out/'gragpoison_unblock_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');print(json.dumps(summary,ensure_ascii=False,indent=2));db.close()
if __name__=='__main__':main()
