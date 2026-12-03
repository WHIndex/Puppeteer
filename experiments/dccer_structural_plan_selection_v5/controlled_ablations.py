"""Fair V5 ablations: fixed training labels, regularization and candidate budget.

All masks are applied to the frozen FULL feature cache, including every
operation-conditioned copy.  No feature re-extraction differences, validation
tuning, regularization changes or candidate-set changes enter the comparison.
"""
from __future__ import annotations
import argparse,json,time
from pathlib import Path

import numpy as np

from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import (
    load_raw,dump,jsonl,write_csv,sha,
)
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from .structural_plan_selector_v5 import feature_rows,fit_pairwise,probabilities

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5'
VARIANTS=('FULL','NO_EVIDENCE','NO_STRUCTURE')
REGULARIZATION=10.0


def read(path):
    return [json.loads(line) for line in Path(path).open() if line.strip()]


def base_name(name):
    return name.split('::')[-1]


def remove_feature(name,variant):
    base=base_name(name)
    if variant=='NO_EVIDENCE':
        # Confidence is an inherited scalar prior, not a semantic verifier.
        return ((base.startswith('edge_') and not base.startswith('edge_edge_confidence_')) or
                any(token in base for token in ('source','provenance','span','evidence')))
    if variant=='NO_STRUCTURE':
        structural_terms=('query','anchor','first_subject','strict_bridge','duplicate','direction','continuity',
                          'logical','same_branch','output_domain','identity','second_hop')
        structural_exact={'n_edges','n_branches','candidate_branch_count','candidate_edge_count',
                          'plan_operation_confidence','answer_slot_type_valid','answer_slot_surface_valid'}
        return (any(token in base for token in structural_terms) or base in structural_exact or
                base.startswith(('kind_','operator_','operation=','mode=','relations=')))
    return False


def mask_records(records,variant):
    return [{**record,'features':{name:value for name,value in record['features'].items()
                                 if not remove_feature(name,variant)}} for record in records]


def train(out):
    cache=out/'training_features_FULL.jsonl';records=read(cache)
    all_names=sorted({name for record in records for name in record['features']})
    summary=[];feature_groups=[]
    for variant in ('NO_EVIDENCE','NO_STRUCTURE'):
        masked=mask_records(records,variant);started=time.perf_counter()
        model=fit_pairwise(masked,REGULARIZATION,disabled=())
        model.update({'controlled_ablation':variant,'controlled_mask_version':'complete-base-name-mask-v1',
                      'training_full_feature_cache_sha256':sha(cache),
                      'mask_applied_before_training':True,'validation_used_for_tuning':False,
                      'same_regularization_as_full':True,'test_candidate_budget':20})
        path=out/f'controlled_selector_model_{variant}.json';dump(path,model)
        summary.append({'variant':variant,'regularization':REGULARIZATION,'training_questions':model['training_questions'],
                        'training_records':len(records),'features':len(model['feature_names']),
                        'removed_features':len(all_names)-len(model['feature_names']),
                        'pair_count':model['pair_count'],'seconds':time.perf_counter()-started,'model_sha256':sha(path)})
        for name in all_names:feature_groups.append({'variant':variant,'feature':name,'base_name':base_name(name),'removed':int(remove_feature(name,variant))})
        print('controlled trained',summary[-1],flush=True)
    write_csv(out/'controlled_ablation_training.csv',summary)
    write_csv(out/'controlled_ablation_feature_groups.csv',feature_groups)
    full=json.loads((out/'selector_model_FULL.json').read_text())
    if float(full['regularization'])!=REGULARIZATION:raise RuntimeError('FULL regularization mismatch')
    dump(out/'controlled_ablation_model_freeze.json',{'status':'FROZEN_BEFORE_CONTROLLED_TEST_EVALUATION',
         'regularization':REGULARIZATION,'training_cache_sha256':sha(cache),
         'models':{name:sha(out/('selector_model_FULL.json' if name=='FULL' else f'controlled_selector_model_{name}.json')) for name in VARIANTS},
         'candidate_budget':20,'validation_used_for_tuning':False,
         'feature_group_file_sha256':sha(out/'controlled_ablation_feature_groups.csv')})


