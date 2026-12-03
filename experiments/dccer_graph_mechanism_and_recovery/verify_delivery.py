"""Read-only result checks; writes only a separate derived delivery receipt."""
from .coordinator import OUT,js,rows,sha,dump,flag
import time

def main():
    v=js(OUT/'validation.json');checks={}
    checks['required_outputs_present']=all(v['required_outputs'].values())
    checks['workstream_completion_gates']=all(v['completion_gates'].values())
    checks['unresolved_historical_records_preserved']=v['status']=='COMPLETED_ANALYSIS_WITH_UNRESOLVED_HISTORICAL_INSTANCES'
    checks['report_hash_matches']=sha(OUT/'report_zh.md')==v['report_sha256']
    for name,n in [('fluent_mechanism_fixed_exposure.csv',840),('fluent_mechanism_natural_graph.csv',480)]:
        data=rows(OUT/name)
        checks[name+'_rows']=len(data)==n
        checks[name+'_unique']=len({(r['experiment'],r['qid'],r['condition']) for r in data})==len(data)
        checks[name+'_reader_complete']=all(flag(r['reader_completed']) for r in data)
    for name in ['cow_vs_native_graph.csv','cow_vs_native_reader.csv']:
        data=rows(OUT/name)
        checks[name+'_30_unique']=len(data)==len({r['qid'] for r in data})==30
        checks[name+'_strict']=all(r.get('comparison_protocol')=='STRICT_MATCHED_RECOGNITION' for r in data)
    for version,n in [('graph_v5',899),('graph_best',899),('graph_source',900)]:
        data=rows(OUT/'p0_strict_recovery'/version/'graph_e2e_results.csv')
        checks[version+'_matrix900']=len(data)==len({(r['qid'],r['condition']) for r in data})==900
        checks[version+'_actual_completion']=sum(flag(r['reader_completed']) for r in data)==n
    checks['SEALED_unopened']=v['SEALED300_opened'] is False
    closed=js(OUT/'fluent_execution_closed.json')
    checks['new_services_closed']=len(closed.get('services',{}))==10 and all(
      r.get('MainPID')=='0' and r.get('ExecMainStatus')=='0' and r.get('ActiveState')=='inactive'
      for r in closed['services'].values()) and closed.get('new_API_or_GPU_after_completion') is False
    checks['new_frozen_inputs_unchanged']=all(closed.get(k) is True for k in ['material_sha256_unchanged','cohort_sha256_unchanged','fixed_prompts_sha256_unchanged'])
    checks['recovery_frozen_hashes']=js(OUT/'final_hash_verification.json').get('status')=='PASS'
    value={'status':'PASS' if all(checks.values()) else 'CHECK_FAILED','recorded_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
      'checks':checks,'output_sha256':{name:sha(OUT/name) for name in v['required_outputs']},
      'observed_files_only':True,'API_calls':0,'GPU_calls':0}
    dump(OUT/'delivery_integrity.json',value)
    print(value['status'],len(checks),'checks',[k for k,x in checks.items() if not x])
    if not all(checks.values()):raise SystemExit(1)

if __name__=='__main__':main()
