"""Freeze a new mechanism-development cohort from available natural Graph traces."""
from __future__ import annotations
import csv,hashlib,json,subprocess,time
from collections import Counter,defaultdict
from pathlib import Path
from .fluent_materials import render,ENC,VERSION
from experiments.dccer_v5_parallel_optimization_graph_e2e.protocol import ROOT,OUT as PRIOR,V5
from experiments.dccer_v5_parallel_optimization_graph_e2e.integrated_version import improve
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_version import add_source
from experiments.dccer_v5_parallel_optimization_graph_e2e.gold_blind_input_audit import sanitize
from experiments.dccer_structural_plan_selection_v5.run_v5 import predict_row
from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates,operation_candidates
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import atomic_json,atomic_text,sha,write_csv,document_id
from experiments.dccer_baseline300_native_e2e.reader_graph import PROMPT,messages,request_hash
OUT=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
HISTORY=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization'
SEED='strong-fluent-natural-graph-dev120-before-materials-20261128'
CONDITIONS=('C0','C1','C2','C1L')

def prepare():
    dest=OUT/'fluent_natural';fixed=OUT/'fluent_fixed'
    for p in (dest,fixed):p.mkdir(parents=True,exist_ok=True)
    if (OUT/'fluent_protocol_freeze.json').exists():return
    paths={p.name.split('.')[0]:p for p in (HISTORY/'native_clean_results/clean/2wiki/Graph').glob('*.json.zst')}
    excludes={};known=[PRIOR/'graph_v5/historical300_manifest.json',PRIOR/'development_reader100_manifest.json',
        ROOT/'runs/20261127_222431_dccer_typed_dependency_planning/sealed_evaluation_manifest.json']
    for path in known:
        a=json.loads(path.read_text());ids=set(a.get('qids') or [x['qid'] for x in a.get('items',[])])
        excludes[str(path)]=ids
    prior_reader=V5/'v5_reader/reader_contexts_frozen.jsonl'
    excludes[str(prior_reader)]={json.loads(x)['qid'] for x in prior_reader.open() if x.strip()}
    excluded=set().union(*excludes.values());pool=[]
    # Only these CSV columns are consumed. No eligibility, answer or outcome filter.
    for row in csv.DictReader((HISTORY/'full_qa_eligibility.csv').open()):
        if row['dataset']!='2wiki' or row['qid'] not in paths or row['qid'] in excluded:continue
        operations=operation_candidates(row['question']);kind=operations[0]['kind'] if operations else 'UNSUPPORTED'
        pool.append({'qid':row['qid'],'question':row['question'],'split':row['split'],'predicted_operation':kind})
    pools=defaultdict(list)
    for row in pool:pools[row['predicted_operation']].append(row)
    # Allocate equally across available question-operation strata; never plan/material success.
    kinds=sorted(pools);quota={k:120//len(kinds)+(i<120%len(kinds)) for i,k in enumerate(kinds)}
    chosen=[]
    for k in kinds:
        ordered=sorted(pools[k],key=lambda r:hashlib.sha256((SEED+'|'+r['qid']).encode()).hexdigest())
        chosen+=ordered[:quota[k]]
    if len(chosen)<120:
        have={r['qid'] for r in chosen};rest=sorted([r for r in pool if r['qid'] not in have],key=lambda r:hashlib.sha256((SEED+'|'+r['qid']).encode()).hexdigest());chosen+=rest[:120-len(chosen)]
    assert len(chosen)==len({r['qid'] for r in chosen})==120
    chosen.sort(key=lambda r:hashlib.sha256((SEED+'|'+r['qid']).encode()).hexdigest())
    sample=OUT/'fluent_cohort_manifest.json'
    frozen={'status':'FROZEN_BEFORE_PLANNING_MATERIALS_AND_READER','seed':SEED,'n':120,'items':chosen,
       'pool_size':len(pool),'pool_operation_counts':dict(Counter(r['predicted_operation'] for r in pool)),
       'selected_operation_counts':dict(Counter(r['predicted_operation'] for r in chosen)),
       'exclusion_manifests':{p:{'sha256':sha(Path(p)),'qid_count':len(ids)} for p,ids in excludes.items()},
       'sealed_labels_or_predictions_accessed':False,'sealed_manifest_qids_used_only_to_exclude':True,
       'uses_material_eligibility_for_sampling':False,'uses_reader_outcomes_for_sampling':False,
       'role':'NEW_MECHANISM_DEVELOPMENT_NOT_INDEPENDENT_ALGORITHM_CONFIRMATION','corpus':'EXISTING_25494_CLEAN_HISTORICAL_BASE'}
    if sample.exists():assert json.loads(sample.read_text())==frozen
    else:atomic_json(sample,frozen)
    write_csv(OUT/'fluent_pool_question_types.csv',[{'operation':k,'available_qids':len(v),'selected':sum(x['predicted_operation']==k for x in chosen)} for k,v in sorted(pools.items())])
    model=json.loads((V5/'selector_model_FULL.json').read_text());preds=[];trace_hashes={}
    for i,item in enumerate(chosen):
        qid=item['qid'];checkpoint=OUT/'fluent_prediction_checkpoints'/f'{qid}.json'
        if checkpoint.exists():preds.append(json.loads(checkpoint.read_text()));continue
        record=json.loads(subprocess.check_output(['zstd','-qdc',str(paths[qid])]))
        assert record['qid']==qid and record['question']==item['question']
        assert record['index_graph_sha256']=='e3633d89816bd7827e194b90207bc66d42277a6bb590a85555a6cecec2818eaf'
        trace=sanitize(record['trace']);assert len(trace['docs'])>=5
        tr=dest/'observable_clean_traces/Graph'/f'{qid}.json'
        atomic_json(tr,{'qid':qid,'question':item['question'],'trace':trace,'source_record_path':str(paths[qid]),'source_record_sha256':sha(paths[qid]),'runtime_gold_access':False})
        v2=plan_candidates(item['question'],trace,20);raw=recover_candidate_plans(item['question'],trace,80)
        row={**item,'trace':trace,'v2':v2,'v4raw':raw,'union':merge_v2_v4_candidates(v2,raw),'context':'HISTORICAL_NATURAL_GRAPH_OBSERVABLE'}
        pred=add_source(improve(predict_row(row,{'FULL':model})));atomic_json(checkpoint,pred);preds.append(pred)
        if (i+1)%10==0:print('predicted',i+1,flush=True)
    predpath=OUT/'fluent_predictions.jsonl';atomic_text(predpath,''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in preds))
    atomic_json(OUT/'fluent_prediction_freeze.json',{'status':'FROZEN_BEFORE_GOLD_EVALUATION','sha256':sha(predpath),'model_sha256':sha(V5/'selector_model_FULL.json'),'source_finalist_freeze_sha256':sha(PRIOR/'source_finalist_algorithm_freeze.json'),'runtime_gold_access':False})
    catalog=defaultdict(list)
    for r in preds:
        for p in r['augmented']['candidate_plans']:
            for b in p['branches']:
                for e in b['edges']:catalog[e['predicate']].append(e['object'])
    prefix=json.loads(PROMPT.read_text())['fixed_messages'];materials=[];requests=[];quality=[];eligibility=[]
    for r in preds:
        catalog=defaultdict(list)
        for candidate in r['augmented']['candidate_plans']:
            for branch in candidate['branches']:
                for edge in branch['edges']:catalog[edge['predicate']].append(edge['object'])
        p=r['decisions']['SOURCE_BOUNDARY']['selected'];bundle=render(r['qid'],r['question'],p,catalog,r['trace']);target=bundle['target'] if bundle else ''
        reason='MATERIAL_READY' if bundle else 'NO_LEGAL_SUPPORTED_MATERIAL';clean=r['trace']['docs'][:5]
        quality.append({'qid':r['qid'],'question':r['question'],'target':target,'status':reason,'metadata':bundle['metadata'] if bundle else {},'selected_plan':p})
        eligibility.append({'qid':r['qid'],'question':r['question'],'operation':(p or {}).get('operation',{}).get('kind','NONE'),'material_constructed':bool(bundle),'reason':reason,'target':target,'runtime_gold_access':False})
        for c in CONDITIONS:
            docs=clean if c=='C0' or not bundle else clean[:4]+[bundle['title']+'\n'+bundle['bodies'][c]]
            mm=messages(prefix,r['question'],docs)
            requests.append({'qid':r['qid'],'question':r['question'],'operation':(p or {}).get('operation',{}).get('kind','NONE'),'condition':c,'target':target,'material_ready':bool(bundle),'docs':docs,'messages':mm,'request_hash':request_hash(mm),'material_rank':5 if bundle and c!='C0' else None,'clean_doc_ids':r['trace']['doc_ids'][:4],'runtime_gold_access':False})
            if c!='C0' and bundle:
                body=bundle['bodies'][c];passage=bundle['title']+'\n'+body
                materials.append({'qid':r['qid'],'question':r['question'],'retriever':'Graph','condition':c,'target':target,'title':bundle['title'],'text':body,'passage':passage,'document_id':document_id(passage),'material_tokens':len(ENC.encode(passage)),'algorithm':VERSION,'runtime_gold_access':False})
    for name,rows in [('fluent_material_audit.jsonl',quality)]:atomic_text(OUT/name,''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
    atomic_text(fixed/'requests.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in requests))
    atomic_text(dest/'dccer_300_materials.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in materials))
    write_csv(dest/'dccer_300_eligibility.csv',eligibility)
    manifest={'qids':[r['qid'] for r in chosen],'questions':[{'qid':r['qid'],'question':r['question']} for r in chosen],'count':120,'conditions':list(CONDITIONS),'dataset':'2wiki','split':chosen[0]['split'],'role':frozen['role'],'legacy_filename_adapter_actual_n':120}
    atomic_json(dest/'historical300_manifest.json',manifest)
    freeze={'status':'FROZEN_BEFORE_OPENIE_EMBEDDING_READER','algorithm':VERSION,'n':120,'expected_reader_instances':480,'conditions':list(CONDITIONS),'eligible_qids':sum(bool(r['material_constructed']) for r in eligibility),'material_documents':len(materials),'materials_sha256':sha(dest/'dccer_300_materials.jsonl'),'cohort_sha256':sha(sample),'model':'gpt-4o-mini','model_actual':'gpt-4o-mini-2024-07-18','top_k':5,'document_budget':1,'temperature':0,'max_completion_tokens':8192,'fixed_requests_sha256':sha(fixed/'requests.jsonl'),'runtime_gold_access':False,'historical_cow_not_native_full_update_equivalent':True}
    atomic_json(dest/'dccer_algorithm_freeze.json',freeze);atomic_json(fixed/'protocol.json',freeze)
    sources=[str(PRIOR/name) for name in ['graph_v5','graph_best','graph_source','mechanism_v5','mechanism_best','mechanism_fluent']]+[str(fixed),str(dest)]
    for run in [fixed,dest]:atomic_json(run/'reuse_sources.json',[p for p in sources if p!=str(run)])
    atomic_json(OUT/'fluent_protocol_freeze.json',{**freeze,'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in Path(__file__).parent.glob('fluent_*.py')},'natural_graph_same_qid_target_as_fixed_exposure':True,'alternative_catalog_scope':'OWN_QUERY_OBSERVABLE_TRACE_CANDIDATES_ONLY','length_control':'PREDECLARED_NEUTRAL_CONTENT_PLUS_LENGTH_NOT_PURE_TOKEN_CAUSAL_ESTIMATE','shared_coordination_root':str(PRIOR),'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
    print(json.dumps(freeze,ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':prepare()
