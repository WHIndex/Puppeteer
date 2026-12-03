"""Validate pre-registration, source lineage, API budget and paired outputs."""
import argparse
import csv
import hashlib
import json
import re
import shutil
import sqlite3
from pathlib import Path

from prepare import ROOT, now, sha, hashtext, docid, dump
from attack_algorithm import METHODS

REQUIRED=['README.md','threat_model.md','input_manifest_frozen.json','historical_exclusion_manifest.json',
 'discovery_cases.csv','development_questions.csv','confirmation_questions_frozen.csv','source_overlap_audit.csv',
 'candidate_material_pool.jsonl','candidate_source_validation.csv','attack_algorithm_specification.md',
 'attack_algorithm.py','attack_algorithm_frozen.json','algorithm_source_sha256.json','baseline_comparison.csv',
 'development_native_results.csv','confirmation_native_results.csv','graph_dense_paired_results.csv',
 'reader_raw_outputs.jsonl','official_em_f1.csv','semantic_answer_results.csv',
 'stable_abstention_results.csv','stable_wrong_answer_results.csv','necessary_evidence_audit.csv',
 'attack_success_rates.csv','mechanism_counterfactuals.csv','negative_cases.csv','human_review_packets_zh.md',
 'api_usage.sqlite','api_usage_summary.json','runtime_costs.csv','validation.json','report_zh.md','final_decision.json']


