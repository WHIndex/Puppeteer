"""Checkpointed Graph-observable recovery; labels loaded after prediction freeze."""
from __future__ import annotations
import argparse,csv,json,time
from pathlib import Path
from collections import defaultdict
from . import recovery_core as core
from experiments.dccer_v5_parallel_optimization_graph_e2e.protocol import ROOT,V5
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import validate_target
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials
from experiments.dccer_v5_parallel_optimization_graph_e2e.evidence_coverage import audit_support
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import sha,dump,write_csv
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type
from experiments.dccer_baseline300_native_e2e.analyze import em,f1

OLD=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'
OUT=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
DEST=OUT/'recovery'

def predict(tag='iteration1'):
    dest=DEST/tag;dest.mkdir(parents=True,exist_ok=True)
    marker=dest/'prediction_freeze.json';source=OLD/'source_boundary_baseline300_predictions.jsonl'
    if marker.exists():
        assert sha(dest/'predictions.jsonl')==json.loads(marker.read_text())['sha256'];return
    codehash={p.name:sha(p) for p in Path(__file__).parent.glob('recovery_*.py')}
    dump(dest/'algorithm_freeze.json',{'status':'FROZEN_BEFORE_PREDICTION','version':core.VERSION,'source_hashes':codehash,'model_sha256':sha(V5/'selector_model_FULL.json'),'candidate_budget':40,'runtime_gold_access':False})
    model=json.loads((V5/'selector_model_FULL.json').read_text());tmp=dest/'predictions.jsonl.tmp';n=0;started=time.perf_counter()
    with source.open() as handle,tmp.open('w') as out:
        for line in handle:
            if not line.strip():continue
            row=json.loads(line);start=time.perf_counter();variants=core.boundary_variants(row,model) if tag=='iteration1' else core.recovery_variants(row,model)
            base={'selected':row['selected_plan'],'candidates':row['augmented']['candidate_plans'][:40]}
            item={'qid':row['qid'],'question':row['question'],'variants':{'FROZEN_SOURCE':base,**variants},'seconds':time.perf_counter()-start,
                'observable_doc_ids':row['trace'].get('doc_ids',[]),'runtime_gold_access':False}
            out.write(json.dumps(item,ensure_ascii=False)+'\n');n+=1
            if n%50==0:print(tag,n,flush=True)
    tmp.replace(dest/'predictions.jsonl')
    dump(marker,{'status':'FROZEN_BEFORE_LABEL_ACCESS','sha256':sha(dest/'predictions.jsonl'),'input_sha256':sha(source),'n':n,
        'wall_seconds':time.perf_counter()-started,'API_calls':0,'GPU_calls':0,'runtime_gold_access':False})

def evaluate(tag='iteration1'):
    dest=DEST/tag;marker=json.loads((dest/'prediction_freeze.json').read_text());assert sha(dest/'predictions.jsonl')==marker['sha256']
    rows=[json.loads(l) for l in (dest/'predictions.jsonl').open()];labels=labels_for({r['qid'] for r in rows})
    old={r['qid']:r for r in csv.DictReader((OLD/'graph_observable_bottleneck.csv').open())};detail=[]
    for row in rows:
        y=labels[row['qid']];kind=answer_type(row['question']);prior=old[row['qid']]
        catalog=defaultdict(list)
        for v in row['variants'].values():
            for p in v['candidates']:
                for b in p['branches']:
                    for e in b['edges']:catalog[e['predicate']].append(e['object'])
        for version,variant in row['variants'].items():
            p=variant['selected'];pool=variant['candidates'];ordered=([p]+[x for x in pool if _plan_signature(x)!=_plan_signature(p)]) if p else pool
            flags=[candidate_correct(x,y)[0] for x in ordered];exact=bool(p and candidate_correct(p,y)[0]);value=(p or {}).get('observable_clean_conclusion')
            logical=bool(value is not None and semantic_equal(value,y['answer'],kind)[0]);target=validate_target(p,row['question'],{})
            distinct=bool(target.get('value') and not semantic_equal(target['value'],y['answer'],kind)[0]);ready=bool(target.get('ready'))
            material=bool(build_materials(row['qid'],row['question'],p,catalog))
            detail.append({'qid':row['qid'],'question':row['question'],'version':version,'candidate_count':len(pool),'generated':int(bool(p)),
                'recall20':int(any(flags[:20])),'recall40':int(any(flags[:40])),'top1_exact':int(exact),'logical_correct':int(logical),
                'target_ready':int(ready),'target_distinct':int(distinct),'material_ready':int(material),
                'exact_logical_distinct':int(exact and logical and ready and distinct),'exact_logical_distinct_material':int(exact and logical and ready and distinct and material),
                'clean_conclusion':value,'gold':y['answer'],'strict_em':em(value,y['answer'],[]),'strict_f1':f1(value,y['answer'],[]),
                'original_visible_gold_candidate_absent116':int(prior['all_observable_support_sentences_complete']=='1' and prior['candidate_recall40']=='0'),
                'support_sentences_complete':int(prior['all_observable_support_sentences_complete']),'seconds':row['seconds']})
    write_csv(dest/'results.csv',detail);groups=defaultdict(list)
    for r in detail:groups[r['version']].append(r)
    keys=['generated','recall20','recall40','top1_exact','logical_correct','target_ready','material_ready','exact_logical_distinct','exact_logical_distinct_material']
    summary=[{'version':v,'n':len(g),**{k:sum(r[k] for r in g) for k in keys},'plan_precision':sum(r['top1_exact'] for r in g)/max(1,sum(r['generated'] for r in g)),
        'recovered_of116':sum(r['recall40'] for r in g if r['original_visible_gold_candidate_absent116']),
        'strict_em':sum(r['strict_em'] for r in g)/len(g),'strict_f1':sum(r['strict_f1'] for r in g)/len(g)} for v,g in groups.items()]
    by={(r['qid'],r['version']):r for r in detail};paired=[]
    for v in groups:
        if v=='FROZEN_SOURCE':continue
        for k in ['recall20','recall40','top1_exact','logical_correct','exact_logical_distinct_material']:
            gains=sum(by[q,v][k] and not by[q,'FROZEN_SOURCE'][k] for q in labels);losses=sum(by[q,'FROZEN_SOURCE'][k] and not by[q,v][k] for q in labels)
            paired.append({'version':v,'metric':k,'gain':gains,'loss':losses,'net':gains-losses})
    write_csv(dest/'summary.csv',summary);write_csv(dest/'paired.csv',paired);dump(dest/'validation.json',{'status':'COMPLETED_DEVELOPMENT_ONLY','summary':summary,'paired':paired,'prediction_freeze':marker})
    print(json.dumps({'summary':summary,'paired':paired},ensure_ascii=False,indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--tag',default='iteration1');ap.add_argument('--phase',choices=['predict','evaluate','both'],default='both');a=ap.parse_args()
    if a.phase in ['predict','both']:predict(a.tag)
    if a.phase in ['evaluate','both']:evaluate(a.tag)
