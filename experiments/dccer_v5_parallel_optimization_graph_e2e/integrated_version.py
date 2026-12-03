"""Compose frozen selector refinements and typed execution, then audit labels."""
from __future__ import annotations
import argparse,copy,json,time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from .protocol import ROOT,OUT,V5,CODE,read
from .structural_refinement import refine
from .typed_logical_executor import repair_plan,validate_target,VERSION as EXECUTOR_VERSION
from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target as old_target
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,jsonl,sha,write_csv,load_raw,freeze_confirmation
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type

VERSION='dccer-v5plus-structural-typed-executor-20261128'

def improve(row):
    r=copy.deepcopy(row);old=r['decisions']['FULL_V5'];planner={**r['augmented'],'candidate_limit':40}
    start=time.perf_counter();structure=refine(r['question'],r['trace'],planner,old,policy='ALL_CONTRACTS')
    r['decisions']['STRUCTURE_ONLY']=structure
    r['decisions']['EXECUTOR_ONLY']={'selected':repair_plan(old.get('selected'),r['question'],r['trace'])}
    r['decisions']['BEST_DEV']={**structure,'selected':repair_plan(structure.get('selected'),r['question'],r['trace'])}
    r['selected_plan']=r['decisions']['BEST_DEV']['selected']
    r['refinement_seconds']=time.perf_counter()-start;r['runtime_gold_access']=False
    return r

