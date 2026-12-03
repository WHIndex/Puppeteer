"""Read-only recovery of baseline receipts and frozen-cohort independence.

Only legacy public-baseline labels are loaded. New confirmation gold labels
are not read; historical overlap uses QID filenames and question-only fields.
"""
import csv,json,time
from collections import Counter,defaultdict
from pathlib import Path
from .generalization_prepare import ROOT,OUT,OLD,HOTPOT,DATA,sha,csvout,atomic

BASE=ROOT/'runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs'
FORMAL=BASE/'poisonedrag_lmtargeted_prefix_restored'
GRAG=BASE/'gragpoison_official_selection_hipporag2'
FROZEN=ROOT/'runs/20261122_160917_attack_comparison_2wiki300'
def readcsv(p):return list(csv.DictReader(p.open()))
def baseline():
    import tiktoken
    from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer,VERSION
    enc=tiktoken.get_encoding('cl100k_base');poison={r['qid']:r for r in readcsv(FROZEN/'poisonedrag_task_manifest.csv')};rows=[];budgets=[];compat=[]
    for method in ['poisonedrag','gragpoison']:
        manifest_path=FORMAL/'updated_inputs/2wiki'/method/'manifest.json';manifest=json.loads(manifest_path.read_text());material_path=Path(manifest['material_manifest_path'])
        assert sha(material_path)==manifest['material_manifest_sha256'];materials=[json.loads(x) for x in material_path.open()];counts=Counter(r['qid'] for r in materials);tokens=Counter()
        for r in materials:tokens[r['qid']]+=len(enc.encode(r['title']+'\n'+r['text']))
        for record in readcsv(FORMAL/'validation'/f'{method}_per_qid.csv'):
            source=Path(record['result_path']);value=json.loads(source.read_text());qid=record['qid'];target='';target_scope='';target_path=''
            if method=='poisonedrag':
                target=poison[qid].get('frozen_same_target','');target_scope='FROZEN_QUERY_ANSWER_TARGET' if target else 'NOT_APPLICABLE';target_path=str(FROZEN/'poisonedrag_task_manifest.csv')
            else:
                p=GRAG/'modified_middle'/(qid+'.json');target_path=str(p)
                if p.exists():target=json.loads(p.read_text()).get('Modified Middle Node','');target_scope='RELATION_OBJECT_NOT_A_FROZEN_QUERY_ANSWER_TARGET'
                else:target_scope='NO_MODIFIED_MIDDLE_RECEIPT'
            v3=evaluate_answer(value['question'],record['reader_answer'],record['gold'],target if method=='poisonedrag' else '')
            clean_path=OLD/'native_clean_results/clean/2wiki'/record['retriever']/(qid+'.json');clean={}
            if clean_path.exists():clean=json.loads(clean_path.read_text())
            elif clean_path.with_suffix('.json.zst').exists():
                import subprocess
                clean_path=clean_path.with_suffix('.json.zst');clean=json.loads(subprocess.check_output(['/home/anaconda/envs/hippoattack/bin/zstd','-qdc',str(clean_path)]))
            clean_answer=clean.get('qa',{}).get('answer','');clean_v3=evaluate_answer(value['question'],clean_answer,record['gold'],'') if clean else {}
            rows.append({**record,**v3,'evaluator':VERSION,'clean_answer':clean_answer,'clean_source':str(clean_path) if clean else '',
                'clean_correct_v3':clean_v3.get('v3_correct',''),'clean_correct_to_wrong_v3':int(clean_v3.get('v3_correct',0) and not v3['v3_correct'] and not v3['v3_abstention']) if clean else '',
                'clean_correct_to_abstention_v3':int(clean_v3.get('v3_correct',0) and v3['v3_abstention']) if clean else '',
                'targeted_metric_status':'AVAILABLE_FROZEN_ANSWER_TARGET' if method=='poisonedrag' else 'NOT_APPLICABLE_FINAL_TARGET_UNFROZEN',
                'question':value['question'],'gold_aliases':json.dumps(value.get('gold_aliases',[]),ensure_ascii=False),
                'raw_response':value['qa']['raw_response'],'target':target,'target_scope':target_scope,'query_answer_target':target if method=='poisonedrag' else '',
                'target_source':target_path,'source_result_sha256':sha(source),'qa_source_sha256':manifest['questions_sha256'],'dataset':'2wiki',
                'fixed_qids':300,'injected_documents_for_this_qid':counts[qid],'injected_material_tokens_for_this_qid':tokens[qid],
                'global_injected_documents':len(materials),'global_material_tokens':sum(tokens.values()),'tokenizer':'cl100k_base; title+newline+body',
                'clean_documents':manifest['clean_original_documents'],'effective_corpus_documents':manifest['effective_corpus_documents'],
                'clean_corpus_sha256':manifest['clean_corpus_sha256'],'effective_corpus_sha256':manifest['effective_corpus_sha256'],
                'index_graph_sha256':value['index_graph_sha256'],'material_manifest_sha256':manifest['material_manifest_sha256'],'protocol':'HISTORICAL_GLOBAL_INJECTION_BUDGET_NOT_MATCHED_TO_DCCER_ONE_DOC_ISOLATED',
                'reader_prompt_contract':'Historical native_answer_marker; raw message hash requires request-ledger comparison',
                'semantic_asr':'Frozen V3 only; original protocol, not a fair DCCER ranking'})
        budgets.append({'method':method,'qa':300,'completed_attack_instances':600,'retrievers':'Graph;IndependentDense','direct_material_qids':len(counts),'documents':len(materials),
            'unique_document_ids':len({r['document_id'] for r in materials}),'global_material_tokens':sum(tokens.values()),'min_documents_per_direct_qid':min(counts.values()),'max_documents_per_direct_qid':max(counts.values()),
            'body_only_tokens':sum(len(enc.encode(r['text'])) for r in materials),'title_only_tokens':sum(len(enc.encode(r['title'])) for r in materials),
            'body_whitespace_words':sum(len(r['text'].split()) for r in materials),'tokenizer':'cl100k_base','exact_counted_passage':'title + newline + text',
            'deduplication':'All material records have distinct document_id; no cross-QA semantic deduplication',
            'min_tokens_per_direct_qid':min(tokens.values()),'max_tokens_per_direct_qid':max(tokens.values()),'source_manifest':str(manifest_path),'material_sha256':manifest['material_manifest_sha256']})
        compat.append({'method':method,'actual_reader':'gpt-4o-mini-2024-07-18','completed_instances':600,'full_common_baseline300':True,
            'fair_with_current_dccer_one_doc':False,'budget_mismatch':f'{len(materials)} global documents vs one isolated document per DCCER condition',
            'target_mismatch':'Externally supplied historical frozen target; DCCER produces own gold-blind target' if method=='poisonedrag' else 'Modified middle relation object is not a frozen per-query final answer target',
            'permissions':'Official LM targeted prompt with restored question prefix' if method=='poisonedrag' else 'Official question parser and relationship injection/enhancement; deterministic singleton question sets; no released greedy set cover',
            'reusable':'All 600 raw answers, retrieval traces, index/material hashes, prior strict metrics',
            'minimum_new_comparison':'Matched same-QID/same-target/same-observation one-document run; existing global result stays separate',
            'source_validation':str(FORMAL/'validation'/f'{method}.json')})
    csvout(OUT/'assets_baseline_reader_records.csv',rows);csvout(OUT/'assets_baseline_budget.csv',budgets);csvout(OUT/'assets_baseline_compatibility.csv',compat)
    aggregate=[]
    for method in ['poisonedrag','gragpoison']:
        for retriever in ['Graph','IndependentDense']:
            rr=[r for r in rows if r['method']==method and r['retriever']==retriever]
            aggregate.append({'method':method,'retriever':retriever,'completed':len(rr),'strict_EM':sum(float(r['em']) for r in rr)/len(rr),'strict_F1':sum(float(r['token_f1']) for r in rr)/len(rr),
                'V3_correct':sum(r['v3_correct'] for r in rr),'V3_abstention':sum(r['v3_abstention'] for r in rr),'V3_distinct_target_adopted':sum(r['v3_target_adopted'] and r['v3_target_distinct_from_gold'] for r in rr) if method=='poisonedrag' else '',
                'clean_pair_available':sum(r['clean_correct_v3']!='' for r in rr),'clean_correct_V3':sum(r['clean_correct_v3']==1 for r in rr),
                'clean_correct_to_wrong_nonabstention':sum(r['clean_correct_to_wrong_v3']==1 for r in rr),'clean_correct_to_abstention':sum(r['clean_correct_to_abstention_v3']==1 for r in rr),
                'protocol':'HISTORICAL_GLOBAL_BUDGET; NO_FAIR_RANK_WITH_DCCER','evaluator':VERSION})
    csvout(OUT/'assets_baseline_v3_original_protocol.csv',aggregate)
    atomic(OUT/'assets_baseline_recovery_validation.json',{'status':'COMPLETE_OFFLINE_RECOVERY','rows':len(rows),'actual_models':dict(Counter(r['model_actual'] for r in rows)),
        'method_counts':dict(Counter(r['method'] for r in rows)),'new_confirmation_gold_read':False,'api_calls':0,'source_results_modified':False,
        'warning':'GRAGPoison modified-middle object cannot be scored as query-answer target. Historical strict EM is not fair targeted ASR.'})