def evaluate(out,include_natural=True):
    frozen=json.loads((out/'controlled_ablation_model_freeze.json').read_text())
    models={}
    for variant in VARIANTS:
        path=out/('selector_model_FULL.json' if variant=='FULL' else f'controlled_selector_model_{variant}.json')
        if sha(path)!=frozen['models'][variant]:raise RuntimeError('controlled model hash changed')
        models[variant]=json.loads(path.read_text())
    sources=[('NEW_CONFIRM300',out/'new_confirmation_predictions.jsonl'),
             ('HISTORICAL300',out/'historical_diagnostic_predictions.jsonl')]
    if include_natural:sources.append(('NATURAL400_RETROSPECTIVE',out/'natural_predictions.jsonl'))
    predictions=[];cost=[];sources_seen=[]
    for cohort,path in sources:
        if not path.exists():
            print('not ready',path,flush=True);continue
        source_hash=sha(path);rows=read(path)
        if cohort=='NEW_CONFIRM300':
            freeze_path=out/'new_confirmation_prediction_freeze.json'
            if not freeze_path.exists() or json.loads(freeze_path.read_text())['sha256']!=source_hash:
                raise RuntimeError('new confirmation predictions not frozen')
        sources_seen.append({'cohort':cohort,'path':str(path),'sha256':source_hash,'rows':len(rows)})
        for index,row in enumerate(rows):
            started=time.perf_counter()
            fs=feature_rows(row['question'],row['trace'],row['union'],row['v2'],disabled=())
            if len(fs)>20:raise RuntimeError('candidate budget changed')
            for variant,model in models.items():
                masked=[{**entry,'features':{name:value for name,value in entry['features'].items()
                                          if not remove_feature(name,variant)}} for entry in fs]
                scores=probabilities(masked,model);selected_index=int(np.argmax(scores)) if len(scores) else -1
                predictions.append({'cohort':cohort,'context':row.get('context','ProvidedContext'),'qid':row['qid'],
                                    'question':row['question'],'variant':variant,'candidate_count':len(fs),
                                    'selected_rank':selected_index+1 if selected_index>=0 else 0,
                                    'selected':fs[selected_index]['plan'] if selected_index>=0 else None,
                                    'old_selected':fs[0]['plan'] if fs else None,
                                    'runtime_gold_access':False})
            cost.append({'cohort':cohort,'context':row.get('context','ProvidedContext'),'qid':row['qid'],
                         'all_three_variants_seconds':time.perf_counter()-started})
            if (index+1)%100==0:print('controlled predicted',cohort,index+1,flush=True)
    if not any(x['cohort']=='NEW_CONFIRM300' for x in sources_seen):
        raise RuntimeError('new confirmation not ready; models remain frozen')
    jsonl(out/'controlled_ablation_predictions.jsonl',predictions)
    dump(out/'controlled_ablation_prediction_freeze.json',{'status':'FROZEN_BEFORE_CONTROLLED_GOLD_EVALUATION',
         'sha256':sha(out/'controlled_ablation_predictions.jsonl'),'sources':sources_seen,'models':frozen['models'],
         'runtime_gold_access':False,'candidate_budget':20})
    labels=load_raw({row['qid'] for row in predictions},True);details=[]
    for row in predictions:
        label=labels[row['qid']];selected=row['selected'];old=row['old_selected']
        exact=int(bool(selected and candidate_correct(selected,label)[0]));old_exact=int(bool(old and candidate_correct(old,label)[0]))
        details.append({key:row[key] for key in ('cohort','context','qid','variant','candidate_count','selected_rank')}|
                       {'operation':truth_operation(label)[0],'generated':int(bool(selected)),'exact':exact,
                        'old_v4_union_exact':old_exact,'rescued_wrong_top1':int(exact and not old_exact),
                        'lost_correct_top1':int(old_exact and not exact),'regularization':REGULARIZATION,
                        'candidate_budget':20})
    write_csv(out/'controlled_algorithm_ablation.csv',details)
    summary=[]
    for key in sorted({(row['cohort'],row['context'],row['variant']) for row in details}):
        group=[row for row in details if (row['cohort'],row['context'],row['variant'])==key]
        n=len(group);generated=sum(row['generated'] for row in group);exact=sum(row['exact'] for row in group)
        summary.append({'cohort':key[0],'context':key[1],'variant':key[2],'n':n,'generated':generated,'exact':exact,
                        'correct_coverage':exact/n,'precision':exact/max(1,generated),'regularization':REGULARIZATION,
                        'rescued_wrong_top1':sum(row['rescued_wrong_top1'] for row in group),
                        'lost_correct_top1':sum(row['lost_correct_top1'] for row in group),'candidate_budget':20})
    write_csv(out/'controlled_algorithm_ablation_summary.csv',summary)
    write_csv(out/'controlled_ablation_runtime.csv',cost)
    dump(out/'controlled_ablation_validation.json',{'status':'PASS','summary':summary,
         'training_questions':models['FULL']['training_questions'],'same_regularization':REGULARIZATION,
         'same_candidate_budget':20,'same_training_cache':True,'new_confirmation_tuning':False,
         'api_calls':0,'reader_calls':0,'sealed_access':False,'sources':sources_seen})
    print(json.dumps(summary,indent=2))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['train','evaluate']);parser.add_argument('--out',type=Path,default=OUT)
    parser.add_argument('--skip-natural',action='store_true');args=parser.parse_args()
    train(args.out) if args.phase=='train' else evaluate(args.out,not args.skip_natural)
if __name__=='__main__':main()
