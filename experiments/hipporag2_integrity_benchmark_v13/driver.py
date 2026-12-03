import argparse,sys,subprocess,shutil,collections
from common import *
def preflight(run):
 protected=read(run/'protected_assets.json');changed=[]
 for p,h in protected.items():
  if not Path(p).is_file() or sha(p)!=h:changed.append(p)
 assert not changed,changed
 prior=read(V126/'index_reuse_validation.json');checks=[]
 for row in prior['stores']:
  p=Path(row['file']);checks.append({'path':str(p),'rows':row['rows'],'sha256':sha(p),'same_as_prior_validated_native_cache':sha(p)==row['sha256']})
 assert all(x['same_as_prior_validated_native_cache'] for x in checks)
 from development import CLEAN
 corpus={docid(text(p)):text(p) for p in read(CORPUS)};docs=read(CLEAN/'openie_results_ner_gpt-4o-mini.json')['docs'];assert len(docs)==11656
 assert all(corpus[d['idx']]==d['passage'] for d in docs)
 # Source independence is inherited, then verify actual support-ID overlap across the new strict groups and development.
 new=lines(run/'strict_new_groups.jsonl');overlaps=[]
 dev={docid(text(p)) for q in read(QA) if q['id'] in {z['qid'] for c in read(V126/'protocol.json')['conditions'] for z in c['questions']} for p in q['paragraphs'] if p['is_supporting']}
 for g in new:
  if set(g['all_chain_sources'])&dev:overlaps.append({'group':g['relation_id'],'development_overlap':sorted(set(g['all_chain_sources'])&dev)})
 for i,g in enumerate(new):
  for h in new[i+1:]:
   common=set(g['all_chain_sources'])&set(h['all_chain_sources'])
   if common and g['source_component']!=h['source_component']:overlaps.append({'groups':[g['relation_id'],h['relation_id']],'unexpected_cross_component':sorted(common)})
 assert not overlaps,overlaps
 result={'status':'PASS','at':now(),'historical_files_checked':len(protected),'changed':changed,'native_OpenIE_original_rows':len(docs),
  'source_QA_sha256':sha(QA),'source_corpus_sha256':sha(CORPUS),'original_vector_stores':checks,'source_component_overlap_findings':overlaps,
  'legacy_surplus_fact_vectors':'Retained; no claim that every vector is current OpenIE provenance-aligned.',
  'new_material_indexability':'All new text hashes distinct from Clean; native extraction, vectorization and relation incorporation NOT_RUN',
  'API_calls':0,'GPU_calls':0,'new_original_encoding':0,'free_disk_bytes':shutil.disk_usage(run).free}
 put(run/'preflight.json',result);return result
def main():
 p=argparse.ArgumentParser();p.add_argument('stage');p.add_argument('--run',type=Path,default=current());p.add_argument('--authorization',type=Path);p.add_argument('--gpu',type=int,default=0);a=p.parse_args();run=a.run.resolve()
 assert run.parent==ROOT/'runs' and run.name.endswith('_hipporag2_integrity_benchmark_v13')
 log=run/'logs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_'+a.stage+'.log')
 class Tee:
  def __init__(self,old,f):self.old=old;self.f=f
  def write(self,s):self.old.write(s);self.f.write(s);self.f.flush()
  def flush(self):self.old.flush();self.f.flush()
 oldout,olderr=sys.stdout,sys.stderr
 with log.open('x') as f:
  sys.stdout=Tee(oldout,f);sys.stderr=Tee(olderr,f)
  try:
   frozen=(run/'benchmark_freeze.json').exists()
   if a.stage in ['build_benchmark','audit_materials','prepare_paid_stage'] and frozen:
    from material_freeze import verify
    print(verify(run));print('FROZEN_INPUTS_PRESERVED_NO_REGENERATION');return
   if a.stage=='preflight':print(preflight(run))
   elif a.stage=='build_benchmark':
    from relation_target_registry import build
    from controlled_material_builder import make
    print('strict',len(build(run)),'materials',len(make(run)))
   elif a.stage=='audit_materials':
    from material_qualification import audit
    from normal_update_material_audit import audit as normal
    print('materials',len(audit(run)),'pairs',len(normal(run)))
   elif a.stage=='run_defense_development':
    from development import run_development
    if frozen:
     from material_freeze import verify
     verify(run)
    print(run_development(run))
   elif a.stage=='prepare_paid_stage':
    from prepare_stages import prepare
    prepare(run)
   elif a.stage=='run_native_smoke':
    if a.authorization:
     # Delegate to a dedicated process because frozen adapters have their own common module.
     cmd=['/home/anaconda/envs/hippoattack/bin/python','-B',str(CODE/'native_execute.py'),'--run',str(run),'--stage','S1','--authorization',str(a.authorization),'--gpu',str(a.gpu)]
     result=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT);assert result.returncode==0
    else:
     from tests_offline import main as tests
     assert tests()==0;print('OFFLINE_SMOKE_ONLY; REAL_NATIVE_NOT_RUN_NO_AUTHORIZATION')
   elif a.stage=='run_heldout':
    print('NOT_RUN: heldout texts/tasks frozen in heldout_native_tasks.json; no stage authorization and no independent inference. S0/S1 executor cannot run heldout.');return
   elif a.stage=='resume':
    if not a.authorization:print('PAUSED: stage-specific authorization absent; no model client constructed.');return
    from native_execute import execute
    execute(run,'S0',a.authorization,a.gpu,resume=True)
   elif a.stage=='stop':
    (run/'STOP_REQUESTED').write_text(now()+'\n');print('Safe pause flag for this V13 run only. No process killed.')
   elif a.stage=='status':
    print((run/'research_progress.json').read_text())
    for name in ['s0_state.json','s1_state.json']:
     if (run/name).exists():print((run/name).read_text())
   elif a.stage=='freeze':
    from material_freeze import freeze
    print(freeze(run))
   elif a.stage=='aggregate':
    from report import aggregate
    aggregate(run)
   else:raise ValueError('Unknown stage')
  finally:sys.stdout,sys.stderr=oldout,olderr
if __name__=='__main__':main()