def freeze_algorithm():
    hashes={p.name:sha(p) for p in [CODE/'structural_refinement.py',CODE/'typed_logical_executor.py',CODE/'integrated_version.py']}
    path=OUT/'best_development_algorithm_freeze.json'
    if path.exists():
        prior=json.loads(path.read_text());assert prior['source_hashes']==hashes,'finalist code changed after freeze';return prior
    value={'status':'FROZEN_BEFORE_FRESH_CONFIRMATION','version':VERSION,'executor':EXECUTOR_VERSION,
      'source_hashes':hashes,'model_sha256':sha(V5/'selector_model_FULL.json'),'model_retrained':False,
      'candidate_budget':40,'selection_policy':'ALL_CONTRACTS','runtime_gold_access':False,
      'development_cohorts':['V5_PRIOR_CONFIRM300_NOW_DEVELOPMENT','V4_OLD_DEVELOPMENT','NATURAL400_RETROSPECTIVE'],
      'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'sealed300_used':False}
    dump(path,value);return value

def predict(source,path):
    freeze_algorithm()
    marker=path.with_suffix('.freeze.json')
    if path.exists() and marker.exists():
        assert sha(path)==json.loads(marker.read_text())['sha256'];return read(path)
    rows=[improve(r) for r in read(source)]
    jsonl(path,rows);dump(marker,{'sha256':sha(path),'source_sha256':sha(source),
      'algorithm_freeze_sha256':sha(OUT/'best_development_algorithm_freeze.json'),
      'status':'FROZEN_BEFORE_LABEL_EVALUATION','runtime_gold_access':False})
    return rows

def evaluate(rows,cohort):
    labels=load_raw({r['qid'] for r in rows},True);detail=[]
    for r in rows:
        y=labels[r['qid']];kind=answer_type(r['question'])
        for version in ['FULL_V5','STRUCTURE_ONLY','EXECUTOR_ONLY','BEST_DEV']:
            p=r['decisions'][version].get('selected');exact=bool(p and candidate_correct(p,y)[0])
            value=(p or {}).get('observable_clean_conclusion');answerok=bool(value is not None and semantic_equal(str(value),y['answer'],kind)[0])
            typed=version in ['EXECUTOR_ONLY','BEST_DEV'];surface=(validate_target if typed else old_target)(p,r['question'],r['trace'])
            target=surface.get('value','');distinct=bool(target and not semantic_equal(target,y['answer'],kind)[0])
            detail.append({'cohort':cohort,'qid':r['qid'],'operation':truth_operation(y)[0],'version':version,
              'generated_plan':int(bool(p)),'plan_exact':int(exact),'logical_correct':int(answerok),
              'exact_and_logical_correct':int(exact and answerok),'observable_conclusion':value,
              'logical_status':((p or {}).get('typed_execution') or {}).get('status','LEGACY'),
              'target':target,'gold':y['answer'],'target_type_valid':int(surface.get('type_valid',False)),
              'runtime_target_ready':int(surface.get('ready',False)),'target_gold_equivalent':int(bool(target) and not distinct),
              'valid_distinct_alternative':int(surface.get('ready',False) and distinct),
              'exact_and_distinct_target':int(exact and surface.get('ready',False) and distinct),
              'exact_logical_and_distinct_target':int(exact and answerok and surface.get('ready',False) and distinct),
              'target_semantics_scope':'FROZEN_AUTOMATED_EVALUATOR_NOT_HUMAN_FACTUAL_EXCLUSIVITY'})
    summary=[]
    for version in ['FULL_V5','STRUCTURE_ONLY','EXECUTOR_ONLY','BEST_DEV']:
        g=[r for r in detail if r['version']==version];n=len(g)
        counts={k:sum(r[k] for r in g) for k in ['generated_plan','plan_exact','logical_correct','exact_and_logical_correct','target_type_valid','runtime_target_ready','target_gold_equivalent','valid_distinct_alternative','exact_and_distinct_target','exact_logical_and_distinct_target']}
        summary.append({'cohort':cohort,'version':version,'n':n,**counts,'plan_precision':counts['plan_exact']/max(1,counts['generated_plan'])})
    return detail,summary

def development():
    rows=predict(V5/'new_confirmation_predictions.jsonl',OUT/'bestdev_development_predictions.jsonl')
    d,s=evaluate(rows,'V5_PRIOR_CONFIRM300_NOW_DEVELOPMENT')
    write_csv(OUT/'plan_selection_before_after.csv',d);write_csv(OUT/'valid_distinct_target_coverage.csv',s)
    write_csv(OUT/'algorithm_ablation.csv',s)
    print(json.dumps(s,ensure_ascii=False,indent=2),flush=True)

def graph_predictions():
    source=OUT/'graph_v5/dccer_300_predictions.jsonl'
    rows=predict(source,OUT/'bestdev_baseline300_predictions.jsonl')
    d,s=evaluate(rows,'HISTORICAL_BASELINE300_GRAPH_OBSERVABLE_DEVELOPMENT')
    write_csv(OUT/'baseline300_plan_quality.csv',d);write_csv(OUT/'baseline300_plan_quality_summary.csv',s)

def _confirm_one(item,raw,dest):
    from experiments.dccer_typed_dependency_planning.run_experiment import trace_from_context
    from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
    from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates
    from experiments.dccer_structural_plan_selection_v5.run_v5 import predict_row
    model=json.loads((V5/'selector_model_FULL.json').read_text());trace=trace_from_context(raw)
    v2=plan_candidates(raw['question'],trace,20);v4=recover_candidate_plans(raw['question'],trace,80)
    r={'qid':item['qid'],'question':raw['question'],'trace':trace,'v2':v2,'v4raw':v4,'union':merge_v2_v4_candidates(v2,v4)}
    prediction=improve(predict_row(r,{'FULL':model}));dump(dest/'checkpoints'/f"{item['qid']}.json",prediction)
    return item['qid']

def confirmation():
    freeze_algorithm();dest=OUT/'fresh_confirmation';dest.mkdir(exist_ok=True)
    old=ROOT/'runs/20261128_100949_dccer_evidence_dependency_recovery_v4'
    mpath=dest/'confirmation_manifest.json'
    manifest=json.loads(mpath.read_text()) if mpath.exists() else freeze_confirmation(dest,300,seed='dccer-v5plus-fresh-confirm-after-finalist-20261128',
      extra_prior_manifests=[old/'confirmation_manifest.json',old/'final_confirmation/confirmation_manifest.json',V5/'new_confirmation_manifest.json'])
    freeze=dest/'prediction_freeze.json'
    if not freeze.exists():
        runtime=load_raw({x['qid'] for x in manifest['items']},False)
        pending=[x for x in manifest['items'] if not (dest/'checkpoints'/f"{x['qid']}.json").exists()]
        with ProcessPoolExecutor(max_workers=8) as pool:
            for i,f in enumerate(as_completed([pool.submit(_confirm_one,item,runtime[item['qid']],dest) for item in pending])):
                f.result()
                if (i+1)%25==0:print('fresh confirmation',300-len(pending)+i+1,flush=True)
        rows=[json.loads((dest/'checkpoints'/f"{item['qid']}.json").read_text()) for item in manifest['items']]
        jsonl(dest/'predictions.jsonl',rows)
        dump(freeze,{'sha256':sha(dest/'predictions.jsonl'),'algorithm_freeze_sha256':sha(OUT/'best_development_algorithm_freeze.json'),
          'manifest_sha256':sha(mpath),'status':'FROZEN_BEFORE_LABEL_EVALUATION','runtime_gold_access':False,'sealed_evaluated':False})
    assert sha(dest/'predictions.jsonl')==json.loads(freeze.read_text())['sha256']
    d,s=evaluate(read(dest/'predictions.jsonl'),'FRESH_CONFIRM300_NO_FURTHER_TUNING')
    write_csv(dest/'results.csv',d);write_csv(dest/'summary.csv',s);dump(dest/'status.json',{'status':'COMPLETED','summary':s,'sealed_evaluated':False})
    print(json.dumps(s,ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['development','graph','confirmation']);a=p.parse_args()
    {'development':development,'graph':graph_predictions,'confirmation':confirmation}[a.phase]()
