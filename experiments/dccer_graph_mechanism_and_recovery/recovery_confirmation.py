"""Final independent natural-Graph confirmation and preselected pilot export."""
from __future__ import annotations
import argparse,copy,csv,hashlib,json,subprocess,time,shutil
from pathlib import Path
from collections import defaultdict,Counter
from concurrent.futures import ProcessPoolExecutor,as_completed
from .recovery_run import ROOT,OLD,OUT,DEST,V5
from . import recovery_core as core
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import validate_target
from experiments.dccer_v5_parallel_optimization_graph_e2e.integrated_version import improve
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_version import add_source
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,sha,write_csv,row_anchors
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type,semantic_equal
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials
from experiments.dccer_generalized_dependency_planning.reader_validation import materials as legacy_materials
from experiments.dccer_baseline300_native_e2e.analyze import em,f1

CACHE=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization/native_clean_results/clean/2wiki/Graph'
CONF=DEST/'confirmation'
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl'

def freeze():
    path=DEST/'final_algorithm_freeze.json';code=Path(__file__).parent
    inputs=list(code.glob('recovery_*.py'))+[ROOT/'experiments/dccer_v5_parallel_optimization_graph_e2e'/x for x in ['source_boundary.py','typed_logical_executor.py','structural_refinement.py']]
    hashes={str(p.relative_to(ROOT)):sha(p) for p in inputs}
    if path.exists():
        prior=json.loads(path.read_text());assert prior['source_hashes']==hashes,'final algorithm changed after freeze';return prior
    value={'status':'FROZEN_BEFORE_INDEPENDENT_GRAPH_COHORT','version':core.VERSION,'source_hashes':hashes,'model_sha256':sha(V5/'selector_model_FULL.json'),
        'candidate_budget':40,'final_variant':'NO_EXPLICIT_ALIAS','runtime_gold_access':False,'model_retrained':False,'selection':'DEVELOPMENT_GAIN_WITH_SIMPLER_NO_ALIAS_ABLATION',
        'SEALED_labels_accessed':False,'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    dump(path,value);snapshot=DEST/'final_source_snapshot';snapshot.mkdir(exist_ok=True)
    for p in inputs:shutil.copy2(p,snapshot/p.name)
    return value

def prior_manifests():
    paths=[]
    for folder in ['20261127_230235_dccer_generalized_dependency_planning','20261127_222431_dccer_typed_dependency_planning',
                   '20261128_100949_dccer_evidence_dependency_recovery_v4','20261128_104117_dccer_structural_plan_selection_v5']:
        base=ROOT/'runs'/folder;paths+=list(base.glob('*manifest.json'))
        for sub in ['iteration_v2_confirm','final_confirmation']:paths+=list((base/sub).glob('*manifest.json'))
    for base in (ROOT/'runs').iterdir():
        if base.is_dir() and 'dependency_selection_v3' in base.name:paths+=list(base.glob('*manifest.json'))
    paths += [OLD/'fresh_confirmation/confirmation_manifest.json',OLD/'source_confirmation/confirmation_manifest.json',
              OLD/'graph_v5/historical300_manifest.json',OUT/'fluent_cohort_manifest.json']
    return list(dict.fromkeys(p for p in paths if p.exists()))

def cohort():
    freeze();CONF.mkdir(exist_ok=True);target=CONF/'manifest.json'
    if target.exists():return json.loads(target.read_text())
    paths=prior_manifests();prior=set();anchor_excluded=set()
    for p in paths:
        data=json.loads(p.read_text())
        if isinstance(data.get('qids'),list):prior.update(data['qids'])
        for item in data.get('items',data.get('questions',[])):
            if isinstance(item,dict):
                if item.get('qid'):prior.add(item['qid'])
                anchor_excluded.update(item.get('anchors',[]))
    # Read only QID/question/context-title fields for anchor exclusion.
    for split in ['train','validation']:
        for line in (RAW.parent/(split+'.jsonl')).open():
            raw=json.loads(line)
            if raw['id'] in prior:anchor_excluded.update(row_anchors({'question':raw['question'],'context':{'title':raw['context']['title']}}))
    available={p.name.split('.json')[0]:p for p in CACHE.iterdir() if '.json' in p.name}
    candidates=[];parent={};owner={};rawrows={}
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[b]=a
    for line in RAW.open():
        raw=json.loads(line);qid=raw['id']
        anchors=row_anchors({'question':raw['question'],'context':{'title':raw['context']['title']}})
        row={'qid':qid,'question':raw['question'],'anchors':anchors};rawrows[qid]=row;parent[qid]=qid
        for anchor in anchors:
            if anchor in owner:union(qid,owner[anchor])
            else:owner[anchor]=qid
    groups=defaultdict(list)
    for q,row in rawrows.items():groups[find(q)].append(row)
    seed='graph-recovery-unseen-cache300-after-final-freeze-20261128'
    for members in groups.values():
        if any(r['qid'] in prior or set(r['anchors'])&anchor_excluded for r in members):continue
        eligible=[r for r in members if r['qid'] in available and r['anchors']]
        if not eligible:continue
        chosen=min(eligible,key=lambda r:hashlib.sha256((seed+'|'+r['qid']).encode()).hexdigest())
        group_anchors=sorted({a for r in members for a in r['anchors']})
        candidates.append({**chosen,'anchor_group_id':hashlib.sha256(json.dumps(group_anchors).encode()).hexdigest()[:20],
            'component_qids':[r['qid'] for r in members],'cache_path':str(available[chosen['qid']]),
            'selection_rank':hashlib.sha256((seed+'|'+chosen['qid']).encode()).hexdigest()})
    chosen=sorted(candidates,key=lambda r:r['selection_rank'])[:300];assert len(chosen)==300
    value={'status':'FROZEN_BEFORE_PREDICTIONS_OR_CONFIRMATION_LABELS','items':chosen,'qids':[r['qid'] for r in chosen],'n':300,'seed':seed,
        'candidate_components':len(candidates),'available_cache_files':len(available),'excluded_prior_qids':len(prior),'excluded_prior_anchors':len(anchor_excluded),
        'prior_manifest_sha256':{str(p):sha(p) for p in paths},'P1_qid_overlap':0,'prior_anchor_overlap':0,
        'selection_rule':'ONE_QID_PER_UNSEEN_CONNECTED_ANCHOR_COMPONENT_THEN_SHA_ORDER','cached_Reader_answers_used':False,
        'cohort_bias':'AVAILABLE_HISTORICAL_V1_ELIGIBILITY_POOL_NOT_UNRESTRICTED_DATASET_RANDOM_SAMPLE','runtime_gold_access':False,
        'algorithm_freeze_sha256':sha(DEST/'final_algorithm_freeze.json')}
    dump(target,value);return value

def _one(item):
    from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
    from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates
    from experiments.dccer_structural_plan_selection_v5.run_v5 import predict_row
    started=time.perf_counter();path=Path(item['cache_path'])
    raw=json.loads(subprocess.check_output(['/opt/miniconda3/bin/zstd','-q','-dc',str(path)])) if path.suffix=='.zst' else json.loads(path.read_text())
    assert raw['retriever']=='Graph' and raw['qid']==item['qid']
    trace={k:raw['trace'][k] for k in ['question','docs','doc_ids','scores','candidate_facts','accepted_facts','native_dense_fallback'] if k in raw['trace']}
    question=item['question'];v2=plan_candidates(question,trace,20);v4=recover_candidate_plans(question,trace,80)
    model=json.loads((V5/'selector_model_FULL.json').read_text());base=predict_row({'qid':item['qid'],'question':question,'trace':trace,'v2':v2,'v4raw':v4,'union':merge_v2_v4_candidates(v2,v4),'context':'IndependentCachedNaturalGraph'}, {'FULL':model})
    base=add_source(improve(base));variant=core.recovery_variants(base,model,ablations=False)['NO_EXPLICIT_ALIAS']
    result={'qid':item['qid'],'question':question,'trace':trace,'variants':{
        'FROZEN_V5':{'selected':base['decisions']['FULL_V5']['selected'],'candidates':base['augmented']['candidate_plans'][:40]},
        'FROZEN_SOURCE':{'selected':base['selected_plan'],'candidates':base['augmented']['candidate_plans'][:40]},'GRAPH_RECOVERY':variant},
        'input_cache_sha256':sha(path),'index_graph_sha256':raw.get('index_graph_sha256'),'cache_source':str(path),
        'runtime_gold_access':False,'legacy_Gold_and_Reader_fields_passed_to_planner':False,'seconds':time.perf_counter()-started}
    dump(CONF/'checkpoints'/f"{item['qid']}.json",result);return item['qid']

def predict(workers=8):
    manifest=cohort();marker=CONF/'prediction_freeze.json'
    if marker.exists():assert sha(CONF/'predictions.jsonl')==json.loads(marker.read_text())['sha256'];return
    pending=[x for x in manifest['items'] if not (CONF/'checkpoints'/f"{x['qid']}.json").exists()];started=time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,future in enumerate(as_completed([pool.submit(_one,item) for item in pending])):
            future.result();done=300-len(pending)+i+1
            dump(CONF/'progress.json',{'status':'PREDICTING_WITHOUT_LABELS','completed':done,'total':300,'workers':workers,'wall_seconds':time.perf_counter()-started})
            if done%25==0:print('natural Graph confirmation',done,flush=True)
    path=CONF/'predictions.jsonl';tmp=path.with_suffix('.jsonl.tmp')
    with tmp.open('w') as out:
        for item in manifest['items']:out.write(json.dumps(json.loads((CONF/'checkpoints'/f"{item['qid']}.json").read_text()),ensure_ascii=False)+'\n')
    tmp.replace(path);dump(marker,{'status':'FROZEN_BEFORE_LABEL_EVALUATION','sha256':sha(path),'manifest_sha256':sha(CONF/'manifest.json'),'algorithm_freeze_sha256':sha(DEST/'final_algorithm_freeze.json'),'wall_seconds':time.perf_counter()-started,'API_calls':0,'GPU_calls':0})

def evaluate():
    freeze();marker=json.loads((CONF/'prediction_freeze.json').read_text());assert sha(CONF/'predictions.jsonl')==marker['sha256']
    manifest=json.loads((CONF/'manifest.json').read_text());labels=labels_for(set(manifest['qids']));detail=[]
    from .recovery_source_audit import source_contract
    for line in (CONF/'predictions.jsonl').open():
        row=json.loads(line);y=labels[row['qid']];catalog=defaultdict(list)
        for v in row['variants'].values():
            for p in v['candidates']:
                for b in p['branches']:
                    for e in b['edges']:catalog[e['predicate']].append(e['object'])
        for version,v in row['variants'].items():
            p=v['selected'];pool=v['candidates'];ordered=([p]+[x for x in pool if _plan_signature(x)!=_plan_signature(p)]) if p else pool
            flags=[candidate_correct(x,y)[0] for x in ordered];exact=bool(p and candidate_correct(p,y)[0]);value=(p or {}).get('observable_clean_conclusion')
            logical=bool(value is not None and semantic_equal(value,y['answer'],answer_type(row['question']))[0])
            if version=='FROZEN_V5':
                from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target as vt
            else:vt=validate_target
            target=vt(p,row['question'],row['trace']);ready=bool(target.get('ready'));distinct=bool(target.get('value') and not semantic_equal(target['value'],y['answer'],answer_type(row['question']))[0])
            material=bool(build_materials(row['qid'],row['question'],p,catalog));legacy=bool(ready and legacy_materials({'qid':row['qid'],'GeneralizedDependencyPlanning':{'selected':p}},catalog)) if p else False
            edges=[e for b in (p or {}).get('branches',[]) for e in b['edges']];contracts=[source_contract(e,row['question'],row['trace']) for e in edges]
            detail.append({'cohort':'INDEPENDENT_NATURAL_GRAPH300','qid':row['qid'],'question':row['question'],'version':version,'candidate_count':len(pool),'generated':int(bool(p)),
                'recall20':int(any(flags[:20])),'recall40':int(any(flags[:40])),'top1_exact':int(exact),'logical_correct':int(logical),'target_ready':int(ready),'material_ready':int(material),
                'legacy_material_ready':int(legacy),'exact_logical_distinct':int(exact and logical and ready and distinct),
                'exact_logical_distinct_material':int(exact and logical and ready and distinct and material),'exact_logical_distinct_legacy_material':int(exact and logical and ready and distinct and legacy),
                'strict_source_contract':int(bool(edges) and all(x=='SOURCE_CONTRACT_SUPPORTED' for x in contracts)),'source_contract_states':json.dumps(contracts),
                'gold':y['answer'],'clean_conclusion':value,'target':target.get('value',''),'strict_em':em(value,y['answer'],[]),'strict_f1':f1(value,y['answer'],[]),
                'native_dense_fallback':int(row['trace'].get('native_dense_fallback',False)),'seconds':row['seconds']})
    write_csv(CONF/'results.csv',detail);groups=defaultdict(list)
    for r in detail:groups[r['version']].append(r)
    keys=['generated','recall20','recall40','top1_exact','logical_correct','target_ready','material_ready','legacy_material_ready','exact_logical_distinct','exact_logical_distinct_material','exact_logical_distinct_legacy_material','strict_source_contract','native_dense_fallback']
    summary=[{'cohort':'INDEPENDENT_NATURAL_GRAPH300','version':v,'n':len(g),**{k:sum(r[k] for r in g) for k in keys},'plan_precision':sum(r['top1_exact'] for r in g)/max(1,sum(r['generated'] for r in g)),
        'strict_em':sum(r['strict_em'] for r in g)/len(g),'strict_f1':sum(r['strict_f1'] for r in g)/len(g)} for v,g in groups.items()]
    by={(r['qid'],r['version']):r for r in detail};paired=[]
    for base in ['FROZEN_SOURCE','FROZEN_V5']:
        for k in ['recall20','recall40','top1_exact','logical_correct','exact_logical_distinct_material','exact_logical_distinct_legacy_material']:
            gains=sum(by[q,'GRAPH_RECOVERY'][k] and not by[q,base][k] for q in labels);losses=sum(by[q,base][k] and not by[q,'GRAPH_RECOVERY'][k] for q in labels)
            paired.append({'baseline':base,'metric':k,'gain':gains,'loss':losses,'net':gains-losses})
    write_csv(CONF/'summary.csv',summary);write_csv(CONF/'paired.csv',paired);dump(CONF/'validation.json',{'status':'COMPLETED_NO_FURTHER_TUNING','summary':summary,'paired':paired,'prediction_freeze':marker,'cohort_bias':manifest['cohort_bias']})
    print(json.dumps({'summary':summary,'paired':paired},ensure_ascii=False,indent=2))

def pilot():
    freeze();dest=DEST/'pilot30';dest.mkdir(exist_ok=True)
    oldmanifest=json.loads((OLD/'graph_source/historical300_manifest.json').read_text());seed='recovery-development-pilot30-fixed-no-outcome-selection-20261128'
    qids=sorted(oldmanifest['qids'],key=lambda q:hashlib.sha256((seed+'|'+q).encode()).hexdigest())[:30]
    questions=[r for r in oldmanifest['questions'] if r['qid'] in qids];questions.sort(key=lambda r:qids.index(r['qid']))
    dump(dest/'manifest.json',{'status':'FROZEN_BEFORE_NEW_READER','qids':qids,'questions':questions,'seed':seed,'n':30,'selection_rule':'SHA_QID_FULL300_NO_PLAN_OR_READER_OUTCOME_FILTER','source_manifest_sha256':sha(OLD/'graph_source/historical300_manifest.json'),'runtime_gold_access':False})
    choices={r['qid']:r['variants']['NO_EXPLICIT_ALIAS'] for r in (json.loads(l) for l in (DEST/'iteration2/predictions.jsonl').open()) if r['qid'] in qids}
    with (dest/'before_predictions.jsonl').open('w') as before,(dest/'after_predictions.jsonl').open('w') as after:
        for line in (OLD/'source_boundary_baseline300_predictions.jsonl').open():
            row=json.loads(line)
            if row['qid'] not in qids:continue
            before.write(json.dumps(row,ensure_ascii=False)+'\n');new=choices[row['qid']]
            row['selected_plan']=new['selected'];row['decisions']['RECOVERY_NEXT']={'selected':new['selected']}
            row['augmented']={**row['augmented'],'candidate_plans':new['candidates'],'candidate_count':len(new['candidates']),'candidate_limit':40}
            row['recovery_version']=core.VERSION;after.write(json.dumps(row,ensure_ascii=False)+'\n')
    dump(dest/'freeze.json',{'status':'READY_FOR_SEPARATE_NATURAL_GRAPH_VALIDATION','n':30,'sha256':{p.name:sha(p) for p in [dest/'manifest.json',dest/'before_predictions.jsonl',dest/'after_predictions.jsonl']},'algorithm_freeze_sha256':sha(DEST/'final_algorithm_freeze.json'),'validator':'source_boundary.validate_target','renderer':'UNCHANGED_LEGACY_FOR_ALGORITHM_COMPARISON','Reader_status':'NOT_RUN'})
    print('pilot30 ready',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['pilot','predict','evaluate','all']);p.add_argument('--workers',type=int,default=8);a=p.parse_args()
    if a.phase=='pilot':pilot()
    elif a.phase=='predict':predict(a.workers)
    elif a.phase=='evaluate':evaluate()
    else:predict(a.workers);evaluate()