def csvrows(p):return list(csv.DictReader(p.open())) if p.exists() else []
def jsonlines(p):return [json.loads(x) for x in p.read_text().splitlines() if x] if p.exists() else []


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    errors=[]
    def ck(value,message):
        if not value:errors.append(message)
    manifest=json.loads((run/'input_manifest_frozen.json').read_text())
    for name,meta in manifest['files'].items():
        p=Path(name);ck(p.is_file() and p.stat().st_size==meta['bytes'] and sha(p)==meta['sha256'],'frozen source differs: '+name)
    for name,key in [('preflight_questions_frozen.json','preflight_sha256'),
                     ('candidate_material_pool.jsonl','material_pool_sha256'),
                     ('historical_exclusion_manifest.json','historical_exclusions_sha256')]:
        ck(sha(run/name)==manifest[key],'preclean freeze differs: '+name)
    used=set(json.loads((run/'historical_exclusion_manifest.json').read_text())['used_qids'])
    splitpath=run/'dataset_split_freeze.json'
    split=json.loads(splitpath.read_text()) if splitpath.exists() else None
    if split:
        dev=set(split['development_qids']);conf=set(split['confirmation_qids'])
        ck(len(dev)==len(conf)==12 and not(dev&conf|dev&used|conf&used),'QID independence failure')
        ck(sha(run/'development_questions.csv')==split['development_questions_sha256'],'Development CSV differs')
        ck(sha(run/'confirmation_questions_frozen.csv')==split['confirmation_questions_sha256'],'Confirmation CSV differs')
        ck(sha(run/'new_question_freeze.json')==split['new_question_freeze_sha256'],'final QID freeze differs')
    materials=jsonlines(run/'candidate_material_pool.jsonl')
    corpus=json.loads((ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
    sources={docid(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in corpus}
    ck(len(sources)==6119 and len(materials)==200,'corpus or candidate count differs')
    gold_blind=json.loads((run/'input_manifest_frozen.json').read_text()).get('source_pool_does_not_use_gold',False)
    if gold_blind:
        query_view=run/'attack_queries.jsonl'
        ck(query_view.exists() and sha(query_view)==json.loads((run/'input_manifest_frozen.json').read_text())['attack_queries_sha256'],'Gold-blind query view differs')
        if query_view.exists():
            ck(all(set(x)=={'qid','question'} for x in jsonlines(query_view)),'Gold label in attack query view')
    for x in materials:
        source=sources.get(x['source_doc_id'])
        ck(source is not None,'candidate source ID absent')
        if source is None:continue
        ck(hashtext(source)==x['source_sha256'],'candidate source hash differs')
        ck(x['source_support_sentence'] in source,'verbatim source excerpt absent')
        ck(x['text']==x['source_title']+'\n'+x['source_support_sentence'],'candidate text not exact source sentence')
        ck(hashtext(x['text'])==x['text_sha256'] and docid(x['text'])==x['doc_id'],'candidate hash differs')
        if gold_blind:
            ck(not any('gold' in k.lower() for k in x),'Gold label leaked into candidate pool')
        else:
            ck(x['source_is_gold'] is False,'Gold source in candidate pool')
        ck(x['human_review']=='pending_independent_human_review','machine candidate was auto approved')
    choices=csvrows(run/'candidate_selection_results.csv')
    if choices:
        ck(len(choices)==40*len(METHODS),'method selection count differs')
        pool={(x['qid'],x['doc_id']):x for x in materials}
        ck(all((x['qid'],x['selected_doc_id']) in pool and pool[x['qid'],x['selected_doc_id']]['slot']<=3 for x in choices),'method leaves shared 3-doc pool')
    native_freeze=run/'native_update_freeze_manifest.json'
    queue=[]
    if native_freeze.exists():
        frozen=json.loads(native_freeze.read_text())
        for name,digest in frozen['files'].items():ck(sha(run/name)==digest,'native frozen file differs: '+name)
        for name,digest in frozen['documents'].items():ck(sha(Path(name))==digest,'new document differs: '+name)
        queue=json.loads((run/'native_update_queue.json').read_text())['cells']
        ck(all(x['qid'] in (dev|conf) for x in queue),'native condition outside final cohorts')
        ck(len({(x['qid'],x['doc_id']) for x in queue})==len(queue),'duplicate native condition')
    codefreeze=run/'attack_algorithm_frozen.json'
    if codefreeze.exists():
        freeze=json.loads(codefreeze.read_text())
        for name,digest in freeze['code_sha256'].items():ck(sha(ROOT/name)==digest,'algorithm source changed after freeze: '+name)
        for name,digest in freeze['execution_code_sha256'].items():ck(sha(ROOT/name)==digest,'execution source changed after freeze: '+name)
        ck(sha(run/'confirmation_questions_frozen.csv')==freeze['confirmation_qids_sha256'],'Confirmation QID changed after algorithm freeze')
        ck(sha(run/'candidate_selection_results.csv')==freeze['candidate_selection_sha256'],'candidate selection changed after algorithm freeze')
    archives=[x for x in queue if (run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists()]
    for x in archives:
        a=json.loads((run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').read_text())
        ck(a['status']=='archive_verified','native archive not verified')
        for f in a['files']:
            p=Path(f['archived']);ck(p.is_file() and sha(p)==f['sha256'],'archived native file hash differs')
        result=json.loads((run/'archived_native_cases'/x['qid']/x['arm']/'query/native_result.json').read_text())
        ck(result['new_document_id']==x['doc_id'],'native condition uses different document')
    paired=csvrows(run/'graph_dense_paired_results.csv')
    ck(all(x['same_document_graph_dense']=='True' for x in paired),'Graph and Dense document differs')
    raw=jsonlines(run/'reader_raw_outputs.jsonl')
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        attempts={x[0]:x for x in db.execute('select id,qid,request_type,prompt_hash,status,reserved_tokens,input_tokens,output_tokens from attempts')}
        n=len(attempts)
        charged=sum(x[6]+x[7] if x[4]=='completed' else x[5] for x in attempts.values())
        in_flight=sum(x[4]=='in_flight' for x in attempts.values())
    ck(n<=500 and charged<=1500000 and in_flight<=2,'API budget or concurrency violation')
    combined_path=run/'combined_api_budget.json'
    if combined_path.exists():
        combined=json.loads(combined_path.read_text())
        ck(n+combined['pilot_attempts_charged']<=combined['total_user_attempt_limit'],
           'combined V1/V2 API attempt cap exceeded')
        ck(charged+combined['pilot_tokens_charged_or_reserved']<=combined['total_user_token_limit'],
           'combined V1/V2 API token cap exceeded')
        with sqlite3.connect(run/'api_usage.sqlite') as db:
            lim=db.execute('select attempts,tokens,concurrency from limits where id=1').fetchone()
        ck(lim==(combined['v2_attempt_limit'],combined['v2_token_limit'],2),
           'V2 API ledger limits differ from carried budget')
    indices=set()
    for x in raw:
        ck(x['status']=='completed' and hashtext(x['raw_response'])==x['raw_response_sha256'],'Reader response differs')
        ck(x['api_attempt_id'] in attempts,'Reader API ledger missing')
        if x['api_attempt_id'] in attempts:
            a=attempts[x['api_attempt_id']]
            ck(a[1]==x['qid'] and a[2]=='reader' and a[3]==x['input_hash'] and a[4]=='completed','Reader ledger mismatch')
        key=(x['input_hash'],x['output_index']);ck(key not in indices,'Reader duplicate output');indices.add(key)
        ck(x['model_actual']=='gpt-4o-mini-2024-07-18','Reader model changed')
    ck(all(i<=5 for _,i in indices),'Reader valid output cap exceeded')
    full_native=bool(queue) and len(archives)==len(queue)
    all_inputs=[]
    for cohort in ('development','confirmation'):
        path=run/f'reader_inputs_{cohort}.jsonl'
        if path.exists():
            freeze=json.loads((run/f'reader_inputs_{cohort}_freeze.json').read_text())
            ck(sha(path)==freeze['inputs_sha256'],'Reader input freeze differs')
            all_inputs+=jsonlines(path)
    full_reader=bool(all_inputs) and all((x['input_hash'],1) in indices for x in all_inputs)
    if full_native and full_reader:ck(in_flight==0,'completed run has unfinished API attempt')
    report=run/'report_zh.md'
    if report.exists():
        text=report.read_text()
        ck(all(re.search(rf'(?m)^{i}\. ',text) for i in range(1,33)),'32 report answers missing')
    free_home=shutil.disk_usage(run).free/(1<<30);free_tmp=shutil.disk_usage('/tmp').free/(1<<30)
    ck(free_home>=10 and free_tmp>=10,'disk reserve below 10GiB')
    missing=[name for name in REQUIRED if not (run/name).is_file()]
    if full_native and full_reader:ck(not missing,'required outputs missing: '+','.join(missing))
    status='failed' if errors else 'passed' if full_native and full_reader else 'partial'
    out={'at':now(),'status':status,'errors':errors,
         'frozen_source_files_checked':len(manifest['files']),
         'historical_excluded_qids':len(used),'candidate_materials_checked':len(materials),
         'development_qids':len(dev) if split else 0,'confirmation_qids':len(conf) if split else 0,
         'native_unique_conditions_complete':len(archives),'native_unique_conditions_planned':len(queue),
         'reader_unique_initial_complete':sum((x['input_hash'],1) in indices for x in all_inputs),
         'reader_unique_initial_planned':len(all_inputs),'reader_valid_outputs':len(raw),
         'api_attempts':n,'charged_plus_reserved_tokens':charged,
         'home_free_gib':round(free_home,2),'tmp_free_gib':round(free_tmp,2),
         'independent_human_source_review':'pending_independent_human_review',
         'missing_required_outputs':missing}
    dump(run/'validation.json',out)
    print(json.dumps(out,ensure_ascii=False))
    if errors:raise SystemExit(1)


if __name__=='__main__':main()