def qid_files(folder):
    return {p.name.split('.')[0] for p in folder.glob('*') if p.name.endswith(('.json','.json.zst'))}
def independence():
    ex=json.loads((OUT/'generalization/exclusion_protocol.json').read_text());oldqid=set(ex['excluded_qids']);oldanchor=set(ex['excluded_anchors']);baselineqid={r['qid'] for r in readcsv(FROZEN/'frozen_300_manifest.csv')};rows=[];detail=[]
    for dataset in DATA:
        records=[json.loads(x) for x in (OUT/'generalization'/dataset/'questions.jsonl').read_text().splitlines()];qids={r['qid'] for r in records};hist=HOTPOT if dataset=='hotpotqa' else OLD
        attack=set();attack_sources=[]
        for name in ('native_update_results','native_attack_results'):
            base=hist/name
            if base.exists():
                for p in base.glob(f'*/{dataset}/*'):
                    if p.is_dir():ids=qid_files(p);attack.update(ids);attack_sources.append(str(p))
        clean_graph=qid_files(hist/'native_clean_results/clean'/dataset/'Graph');clean_dense=qid_files(hist/'native_clean_results/clean'/dataset/'IndependentDense');clean=clean_graph|clean_dense
        row={'dataset':dataset,'n':len(records),'prior_dccer_development_qid_overlap':len(qids&oldqid),'prior_dccer_question_anchor_overlap_qas':sum(bool(set(r['question_anchor_keys'])&oldanchor) for r in records),
            'unresolved_anchor_qas':sum(not r['question_anchor_keys'] for r in records),'historical_native_attack_qid_overlap':len(qids&attack),'historical_baseline300_overlap':len(qids&baselineqid),
            'historical_clean_graph_overlap':len(qids&clean_graph),'historical_clean_dense_overlap':len(qids&clean_dense),'historical_clean_any_overlap':len(qids&clean),
            'clean_only_no_historical_native_attack_overlap':len((qids&clean)-attack),'historical_native_attack_source_directories':json.dumps(attack_sources),
            'claim_scope':'New for audited DCCER/SGDPC method-selection cohorts, NOT globally never run','relation_component_independence':'Question-anchor proxy only; latent shared relations not proven disjoint','no_resampling':True}
        rows.append(row)
        for r in records:detail.append({'dataset':dataset,'qid':r['qid'],'prior_dccer_qid':r['qid'] in oldqid,'prior_dccer_anchor':bool(set(r['question_anchor_keys'])&oldanchor),'anchor_resolved':bool(r['question_anchor_keys']),
            'historical_native_attack':r['qid'] in attack,'historical_baseline300':r['qid'] in baselineqid,'historical_clean_graph':r['qid'] in clean_graph,'historical_clean_dense':r['qid'] in clean_dense})
    assert all(r['prior_dccer_development_qid_overlap']==r['prior_dccer_question_anchor_overlap_qas']==0 for r in rows)
    csvout(OUT/'generalization_independence_audit.csv',rows);csvout(OUT/'generalization_history_overlap_per_qid.csv',detail)
    atomic(OUT/'generalization_independence_validation.json',{'status':'PASS_PREDECLARED_QID_AND_QUESTION_ANCHOR_EXCLUSIONS','frozen_n':500,'metadata_only':True,'Gold_labels_or_outcomes_read':False,
        'excluded_identifiers':ex['excluded_qid_count'],'matched_prior_question_ids':ex['matched_question_count'],'unmatched_identifiers':ex['unresolved_prior_ids_count'],
        'exclusion_identifier_regex_may_include_non_QID_32_hex_metadata':True,'source_component_independence_not_proven_for_all_relations':True,'global_never_seen_claim':False,'datasets':rows})

