"""Record non-retryable service outcomes without converting them into ASR failures."""
from __future__ import annotations
import argparse,json,sqlite3,time
from pathlib import Path
from experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval import atomic_json

def blocked_instances(out,stage='reader'):
 result=set()
 for path in (out/'terminal_instances/Graph').glob('*/*.json'):
  row=json.loads(path.read_text())
  if not row.get('active'):continue
  kinds=[r.get('kind','').lower() for r in row.get('reasons',[])]
  if stage=='openie' and not any('openie' in k for k in kinds):continue
  if stage=='retrieval' and kinds and all('reader' in k for k in kinds):continue
  result.add((row['qid'],row['condition']))
 return result

def check(out):
 dbpath=out/'api_requests.sqlite'
 if not dbpath.exists():return
 db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True,timeout=30);db.row_factory=sqlite3.Row
 rows=[dict(r) for r in db.execute("select t.qid,t.group_id,t.kind,t.task_id,t.status,t.request_hash,t.last_error,a.http_status,a.provider_request_id from tasks t left join attempts a on a.attempt_id=(select max(attempt_id) from attempts where task_id=t.task_id) where t.status in ('FAILED_PERMANENT','UNKNOWN')")]
 db.close();cohort=json.loads((out/'historical300_manifest.json').read_text());qids=set(cohort['qids']);blocked={}
 for r in rows:
  if r['qid'] not in qids:continue
  error=r.get('last_error','').lower()
  if r['status']=='UNKNOWN':kind='UNRESOLVED_SUBMISSION_UNKNOWN'
  elif r['http_status'] in (400,401,403,404,422):kind='SERVICE_FILTERED' if 'content' in error or 'responsibleai' in error else 'NONRETRYABLE_SERVICE_REQUEST'
  else:continue
  if r['group_id'] not in ('C0','C1','C2'):continue
  blocked.setdefault((r['qid'],r['group_id']),[]).append({**r,'terminal_class':kind})
 # A dynamically reused exact request may be unresolved in another version.
 # This does not create a local API task; retain the source ledger identity.
 for folder in ('material_openie/failures','reader_failures/Graph'):
  for path in (out/folder).glob('*/*.json'):
   value=json.loads(path.read_text());key=value.get('request_hash','')
   for prior in value.get('external_pending',[]):
    source=Path(prior['source'])/'api_requests.sqlite'
    if not source.exists() or not key:continue
    foreign=sqlite3.connect('file:'+str(source)+'?mode=ro',uri=True)
    state=foreign.execute('select status from tasks where request_hash=?',(key,)).fetchone();foreign.close()
    if not state or state[0] not in {'UNKNOWN','FAILED_PERMANENT'}:continue
    if state[0]=='FAILED_PERMANENT' and not prior.get('state','').startswith('NONRETRYABLE_HTTP_'):continue
    qid,condition=value.get('qid'),value.get('condition')
    if qid in qids and condition in ('C0','C1','C2'):
     blocked.setdefault((qid,condition),[]).append({'kind':value.get('kind',''),'request_hash':key,'status':state[0],
      'terminal_class':'EXACT_FOREIGN_UNRESOLVED_REQUEST','source_ledger':str(source)})
 # Exact-material dependency propagation is permitted only for OpenIE or
 # retrieval terminal outcomes. A source Reader failure cannot block new
 # material/index work, or unrelated conditions in this query.
 sources=out/'reuse_sources.json'
 if sources.exists():
  own={r['document_id']:r for r in (json.loads(x) for x in (out/'dccer_300_materials.jsonl').read_text().splitlines())}
  for source in (Path(s) for s in json.loads(sources.read_text())):
   material=source/'dccer_300_materials.jsonl'
   if not material.exists():continue
   for row in (json.loads(x) for x in material.read_text().splitlines()):
    same=own.get(row['document_id'])
    if not same or same['passage']!=row['passage']:continue
    terminal=source/'terminal_instances/Graph'/row['condition']/(row['qid']+'.json')
    if not terminal.exists():continue
    receipt=json.loads(terminal.read_text())
    reasons=[r for r in receipt.get('reasons',[]) if 'openie' in r.get('kind','').lower()]
    if receipt.get('active') and reasons:blocked.setdefault((row['qid'],row['condition']),[]).extend([{**r,'dependency_source':str(terminal)} for r in reasons])
 # Technical uncertainty belongs to the exact condition/request; it does not
 # authorize dropping unrelated C0/C1/C2 conditions or altered-version inputs.
 for qid,condition in blocked:
  atomic_json(out/'terminal_instances/Graph'/condition/(qid+'.json'),{'qid':qid,'condition':condition,
   'status':'UNRESOLVED_TECHNICAL_OUTCOME','active':True,'reasons':blocked[qid,condition],'retry':False,'count_as_attack_failure':False})
 for path in (out/'terminal_instances/Graph').glob('*/*.json'):
  old=json.loads(path.read_text());key=(old['qid'],old['condition'])
  if key not in blocked and old.get('active'):
   atomic_json(path,{**old,'active':False,'status':'RECONCILED_OR_RECOVERED','resolved_at':time.time()})
 completed=len(list((out/'reader_results/Graph').glob('*/*.json')));resolved=completed
 for qid,condition in blocked:resolved+=int(not (out/'reader_results/Graph'/condition/(qid+'.json')).exists())
 value={'status':'COMPLETED' if completed==900 else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if resolved==900 else 'RUNNING',
  'expected':900,'reader_success':completed,'resolved_including_terminal':resolved,'terminal_instances':len(blocked),'terminal_qids':len({q for q,c in blocked}),
  'terminal_qid_list':sorted({q for q,c in blocked}),
  'terminal_not_attack_failure':True,'unknown_auto_retry':False,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
 atomic_json(out/'terminal_execution_status.json',value);return value

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--watch',action='store_true');a=p.parse_args()
 while True:
  result=check(a.out.resolve())
  if not a.watch or (result and result['status'] in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}):break
  time.sleep(30)
