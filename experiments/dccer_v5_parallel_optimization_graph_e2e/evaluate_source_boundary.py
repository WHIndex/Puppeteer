"""One isolated source-boundary development trial, fixed model and candidates."""
from __future__ import annotations
import json,time
from pathlib import Path
from collections import defaultdict
from .source_boundary import repair_source_boundary,validate_target,VERSION
from .compare_history import DEFAULT_OUT,labels_for,sha,write_csv
from .typed_logical_executor import validate_target as previous_target
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import load_raw
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type

def main():
    out=DEFAULT_OUT;sources=[('HISTORICAL300_GRAPH_DEVELOPMENT',out/'bestdev_baseline300_predictions.jsonl'),('V5_PRIOR300_PROVIDED_DEVELOPMENT',out/'bestdev_development_predictions.jsonl')]
    path=out/'source_boundary_predictions.jsonl';tmp=path.with_suffix('.jsonl.tmp');timings=[];n=0
    with tmp.open('w') as f:
        for cohort,source in sources:
            for line in source.open():
                r=json.loads(line);before=r['decisions']['BEST_DEV'].get('selected');struct=r['decisions']['STRUCTURE_ONLY'].get('selected')
                start=time.perf_counter();after=repair_source_boundary(struct,r['question'],r['trace']);timings.append(time.perf_counter()-start)
                if before:assert before['branches']==after['branches']
                record={'qid':r['qid'],'question':r['question'],'cohort':cohort,'before':before,'after':after,'runtime_gold_access':False}
                f.write(json.dumps(record,ensure_ascii=False)+'\n');n+=1
    tmp.replace(path)
    freeze={'status':'FROZEN_BEFORE_LABEL_EVALUATION','version':VERSION,'code_sha256':sha(Path(__file__).with_name('source_boundary.py')),
        'predictions_sha256':sha(path),'sources':{str(p):sha(p) for _,p in sources},'rows':n,'no_candidate_expansion':True,'no_model_training':True,'no_edge_changes':True,
        'new_confirmation_used':False,'API_calls':0,'GPU_calls':0,'mean_ms':1000*sum(timings)/len(timings)}
    (out/'source_boundary_prediction_freeze.json').write_text(json.dumps(freeze,ensure_ascii=False,indent=2)+'\n')
    rows=[json.loads(l) for l in path.open()];labels={}
    for cohort,_ in sources:
        qids={r['qid'] for r in rows if r['cohort']==cohort};labels[cohort]=labels_for(qids) if 'GRAPH' in cohort else load_raw(qids,True)
    detail=[]
    for r in rows:
        y=labels[r['cohort']][r['qid']];kind=answer_type(r['question']);pair={}
        for name in ['before','after']:
            p=r[name];exact=bool(p and candidate_correct(p,y)[0]);v=(p or {}).get('observable_clean_conclusion');logical=bool(v is not None and semantic_equal(v,y['answer'],kind)[0])
            surface=(previous_target if name=='before' else validate_target)(p,r['question'],{})
            target=surface.get('value','');distinct=bool(target and not semantic_equal(target,y['answer'],kind)[0])
            pair[name]={'cohort':r['cohort'],'qid':r['qid'],'question':r['question'],'operation':truth_operation(y)[0],'version':'FROZEN_BEST_DEV' if name=='before' else 'SOURCE_BOUNDARY',
                'generated_plan':int(bool(p)),'plan_exact':int(exact),'logical_correct':int(logical),'exact_and_logical':int(exact and logical),
                'observable_conclusion':v,'gold':y['answer'],'target':target,'target_ready':int(surface.get('ready',False)),
                'target_type_valid':int(surface.get('type_valid',False)),'target_gold_equivalent':int(bool(target) and not distinct),
                'exact_and_distinct_target':int(exact and surface.get('ready',False) and distinct),'exact_logical_distinct':int(exact and logical and surface.get('ready',False) and distinct),
                'boundary_clean_rule':((p or {}).get('source_boundary') or {}).get('clean',{}).get('boundary_rule',''),
                'boundary_target_rule':((p or {}).get('source_boundary') or {}).get('target',{}).get('boundary_rule','')}
        pair['after']['logical_gain']=int(pair['after']['logical_correct'] and not pair['before']['logical_correct']);pair['after']['logical_loss']=int(pair['before']['logical_correct'] and not pair['after']['logical_correct'])
        pair['after']['target_qualified_gain']=int(pair['after']['exact_and_distinct_target'] and not pair['before']['exact_and_distinct_target']);pair['after']['target_qualified_loss']=int(pair['before']['exact_and_distinct_target'] and not pair['after']['exact_and_distinct_target'])
        detail.extend(pair.values())
    write_csv(out/'source_boundary_results.csv',detail);groups=defaultdict(list)
    for r in detail:groups[(r['cohort'],r['version'])].append(r)
    summary=[]
    for (cohort,version),rs in groups.items():summary.append({'cohort':cohort,'version':version,'n':len(rs),**{k:sum(r.get(k,0) for r in rs) for k in ['generated_plan','plan_exact','logical_correct','exact_and_logical','target_ready','target_type_valid','target_gold_equivalent','exact_and_distinct_target','exact_logical_distinct','logical_gain','logical_loss','target_qualified_gain','target_qualified_loss']}})
    write_csv(out/'source_boundary_summary.csv',summary)
    (out/'source_boundary_validation.json').write_text(json.dumps({'status':'COMPLETED_DEVELOPMENT_ONLY','freeze':freeze,'summary':summary},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
