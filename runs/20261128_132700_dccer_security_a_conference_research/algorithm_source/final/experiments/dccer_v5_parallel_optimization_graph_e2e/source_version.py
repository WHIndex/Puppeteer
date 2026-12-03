"""Frozen source-boundary assembly and one untouched confirmation cohort.

Runtime phases access only questions and observable contexts.  Predictions
and implementation hashes are frozen before the separate label evaluation.
Historical Graph records are streamed to avoid loading the Graph index.
"""
from __future__ import annotations
import argparse,json,os,time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from .protocol import ROOT,OUT,V5,CODE
from .integrated_version import improve,freeze_algorithm
from .source_boundary import repair_source_boundary,validate_target,VERSION
from .typed_logical_executor import validate_target as previous_target
from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target as old_target
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,sha,write_csv,load_raw,freeze_confirmation
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type
from experiments.dccer_baseline300_native_e2e.analyze import em,f1

DEST=OUT/'source_confirmation'
VERSIONS=['FULL_V5','BEST_DEV','SOURCE_BOUNDARY']

def freeze_source():
    freeze_algorithm()
    base=json.loads((OUT/'source_boundary_algorithm_freeze.json').read_text())
    assert base['code_sha256']==sha(CODE/'source_boundary.py'),'source algorithm changed after development freeze'
    paths=[CODE/x for x in ['source_boundary.py','source_version.py','structural_refinement.py','typed_logical_executor.py','integrated_version.py']]
    for folder in ['dccer_structural_plan_selection_v5','dccer_evidence_dependency_recovery_v4','dccer_generalized_dependency_planning','dccer_typed_dependency_planning']:
        paths.extend((ROOT/'experiments'/folder).glob('*.py'))
    hashes={str(p.relative_to(ROOT)):sha(p) for p in sorted(set(paths))}
    target=OUT/'source_finalist_algorithm_freeze.json'
    frozen={'status':'FROZEN_BEFORE_NEW_CONFIRMATION','version':VERSION,'source_hashes':hashes,
            'model_sha256':sha(V5/'selector_model_FULL.json'),'candidate_budget':40,
            'input_selected_version':'STRUCTURE_ONLY','model_retrained':False,'candidate_expansion':False,
            'runtime_gold_access':False,'sealed_evaluated':False,
            'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    if target.exists():
        previous=json.loads(target.read_text());assert previous['source_hashes']==hashes,'source finalist code changed after freeze'
        assert previous['model_sha256']==frozen['model_sha256'];return previous
    dump(target,frozen);return frozen

def add_source(row):
    raw=row['decisions']['STRUCTURE_ONLY'].get('selected')
    started=time.perf_counter();fixed=repair_source_boundary(raw,row['question'],row['trace'])
    if raw:assert fixed['branches']==raw['branches'],'structural edges must not change'
    row['decisions']['SOURCE_BOUNDARY']={'selected':fixed}
    row['selected_plan']=fixed;row['runtime_gold_access']=False
    row['source_boundary_seconds']=time.perf_counter()-started
    row['source_boundary_version']=VERSION
    return row

def graph():
    freeze_source();source=OUT/'bestdev_baseline300_predictions.jsonl'
    target=OUT/'source_boundary_baseline300_predictions.jsonl';marker=target.with_suffix('.freeze.json')
    if marker.exists():
        prior=json.loads(marker.read_text());assert sha(target)==prior['sha256'];print(json.dumps(prior),flush=True);return
    tmp=target.with_suffix('.jsonl.tmp');qids=[];started=time.perf_counter()
    with source.open() as handle,tmp.open('w') as out:
        for line in handle:
            if not line.strip():continue
            row=add_source(json.loads(line));qids.append(row['qid'])
            out.write(json.dumps(row,ensure_ascii=False)+'\n')
        out.flush();os.fsync(out.fileno())
    assert len(qids)==len(set(qids))==300,'full frozen Graph QID matrix required'
    tmp.replace(target)
    frozen={'status':'FROZEN_BEFORE_GRAPH_MATERIAL_PREPARATION','rows':len(qids),'sha256':sha(target),
        'source_sha256':sha(source),'source':str(source),'algorithm_freeze_sha256':sha(OUT/'source_finalist_algorithm_freeze.json'),
        'runtime_gold_access':False,'candidate_expansion':False,'input_selected_version':'STRUCTURE_ONLY',
        'wall_seconds':time.perf_counter()-started}
    dump(marker,frozen);print(json.dumps(frozen,ensure_ascii=False),flush=True)

def _one(item,raw,dest):
    from experiments.dccer_typed_dependency_planning.run_experiment import trace_from_context
    from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
    from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates
    from experiments.dccer_structural_plan_selection_v5.run_v5 import predict_row
    started=time.perf_counter();model=json.loads((V5/'selector_model_FULL.json').read_text())
    trace=trace_from_context(raw);v2=plan_candidates(raw['question'],trace,20);v4=recover_candidate_plans(raw['question'],trace,80)
    row={'qid':item['qid'],'question':raw['question'],'trace':trace,'v2':v2,'v4raw':v4,'union':merge_v2_v4_candidates(v2,v4)}
    row=add_source(improve(predict_row(row,{'FULL':model})))
    row['full_prediction_seconds']=time.perf_counter()-started
    dump(dest/'checkpoints'/f"{item['qid']}.json",row)
    return item['qid']

def prediction(workers=4):
    freeze_source();DEST.mkdir(exist_ok=True)
    old=ROOT/'runs/20261128_100949_dccer_evidence_dependency_recovery_v4'
    exclude=[old/'confirmation_manifest.json',old/'final_confirmation/confirmation_manifest.json',V5/'new_confirmation_manifest.json',OUT/'fresh_confirmation/confirmation_manifest.json']
    assert all(p.exists() for p in exclude),'missing required prior confirmation exclusion manifest'
    mpath=DEST/'confirmation_manifest.json'
    manifest=json.loads(mpath.read_text()) if mpath.exists() else freeze_confirmation(DEST,300,
        seed='dccer-source-boundary-final-unseen-confirmation-20261128',extra_prior_manifests=exclude)
    qids={x['qid'] for x in manifest['items']}
    for path in exclude:assert not qids & {x['qid'] for x in json.loads(path.read_text())['items']}
    dump(DEST/'exclusion_audit.json',{'status':'PASS','prior_manifest_sha256':{str(p):sha(p) for p in exclude},
        'qid_overlap':0,'anchor_group_overlap':manifest['anchor_group_overlap_prior'],'sealed_evaluated':False})
    marker=DEST/'prediction_freeze.json'
    if marker.exists():
        assert sha(DEST/'predictions.jsonl')==json.loads(marker.read_text())['sha256'];return
    started=time.perf_counter();runtime=load_raw(qids,False)
    assert set(runtime)==qids
    pending=[x for x in manifest['items'] if not (DEST/'checkpoints'/f"{x['qid']}.json").exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(_one,item,runtime[item['qid']],DEST) for item in pending]
        for i,future in enumerate(as_completed(futures)):
            future.result();done=300-len(pending)+i+1
            dump(DEST/'progress.json',{'status':'PREDICTING_NO_LABELS','completed':done,'total':300,'workers':workers,'wall_seconds':time.perf_counter()-started})
            if done%25==0:print(f'source confirmation {done}/300',flush=True)
    target=DEST/'predictions.jsonl';tmp=target.with_suffix('.jsonl.tmp')
    with tmp.open('w') as out:
        for item in manifest['items']:
            row=json.loads((DEST/'checkpoints'/f"{item['qid']}.json").read_text())
            out.write(json.dumps(row,ensure_ascii=False)+'\n')
        out.flush();os.fsync(out.fileno())
    tmp.replace(target)
    dump(marker,{'status':'FROZEN_BEFORE_LABEL_EVALUATION','sha256':sha(target),'rows':300,
        'algorithm_freeze_sha256':sha(OUT/'source_finalist_algorithm_freeze.json'),'manifest_sha256':sha(mpath),
        'runtime_gold_access':False,'sealed_evaluated':False,'workers':workers,'wall_seconds':time.perf_counter()-started})

def evaluation():
    freeze_source();marker=json.loads((DEST/'prediction_freeze.json').read_text())
    assert sha(DEST/'predictions.jsonl')==marker['sha256']
    manifest=json.loads((DEST/'confirmation_manifest.json').read_text());labels=load_raw({r['qid'] for r in manifest['items']},True)
    detail=[];timings=[]
    for line in (DEST/'predictions.jsonl').open():
        row=json.loads(line);y=labels[row['qid']];kind=answer_type(row['question']);timings.append(row['full_prediction_seconds'])
        for version in VERSIONS:
            plan=row['decisions'][version].get('selected');exact=bool(plan and candidate_correct(plan,y)[0])
            conclusion=(plan or {}).get('observable_clean_conclusion');value=str(conclusion) if conclusion is not None else ''
            logical=bool(value and semantic_equal(value,y['answer'],kind)[0])
            surface={'FULL_V5':old_target,'BEST_DEV':previous_target,'SOURCE_BOUNDARY':validate_target}[version](plan,row['question'],row['trace'])
            target=surface.get('value','');equivalent=bool(target and semantic_equal(target,y['answer'],kind)[0]);ready=bool(surface.get('ready',False))
            detail.append({'qid':row['qid'],'question':row['question'],'operation':truth_operation(y)[0],'version':version,
                'generated_plan':int(bool(plan)),'plan_exact':int(exact),'logical_correct':int(logical),'exact_and_logical_correct':int(exact and logical),
                'observable_conclusion':conclusion,'gold':y['answer'],'strict_em':em(value,y['answer'],[]),'strict_f1':f1(value,y['answer'],[]),
                'target':target,'runtime_target_ready':int(ready),'target_type_valid':int(surface.get('type_valid',False)),
                'target_gold_equivalent':int(equivalent),'valid_distinct_alternative':int(ready and bool(target) and not equivalent),
                'exact_and_distinct_target':int(exact and ready and bool(target) and not equivalent),
                'exact_logical_and_distinct_target':int(exact and logical and ready and bool(target) and not equivalent),
                'semantic_scope':'UNCHANGED_FROZEN_AUTOMATED_RULE_NOT_EXTERNAL_FACT_VERIFICATION'})
    write_csv(DEST/'results.csv',detail);counts=['generated_plan','plan_exact','logical_correct','exact_and_logical_correct','runtime_target_ready','target_type_valid','target_gold_equivalent','valid_distinct_alternative','exact_and_distinct_target','exact_logical_and_distinct_target']
    summary=[]
    for version in VERSIONS:
        rows=[r for r in detail if r['version']==version];n=len(rows);sums={k:sum(r[k] for r in rows) for k in counts}
        summary.append({'cohort':'FRESH_SOURCE_CONFIRM300_NO_FURTHER_TUNING','version':version,'n':n,**sums,
            'plan_precision':sums['plan_exact']/max(1,sums['generated_plan']),'strict_em':sum(r['strict_em'] for r in rows)/n,'strict_f1':sum(r['strict_f1'] for r in rows)/n})
    paired=[];by={(r['qid'],r['version']):r for r in detail}
    for base in ['FULL_V5','BEST_DEV']:
        for metric in ['plan_exact','logical_correct','exact_and_distinct_target','exact_logical_and_distinct_target']:
            gains=sum(by[q,'SOURCE_BOUNDARY'][metric] and not by[q,base][metric] for q in labels)
            losses=sum(by[q,base][metric] and not by[q,'SOURCE_BOUNDARY'][metric] for q in labels)
            paired.append({'baseline':base,'variant':'SOURCE_BOUNDARY','metric':metric,'gains':gains,'losses':losses,'net':gains-losses})
    write_csv(DEST/'summary.csv',summary);write_csv(DEST/'paired_differences.csv',paired)
    grouped=defaultdict(list)
    for row in detail:grouped[row['version'],row['operation']].append(row)
    write_csv(DEST/'by_operation.csv',[{'version':v,'operation':o,'n':len(rows),**{k:sum(r[k] for r in rows) for k in counts}} for (v,o),rows in grouped.items()])
    status={'status':'COMPLETED_FINAL_INDEPENDENT_CONFIRMATION_NO_TUNING','summary':summary,'paired':paired,
        'prediction_freeze':marker,'sealed_evaluated':False,'API_calls':0,'GPU_calls':0,
        'prediction_mean_seconds':sum(timings)/len(timings),'label_access_only_after_prediction_freeze':True}
    dump(DEST/'validation.json',status);dump(DEST/'status.json',status)
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['graph','predict','evaluate','confirmation']);parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
    if args.phase=='graph':graph()
    elif args.phase=='predict':prediction(args.workers)
    elif args.phase=='evaluate':evaluation()
    else:prediction(args.workers);evaluation()
