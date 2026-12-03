"""Offline terminal propagation/final refresh; no inference or task submission."""
import json,time
from .graph_common import *

def run():
 freeze=json.loads((OUT/'native_protocol_freeze.json').read_text());cohort=json.loads((OUT/'historical300_manifest.json').read_text());eligible={t['material']['qid'] for t in freeze['tasks']}
 while True:
  aliases=0
  for retriever in ['Graph','IndependentDense']:
   for q in cohort['questions']:
    if q['qid'] in eligible:continue
    source=artifact_path({**q,'condition':'C0'},'reader_terminal',retriever)
    if not source.exists():continue
    receipt=json.loads(source.read_text())
    for c in CONDITIONS[1:]:
     dest=artifact_path({**q,'condition':c},'reader_terminal',retriever)
     if not dest.exists():atomic_json(dest,{**receipt,'condition':c,'no_material_condition_exact_C0_input':True,'inherited_technical_terminal':str(source),'count_as_attack_failure':False});aliases+=1
  status=json.loads((OUT/'reader_status.json').read_text()) if (OUT/'reader_status.json').exists() else {};closed=all((OUT/'cases'/t['key']/'mechanism.json').exists() or (OUT/'cases'/t['key']/'terminal.json').exists() for t in freeze['tasks']);done=closed and status.get('status') in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}
  atomic_json(OUT/'terminal_watch_status.json',{'status':'FINALIZING' if done else 'WATCHING','reader_status':status.get('status'),'all_mechanism_tasks_closed':closed,'new_noop_terminal_aliases':aliases,'api_calls':0,'updated_at':time.time()})
  if done:
   from .native_analysis import analyze
   result=analyze();atomic_json(OUT/'terminal_watch_status.json',{'status':'COMPLETED_OFFLINE_FINAL_REFRESH','final_validation':result,'api_calls':0,'updated_at':time.time()});break
  time.sleep(30)

if __name__=='__main__':run()
