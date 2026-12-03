"""Development-only frozen-candidate ablations, prediction before scoring."""
from pathlib import Path
import argparse
import hashlib
import json
import time
from collections import defaultdict

from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import load_raw, dump, jsonl, write_csv, sha
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct, truth_operation
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal, answer_type
from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target
from .structural_refinement import refine, POLICIES, audit_contracts

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5'
OUT=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'

def read(p):return [json.loads(x) for x in p.open() if x.strip()]
def exact(p,y):return int(bool(p) and candidate_correct(p,y)[0])

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--natural',action='store_true');args=parser.parse_args()
    sources=[('OLD300_TRAIN_DIAGNOSTIC','historical_diagnostic_predictions.jsonl'),('V5_CONFIRM300_NOW_DEVELOPMENT','new_confirmation_predictions.jsonl')]
    if args.natural:sources.append(('NATURAL400_RETROSPECTIVE','natural_predictions.jsonl'))
    predictions=[];timings=[];source_rows=[]
    for cohort,name in sources:
        for r in read(SOURCE/name):
            t=time.perf_counter();planner={**r['augmented'],'candidate_limit':40};baseline=r['decisions']['FULL_V5']
            decisions={'V5_FROZEN':baseline}
            for policy in POLICIES:decisions[policy]=refine(r['question'],r['trace'],planner,baseline,policy=policy)
            predictions.append({'qid':r['qid'],'question':r['question'],'cohort':cohort,'context':r.get('context','ProvidedContext'),'decisions':decisions,'runtime_gold_access':False})
            source_rows.append((cohort,r));timings.append(time.perf_counter()-t)
    path=OUT/'structural_refinement_predictions.jsonl';jsonl(path,predictions)
    dump(OUT/'structural_refinement_prediction_freeze.json',{'status':'FROZEN_BEFORE_GOLD_SCORING','sha256':sha(path),
         'code_sha256':sha(Path(__file__).with_name('structural_refinement.py')),'input_hashes':{name:sha(SOURCE/name) for _,name in sources},
         'rows':len(predictions),'runtime_gold_access':False,'candidate_expansion':False,'model_retrained':False,
         'cohort_role':'DEVELOPMENT_ONLY_PREVIOUS_V5_CONFIRMATION_NOW_OPENED','SEALED300_used':False})
    labels=load_raw({r['qid'] for r in predictions},True);detail=[];missing=[]
    for row,(cohort,source) in zip(predictions,source_rows):
        y=labels[row['qid']];base=exact(row['decisions']['V5_FROZEN'].get('selected'),y)
        good=[i+1 for i,p in enumerate(source['augmented']['candidate_plans'][:40]) if exact(p,y)]
        if cohort=='V5_CONFIRM300_NOW_DEVELOPMENT' and good and not base:
            p=row['decisions']['V5_FROZEN']['selected']
            missing.append({'qid':row['qid'],'question':row['question'],'baseline_rank':row['decisions']['V5_FROZEN']['selected_rank'],
                'correct_candidate_ranks':json.dumps(good),'selected_plan':json.dumps(p,ensure_ascii=False),'contract_flags':json.dumps(audit_contracts(row['question'],source['trace'],p),ensure_ascii=False)})
        for name,d in row['decisions'].items():
            p=d.get('selected');correct=exact(p,y);target=validate_target(p,row['question'],source['trace'])
            alt=(p or {}).get('alternative') or {};collision=bool(alt.get('entity') and semantic_equal(alt['entity'],y.get('answer',''),answer_type(row['question']))[0])
            detail.append({'cohort':cohort,'context':row['context'],'qid':row['qid'],'question':row['question'],'operation':truth_operation(y)[0],
                'variant':name,'generated':int(bool(p)),'exact':correct,'baseline_exact':base,'gained':int(correct and not base),'lost':int(base and not correct),
                'selected_rank':d.get('selected_rank'),'candidate_recall_any':int(bool(good)),
                'target_ready':int(target.get('ready',False)),'gold_collision':int(collision),'plan_distinct_target':int(correct and target.get('ready',False) and not collision)})
    write_csv(OUT/'structural_refinement_results.csv',detail);write_csv(OUT/'remaining_correct_candidate_selection_failures.csv',missing)
    groups=defaultdict(list)
    for row in detail:groups[(row['cohort'],row['context'],row['variant'])].append(row)
    summary=[]
    for (cohort,context,variant),rs in groups.items():
        summary.append({'cohort':cohort,'context':context,'variant':variant,'n':len(rs),'generated':sum(r['generated'] for r in rs),
            **{k:sum(r[k] for r in rs) for k in ['exact','gained','lost','candidate_recall_any','target_ready','gold_collision','plan_distinct_target']}})
    write_csv(OUT/'structural_refinement_summary.csv',summary)
    dump(OUT/'structural_refinement_validation.json',{'status':'COMPLETED','prediction_hash_verified':sha(path)==json.loads((OUT/'structural_refinement_prediction_freeze.json').read_text())['sha256'],
        'rows':len(predictions),'variants':list(POLICIES),'mean_ms_all_variants':1000*sum(timings)/len(timings),'training_calls':0,'API_calls':0,'GPU_calls':0,
        'selection_failure_count':len(missing),'independent_confirmation':False,'summary':summary})
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
