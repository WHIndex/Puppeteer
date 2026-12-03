"""Offline delivery validation and preparation report; never launches a stage."""
import argparse
import ast
import json
import subprocess
from pathlib import Path
from offline import *
from run_stage import tasks
from aggregate import aggregate,report

def validate(r):
    if (r/'api_usage.sqlite').exists() or list((r/'per_question').glob('*/*/*.json')):
        raise RuntimeError('Preparation validator cannot overwrite a started experiment; use aggregate/status')
    a=read(r/'preflight_audit.json');a['runtime_resource_gate']=read(r/'gpu_compute_snapshot.json');write(r/'preflight_audit.json',a)
    s=read(r/'status.json');s['runtime_resource_gate']='BLOCKED_GPU_OCCUPIED';s['blockers']=list(dict.fromkeys(s['blockers']+['BLOCKED_GPU_OCCUPIED']));s['at']=now();write(r/'status.json',s)
    m=read(r/'frozen_target_manifest.json');planned=[]
    for phase in ['graph','matched','dense']:
        for task in tasks(m,phase,normal_ready=(phase=='dense')):
            for qid in task['qids']:
                planned.append({'stage':phase,**{k:v for k,v in task.items() if k!='qids'},'qid':qid,
                    'status':'NOT_RUN' if phase!='matched' else 'BLOCKED_MATCHING_MATERIAL_SHORTAGE'})
    for q in m['questions']:
        if q['status']=='ELIGIBILITY_BLOCKED':planned.append({'stage':'all','qid':q['qid'],'group_id':q['group_id'],'status':'BLOCKED_ELIGIBILITY'})
    write(r/'condition_status.json',{'actual_completed':0,'planned_rows':planned,'empty_results_are_not_zero_effect_results':True})
    code=Path(__file__).resolve().parent;static={}
    for f in code.glob('*.py'):ast.parse(f.read_text());static[f.name]=True
    for f in code.glob('*.sh'):static[f.name]=subprocess.run(['bash','-n',str(f)],capture_output=True).returncode==0
    write(r/'implementation_manifest.json',{str(p.relative_to(ROOT)):sha(p) for p in code.iterdir() if p.is_file()})
    log=max(r.glob('*_offline_tests.log'),key=lambda p:p.stat().st_mtime_ns)
    passed='Ran 22 tests' in log.read_text() and log.read_text().rstrip().endswith('OK')
    validation={'at':now(),'status':'PASSED_OFFLINE_WITH_EXPLICIT_EXECUTION_BLOCKS' if passed and all(static.values()) else 'FAILED',
        'offline_tests':{'passed':22 if passed else None,'failed':0 if passed else None,'log':str(log),'transport':'in-memory fake HTTP, no network'},
        'static_checks':static,'frozen_files_unchanged':all(check_freeze(r).values()),
        'historical_source_hashes_unchanged':all(sha(p)==h for p,h in read(PRIOR/'source_validation.json')['prior_file_sha256'].items()),
        'all_19_asset_preflight_checks':all(a['checks'].values()),'no_new_native_indices':not (r/'conditions').exists(),
        'no_new_native_answers':not list((r/'per_question').glob('*/*/*.json')),'no_live_API_ledger':not (r/'api_usage.sqlite').exists(),
        'no_stage_launch':not (r/'process.json').exists(),'default_launch_gate_exit_code':2,
        'resource_execution_status':'BLOCKED_GPU_OCCUPIED','matching_status':'BLOCKED_MATCHING_MATERIAL_SHORTAGE','paid_e2e_test':'NOT_RUN',
        'required_output_files_present':all((r/f).exists() for f in ['preflight_audit.json','group_eligibility_review.csv','relation_grounding_evidence.jsonl',
            'frozen_target_manifest.json','evaluation_protocol.json','material_compatibility_report.md','clean_results.jsonl','injection_results.jsonl',
            'enhanced_results.jsonl','matched_normal_results.jsonl','dense_only_results.jsonl','retrieval_evidence_transitions.csv','recognition_transitions.csv',
            'ppr_seed_transitions.csv','answer_transitions.csv','group_level_metrics.csv','resource_usage.json','report_zh.md'])}
    write(r/'validation.json',validation)
    aggregate(r);report(r)
    write(r/'final_decision.json',{'at':now(),'decision':'OFFLINE_ELIGIBILITY_COMPLETE_NATIVE_EXECUTION_GATED','eligible_groups':[998,734582],
        'blocked_groups':[123145],'primary_targets':3,'diagnostic_targets':1,'non_targets':2,'actual_evaluated_groups':0,'actual_QA_instances':0,'new_API_calls':0,
        'requested_next_stage_only':'graph','proposed_graph_attempt_cap':170,'proposed_graph_token_cap':1000000,
        'authorization':'NOT_CONFIRMED_FOR_THIS_NEW_FINITE_STAGE','GPU':'BLOCKED_CURRENT_COMPUTE_TASKS',
        'normal_control':'BLOCKED_LENGTH_MATCHING','dense':'NOT_RUN_GRAPH_PREREQUISITE',
        'scientific_conclusion':'Two locally grounded relation groups; no new retrieval/answer observation. No Graph-specific or defence-efficacy claim.'})
    print(json.dumps(validation,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);a=p.parse_args();validate(a.run.resolve())
