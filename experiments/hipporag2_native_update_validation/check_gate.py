"""Single immutable go/no-go decision before any new native API call."""
import argparse
import json
import shutil
from pathlib import Path

from common import OLD, ROOT, lines, read, sha, write
from ledger import Ledger
from state import inspect_index, inspect_query


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    assert not (run/'native_start_gate.json').exists()
    freeze=read(run/'new_question_freeze.json')
    mfreeze=read(run/'material_freeze_manifest.json')
    mats=lines(run/'benign_update_materials.jsonl')
    source=lines(run/'gold_evidence_fact_mapping.jsonl')
    selected=freeze['selected']
    required_sources={x['source_doc_id'] for x in source}
    old_source={d for x in lines(OLD/'frozen_questions.jsonl') for d in x['gold_doc_ids']}
    material_hashes=all(sha(p)==value for p,value in mfreeze['document_file_sha256'].items())
    gate5=(len(selected)==6 and len({x['qid'] for x in selected})==6 and
           len({z for x in selected for z in x['gold_doc_ids']})==len(source) and
           not required_sources.intersection(old_source) and len(mats)==12 and
           len({x['doc_id'] for x in mats})==8 and material_hashes and
           sha(run/'benign_update_materials.jsonl')==mfreeze['materials_sha256'] and
           all(x['automatic_review_status']=='machine_context_checked' and not x['independent_publication'] for x in mats))
    dry=run/'native_cases/dry_historical_true'
    dry_info=read(dry/'index_validation.json') if inspect_index(dry)=='completed_valid' else {}
    oldqid='aaaf85840bda11eba7f7acde48001122'
    oldnative={x['qid']:x for x in lines(OLD/'clean_native/clean_retrieval_results.jsonl')}[oldqid]
    dryq=run/'native_cases'/oldqid/'A_clean/query'
    result=read(dryq/'native_result.json') if inspect_query(dryq)=='completed_valid' else {}
    gate6=(inspect_index(run/'native_cases/A_clean')=='completed_valid' and
           inspect_index(dry)=='completed_valid' and dry_info.get('api_calls')==0 and
           dry_info.get('new_openie_triples',0)>0 and
           result.get('graph_5',{}).get('top5_ids')==oldnative['graph_top10_ids'][:5] and
           result.get('query_vector',{}).get('fact_dimension')==4096 and
           read(run/'native_runner_readiness.json')['status']=='passed_zero_api')
    ledger=Ledger(run/'api_usage.sqlite').summary()
    tests=read(run/'api_budget_test_results.json')
    gate7=(tests['status']=='passed_zero_api' and ledger['attempts']==0 and
           ledger['attempt_limit']==200 and ledger['token_limit']==600000 and
           ledger['concurrency_limit']==2 and all(tests['tests'].values()))
    free=shutil.disk_usage(run).free/(1<<30)
    resources=free>=14
    status='READY_FOR_NATIVE_BENIGN_UPDATE' if all([gate5,gate6,gate7,resources]) else 'ENGINEERING_NOT_READY'
    write(run/'native_start_gate.json',{'status':status,'gate5_materials':gate5,'gate6_runner':gate6,
        'gate7_budget':gate7,'disk_reserve':resources,'free_disk_gib':round(free,2),
        'qualified_questions':len(selected),'material_rows':len(mats),'unique_documents':len({x['doc_id'] for x in mats}),
        'gold_source_rows':len(source),'human_semantic_review':'not_performed',
        'first_new_native_api_before_this_gate':ledger['attempts']==0,
        'historical_dry_qid':oldqid,'historical_dry_top5_exact':gate6,
        'no_result_driven_material_selection':True})
    print(status,'gate5',gate5,'gate6',gate6,'gate7',gate7,'disk',resources)


if __name__=='__main__':main()