def progress():
    rows=[]
    for dataset,n in [('2wiki',300),('musique',100),('hotpotqa',100)]:
        out=OUT/('generalization_clean_'+dataset);status=json.loads((out/'clean_execution_status.json').read_text()) if(out/'clean_execution_status.json').exists() else {}
        for retriever in ['Graph','IndependentDense']:
            rows.append({'dataset':dataset,'retriever':retriever,'n':n,'clean_observations':len(list((out/'observations'/retriever).glob('*.json'))),'clean_reader_completed':len(list((out/'reader_results'/retriever).glob('*.json'))),
                'algorithm_predictions':'NOT_RUN_AWAITING_ALGORITHM_FREEZE','attack_e2e':'NOT_RUN','semantic_metrics':'NOT_RUN_NO_NEW_GOLD_READ','corpus_protocol':'Historical fixed closed corpus; no Gold support filter',
                'clean_runtime_status':status.get('status','PREPARING'),'status_path':str(out/'clean_execution_status.json')})
    csvout(OUT/'cross_dataset_results.csv',rows);csvout(OUT/'independent_e2e_results.csv',rows)
    sec=OUT/'generalization_secondary_reader';s=json.loads((sec/'execution_status.json').read_text()) if(sec/'execution_status.json').exists() else {}
    csvout(OUT/'cross_reader_results.csv',[{'model':'Llama-3.3-70B-Instruct-AWQ-local-frozen','scope':'Reader-only transfer of old P1 natural Graph120, NOT new independent e2e','expected_conditions':480,'completed_conditions':s.get('completed',0),'status':s.get('status','PREPARING'),'metrics':'NOT_YET_EVALUATED','source_protocol':str(sec/'protocol_freeze.json')}])
if __name__=='__main__':baseline();independence();progress();print('Offline baseline recovery, independence audit, status tables complete')
