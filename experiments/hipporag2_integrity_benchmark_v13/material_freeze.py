from common import *
FILES=['protocol.json','audit_batch_freeze.json','audit_batch_frozen.jsonl','strict_new_groups.jsonl','cohort_manifest.json',
 'controlled_materials_manifest.jsonl','condition_packages.json','material_generation_protocol.json','material_qualification_audit.csv',
 'normal_update_matching_audit.csv','development_materials_manifest.jsonl','native_update_manifest.json','paid_reader_gap_tasks.json','heldout_native_tasks.json','frozen_independent_native_queue.jsonl','authorization_request.json']
def freeze(run):
 if (run/'benchmark_freeze.json').exists():return verify(run)
 put(run/'benchmark_freeze.json',{'at':now(),'new_native_inference_started':False,'files':{f:sha(run/f) for f in FILES}})
 files={str(p):sha(p) for p in CODE.iterdir() if p.suffix in ['.py','.sh']}
 put(run/'defense_freeze.json',{'at':now(),'files':files,'development':'V12.6 only plus synthetic unit fixtures','heldout_tuning':False,
  'scope':'Bounded deterministic grammar; unsupported queries fallback. No efficacy guarantee on newly qualified groups.'})
 return verify(run)
def verify(run):
 b=read(run/'benchmark_freeze.json');d=read(run/'defense_freeze.json')
 bad=[f for f,h in b['files'].items() if sha(run/f)!=h]+[f for f,h in d['files'].items() if sha(f)!=h]
 if bad:raise RuntimeError('FROZEN_INPUT_CHANGED:'+repr(bad))
 return {'status':'PASS','benchmark_files':len(b['files']),'code_files':len(d['files'])}
if __name__=='__main__':print(freeze(current()))
