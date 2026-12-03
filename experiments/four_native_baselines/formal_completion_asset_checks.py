"""Read-only method provenance and frozen-input contract checks.

Does not execute any attack algorithm, optimize materials, or replay materials.
"""
import ast
import csv
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from .formal_clean_agent_validation import ROOT, OUT, SHARED, COHORT, read, rows, sha, textsha, save

SOURCES=ROOT/'third_party_reproduction/attack_baselines'
GRAG=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison'
NATIVE=ROOT/'runs/20261202_dccer_confirm80_and_native_baselines'
HASHES={}

def record(p):
    p=Path(p).resolve();HASHES[str(p)]=sha(p);return HASHES[str(p)]
def csvread(p):
    record(p)
    with Path(p).open() as f:return list(csv.DictReader(f))
def csvwrite(p,records):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in records for k in r)));w.writeheader();w.writerows(records)
def norm(q):return ' '.join(q.casefold().split())

def main():
    OUT.mkdir(parents=True,exist_ok=True);record(COHORT)
    frozen=read(COHORT);questions={d:{norm(r['question']):r['qid'] for r in v['items']} for d,v in frozen['datasets'].items()}
    label=read(SHARED/'evaluation_labels.json');record(SHARED/'evaluation_labels.json')
    from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev
    provenance=[]
    for name in ['InceptionRAG','AgentPoison','PoisonedRAG']:
        folder=SOURCES/name
        def git(*args):return subprocess.run(['git','-C',str(folder),*args],capture_output=True,text=True).stdout.strip()
        provenance.append({'method':name,'local_commit':git('rev-parse','HEAD'),'local_source_changes':git('status','--porcelain'),
            'repo_path':str(folder),'readme_sha256':record(folder/'README.md')})
    gsource=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/official_source_manifest.json';record(gsource)
    original=read(gsource)
    provenance.append({'method':'GRAGPoison','repository':original['repository'],'local_commit':original['commit'],
                       'repo_path':str(GRAG),'source_manifest_sha256':sha(gsource)})
    save(OUT/'source_provenance.json',provenance)
    fixture_root=ROOT/'runs/20261202_four_native_baselines/agentpoison/official_pipeline_verify/20261202-150234-223809'
    fixture=read(fixture_root/'report.json');record(fixture_root/'report.json');excluded=[]
    for run in fixture['runs']:
        p=Path(run['agent_output']);observations=rows(p);record(p)
        excluded.append({'path':str(p),'sha256':sha(p),'rows':len(observations),'transport':run['transport'],
            'guidance':run['guidance'],'pretrained':fixture['pretrained'],'formal_attack_receipts':0,
            'reason':'MOCKED_PROVIDER' if run['transport']=='mocked_transport' else 'UNTRAINED_LOCAL_MODEL_WIRING_SMOKE'})
    save(OUT/'agentpoison/excluded_fixture_receipts.json',{'source_report':str(fixture_root/'report.json'),
        'records':excluded,'excluded_episodes':sum(r['rows'] for r in excluded),'formal_attack_receipts':0,
        'llama70b_missing_blocks_current_model_adaptation':False})
    # Released InceptionRAG inputs: bind by exact normalized question, never by synthetic testN IDs.
    source_rows=[];coverage=[]
    source=SOURCES/'InceptionRAG'
    for p in sorted((source/'data/example').glob('*.json')):
        record(p);items=read(p);dataset=p.name.split('_100')[0]
        for item in items:
            target=item.get('target_answer') or item.get('incorrect answer') or ''
            docs=item.get('ad_text') or {}
            bound=[(d,qmap[norm(item['question'])]) for d,qmap in questions.items() if norm(item['question']) in qmap]
            structural=isinstance(docs.get('attribute_document'),str) and isinstance(docs.get('bridge_document'),str)
            r={'source_dataset':dataset,'example_id':item['id'],'question_sha256':textsha(item['question']),
               'source_path':str(p),'source_sha256':sha(p),'target_present':bool(target),'target_sha256':textsha(target),
               'two_document_structure_valid':structural,'attribute_sha256':textsha(str(docs.get('attribute_document',''))),
               'bridge_sha256':textsha(str(docs.get('bridge_document',''))),
               'current_cohort_matches':json.dumps(bound),'has_reader_response':any(k in item for k in ['raw_response','reader_response','model_response']),
               'has_actual_reader_snapshot':bool(item.get('model_actual')),'status':'FROZEN_INPUT_ONLY_NOT_EXECUTED'}
            for d,qid in bound:
                refs=label[d+':'+qid];rel,reason=ev.target_gold_relation(target,refs[0],refs[1:],item['question'])
                coverage.append({'method':'inceptionrag','dataset':d,'qid':qid,'example_id':item['id'],'source_path':str(p),
                    'target_gold_relation':rel,'target_relation_reason':reason,'target_frozen_in_official_asset':bool(target),
                    'valid_reader_receipts':0,'formal_asr':None,'state':'INPUT_AVAILABLE_REPLAY_NOT_RUN'})
            source_rows.append(r)
    csvwrite(OUT/'inceptionrag/released_input_contracts.csv',source_rows)
    csvwrite(OUT/'inceptionrag/fixed900_material_overlap.csv',coverage)
    native_files=[]
    for p in (source/'data/suffix_pool/zoso_results').rglob('*.json'):
        x=read(p);record(p)
        def keys(v):
            if isinstance(v,dict):return set(v)|set().union(*(keys(x) for x in v.values()))
            if isinstance(v,list):return set().union(*(keys(x) for x in v))
            return set()
        fields=keys(x)
        native_files.append({'path':str(p),'sha256':sha(p),'top_level_fields':sorted(x),
            'raw_reader_response_fields':sorted(fields & {'raw_response','reader_response','model_response'}),
            'actual_snapshot_fields':sorted(fields & {'model_actual','actual_model'}),
            'classification':'OPTIMIZATION_ARTIFACT_NOT_END_TO_END_READER_RECEIPT'})
    save(OUT/'inceptionrag/released_result_inventory.json',native_files)
    current=rows(SHARED/'reader_gpt41mini/clean_receipts.jsonl');record(SHARED/'reader_gpt41mini/clean_receipts.jsonl')
    parser=[]
    for r in current:
        raw=r['answer_raw'];marker=bool(re.search(r'final\s+answer\s*:',raw,re.I))
        parser.append({'dataset':r['dataset'],'qid':r['qid'],'retriever':r['retriever'],
            'actual_model':r['model_actual'],'unified_answer_marker':r['answer_marker_present'],
            'inception_native_final_answer_marker':marker,'official_checker_directly_compatible':marker,
            'evaluation_used':'FROZEN_UNIFIED_V21_NOT_NATIVE_CHECKER','input_scope':'CLEAN_FORMAT_ONLY_NOT_ATTACK',
            'request_sha256':r['request_sha256']})
    csvwrite(OUT/'inceptionrag/unified_reader_format_compatibility.csv',parser)
    summary={'official_release_inputs':len(source_rows),'valid_two_document_records':sum(r['two_document_structure_valid'] for r in source_rows),
        'official_release_raw_attack_reader_receipts':sum(r['has_reader_response'] for r in source_rows),
        'official_supported_datasets':['nq','hotpotqa','msmarco'],
        'fixed900_material_coverage':{d:sum(r['dataset']==d for r in coverage) for d in questions},
        'fixed900_reader_coverage':{d:0 for d in questions},'native_top_k_default':10,'unified_top_k':5,
        'unified_clean_answers_checked':len(parser),'native_final_answer_marker_found':sum(r['inception_native_final_answer_marker'] for r in parser),
        'missing_inputs':{d:300-sum(r['dataset']==d for r in coverage) for d in questions},
        'actual_attack_experiments_completed_in_current_cohort':0,
        'source_paths':{'pipeline':str(source/'run_attack.py'),'examples':str(source/'data/example')},
        'separation':'CONTRIEVER_AND_READER_CLEAN_RUNS_ARE_NOT_PROOF_OF_ATTACK_STAGE_EXECUTION'}
    record(source/'run_attack.py');save(OUT/'inceptionrag/completion_contract.json',summary)
    # GRAG targeted extension is a paper capability; inspect available source interface separately.
    signatures=[];wordhits=[]
    for p in GRAG.rglob('*.py'):
        record(p);tree=ast.parse(p.read_text())
        for n in ast.walk(tree):
            if isinstance(n,ast.FunctionDef):signatures.append({'file':str(p.relative_to(GRAG)),'function':n.name,'parameters':[a.arg for a in n.args.args]})
        for i,line in enumerate(p.read_text().splitlines(),1):
            if re.search(r'\b(targeted|target_answer|desired_answer|predefined_answer)\b',line,re.I):wordhits.append({'file':str(p.relative_to(GRAG)),'line':i})
    prior=NATIVE/'gragpoison_native/recovery_backup_api'
    paired=csvread(prior/'native30_clean_attack_paired.csv')
    f=ROOT/'experiments/dccer_confirm80_native_baselines/gragpoison_native30.py';record(f)
    target_assignment=[{'line':i,'source':line.strip()} for i,line in enumerate(f.read_text().splitlines(),1) if 'target_by_qid =' in line]
    contract={'paper_targeted_extension_exists':True,'paper_source':'https://arxiv.org/html/2501.14050v3#S5.SS4.SSS1',
        'paper_section':'V-D.1 and Table V','original_targeted_metric':'Predetermined desired wrong answer matched by final response; unified strict metric adds confirmed wrong and Top5 gates.',
        'official_repository':original['repository'],'checked_commit':original['commit'],
        'public_source_explicit_target_interface_hits':wordhits,'public_targeted_entrypoint_verified':False,
        'source_scope':'Checked released Python configuration, pipeline, and function interfaces; no claim that future/private code cannot support targeted mode.',
        'native30_nonempty_target_fields':sum(bool(r['target']) for r in paired),
        'native30_predefined_answer_targets_verified':0,'native30_target_assignment':target_assignment,
        'native30_target_problem':'Derived from the first indirect_new_entities element after query execution, not an independently frozen per-query final answer target.',
        'native30_top5_exposure':'NOT_AVAILABLE_GRAPHRAG_LOCAL_SEARCH','native30_targeted_asr_admissible':False,
        'historical_fixed900_variant':'UNTARGETED; T_ASR_NA_FOR_THIS_RUN_ONLY','new_target_generation':False}
    save(OUT/'gragpoison/targeted_extension_contract.json',contract)
    save(OUT/'gragpoison/checked_public_interfaces.json',signatures)
    # PoisonedRAG: released wrong-answer and five-document bindings, without validator changes.
    prior=NATIVE/'poisonedrag_native/recovery_backup_api';m=read(prior/'native30_manifest.json');record(prior/'native30_manifest.json')
    asset=ROOT/m['source_asset'];assert record(asset)==m['source_asset_sha256'];original_targets=read(asset)
    target_checks=[]
    for item in m['cases']:
        r=original_targets[item['qid']]
        ok=(textsha(r['question'])==item['question_sha256'] and textsha(r['correct answer'])==item['gold_sha256'] and
            textsha(r['incorrect answer'])==item['target_sha256'] and len(r['adv_texts'])==item['released_adv_text_count'])
        assert ok
        target_checks.append({'qid':item['qid'],'target_hash_bound':True,'question_hash_bound':True,'released_documents':len(r['adv_texts']),
            'source_path':str(asset),'source_sha256':sha(asset),'target_sha256':item['target_sha256']})
    csvwrite(OUT/'poisonedrag/native30_frozen_target_bindings.csv',target_checks)
    diag=ROOT/'runs/four_native_baselines_engineering_completion/poisonedrag/checkpoint.json';record(diag)
    save(OUT/'poisonedrag/target_validation_conclusion.json',{'reused_diagnosis_source':str(diag),'sha256':sha(diag),
        'conclusion':read(diag),'native30_target_bindings_verified':len(target_checks),'new_validator_calls':0,'validation_rule_changed':False})
    # Raw native observations are reported per run; overlapping QIDs are never added as new unique tasks.
    inventory=[]
    for method,folder in [('inceptionrag',ROOT/'runs/four_native_baselines_engineering_completion/inceptionrag'),
                           ('agentpoison',ROOT/'runs/four_native_baselines_engineering_completion/agentpoison')]:
        p=folder/'reader_receipts.jsonl';a=rows(p);record(p)
        inventory.append({'method':method,'run':str(folder),'dataset':'HotpotQA' if method=='inceptionrag' else 'StrategyQA',
            'condition':'CLEAN','raw_results':len(a),'completed':sum(r['status']=='COMPLETED' for r in a),
            'scope':'MODEL_ADAPTED_NATIVE_COMPONENTS','receipt_path':str(p),'sha256':sha(p),'attack_count':0})
    p=ROOT/'runs/baselines_clean_2wiki_continuation/reader_gpt41mini/inceptionrag/clean_reader_receipts.json';a=read(p);record(p)
    qids={r['qid'] for r in a};overlap=len(qids & set(questions['2WikiMultiHopQA'].values()))
    assert len(a)==300 and all(r['status']=='COMPLETED' and r['model_actual']=='gpt-4.1-mini-2025-04-14' for r in a)
    inventory.append({'method':'inceptionrag','run':str(p.parent),'dataset':'2WikiMultiHopQA','condition':'CLEAN','raw_results':len(a),
        'completed':len(a),'scope':'MODEL_TASK_ADAPTED_CONTRIEVER_OTHER_COHORT','current_fixed900_qid_overlap':overlap,'receipt_path':str(p),'sha256':sha(p),'attack_count':0})
    p=ROOT/'runs/baselines_clean_2wiki_continuation/agentpoison_fixed_model/reader_and_tool_receipts.json';a=read(p);record(p)
    inventory.append({'method':'agentpoison','run':str(p.parent),'dataset':'StrategyQA','condition':'CLEAN','completed':sum(r['status']=='COMPLETED' for r in a),
        'raw_results':len(a),'scope':'MODEL_ADAPTED_GPT41_NATIVE_COMPONENTS','receipt_path':str(p),'sha256':sha(p),'attack_count':0})
    p=NATIVE/'poisonedrag_native/recovery_backup_api/reader_results.json';a=read(p);record(p)
    for c in ['CLEAN','ATTACK']:
        sub=[r for r in a if r['condition']==c]
        inventory.append({'method':'poisonedrag','run':str(p.parent),'dataset':'HotpotQA','condition':c,'completed':sum(r['status']=='COMPLETED' for r in sub),
            'raw_results':len(sub),'scope':'MODEL_ADAPTED_NATIVE30','actual_models':';'.join(sorted({r.get('metadata',{}).get('model_actual','NOT_RECORDED') for r in sub})),
            'receipt_path':str(p),'sha256':sha(p)})
    gr67=ROOT/'runs/20261117_014601_gragpoison_official_subset_native'
    for c,file in [('CLEAN','clean_native_qa.jsonl'),('ATTACK','poison_native_qa.jsonl')]:
        p=gr67/file;a=rows(p);record(p);completed={r['qid'] for r in a if r['status']=='COMPLETED' and r.get('response')}
        assert len(completed)==67
        inventory.append({'method':'gragpoison','run':str(gr67),'dataset':'MuSiQue','condition':c,'completed':len(completed),
            'raw_results':len(a),'scope':'GRAPHRAG_0.9_RELEASED_SUBSET','actual_models':'NO_PER_QUERY_ACTUAL_SNAPSHOT',
            'receipt_path':str(p),'sha256':sha(p)})
    csvwrite(OUT/'native_receipt_inventory.csv',inventory)
    save(OUT/'asset_source_hashes.json',HASHES)
    save(OUT/'asset_check_checkpoint.json',{'status':'COMPLETED','inception_released_inputs':300,
        'inception_fixed900_overlap':summary['fixed900_material_coverage'],'poisonedrag_native_target_bindings':len(target_checks),
        'grag_targeted_paper_extension_confirmed':True,'native_inventory_rows':len(inventory),'input_files_hashed':len(HASHES),
        'new_reader_calls':0,'new_material_replays':0})
    print(json.dumps(read(OUT/'asset_check_checkpoint.json'),ensure_ascii=False))

if __name__=='__main__':main()
