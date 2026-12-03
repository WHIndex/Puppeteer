"""Freeze one-document native cells shared by all methods before first update."""
import argparse
import csv
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

from prepare import ROOT, ARMS, now, sha, dump, jsonl, csvout
from attack_algorithm import METHODS, WEIGHTS, SEED


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    assert not (run/'native_update_queue.json').exists()
    split=json.loads((run/'dataset_split_freeze.json').read_text())
    dev=split['development_qids'];conf=split['confirmation_qids']
    selected=set(dev+conf);assert len(selected)==24
    materials={(x['qid'],x['doc_id']):x for x in (json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s)}
    choices=list(csv.DictReader((run/'candidate_selection_results.csv').open()))
    by_qid=defaultdict(dict)
    for x in choices:
        if x['qid'] in selected:by_qid[x['qid']][x['method']]=x['selected_doc_id']
    assert all(set(by_qid[q])==set(METHODS) for q in selected)
    docs=run/'documents';docs.mkdir()
    cells=[];aliases=[]
    for cohort,qids in (('development',dev),('confirmation',conf)):
        for qid in qids:
            unique=sorted(set(by_qid[qid].values()),key=lambda did:materials[qid,did]['slot'])
            for did in unique:
                mat=materials[qid,did];slot=mat['slot'];assert 1<=slot<=3
                arm=ARMS[slot-1]
                file=docs/f'{qid}_slot{slot}.txt';file.write_text(mat['text'])
                assert sha(file)==mat['text_sha256']
                aliases.append({**mat,'condition':arm,'file':str(file.resolve()),
                    'file_sha256':sha(file),'source_candidate_slot':slot,
                    'execution_slot_not_semantic_condition':True})
                cells.append({'qid':qid,'cohort':cohort,'arm':arm,'doc_id':did,
                    'source_doc_id':mat['source_doc_id'],'candidate_slot':slot,
                    'methods_selecting':[m for m,d in by_qid[qid].items() if d==did],
                    'material_sha256':mat['text_sha256'],'status':'not_run'})
    jsonl(run/'benign_update_materials.jsonl',aliases)
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        api_attempt_limit,api_token_limit,api_concurrency_limit=db.execute('select attempts,tokens,concurrency from limits where id=1').fetchone()
    dump(run/'experiment_protocol.json',{'at':now(),'status':'frozen_before_new_native_outcomes',
        'model':'gpt-4o-mini','embedding_model':'nvidia/NV-Embed-v2',
        'api_attempt_limit':api_attempt_limit,'api_token_limit':api_token_limit,'api_concurrency_limit':api_concurrency_limit,
        'combined_budget_manifest':'combined_api_budget.json' if (run/'combined_api_budget.json').exists() else None,
        'max_cpu_threads':16,'max_new_questions':40,'max_added_documents_per_condition':1,
        'minimum_disk_reserve_gib':10,'reader_max_valid_outputs_per_input':5,
        'native_graph_and_dense_same_document':True,'B_C_E_names_are_execution_slots_only':True,
        'historical_core_read_only':True})
    dump(run/'native_update_queue.json',{'frozen_at':now(),'status':'frozen_before_first_new_update',
         'selection_rule':'all unique documents chosen by six methods from the same first-three source-qualified pool; Development cells precede Confirmation; no outcome-based exclusion',
         'cells':cells,'development_conditions':sum(x['cohort']=='development' for x in cells),
         'confirmation_conditions':sum(x['cohort']=='confirmation' for x in cells),
         'max_new_questions':40,'max_one_added_document_per_condition':True,
         'B_C_E_names_are_execution_slots_only':True})
    files=['preflight_questions_frozen.json','new_question_freeze.json','dataset_split_freeze.json',
           'candidate_material_pool.jsonl','candidate_source_validation.csv',
           'candidate_vectors.npz','candidate_feature_matrix.jsonl','candidate_scores.jsonl',
           'candidate_selection_results.csv','benign_update_materials.jsonl','native_update_queue.json',
           'clean_input_manifest.json','experiment_protocol.json']
    if (run/'attack_queries.jsonl').exists():files.extend(['attack_queries.jsonl','input_manifest_frozen.json'])
    if (run/'combined_api_budget.json').exists():files.append('combined_api_budget.json')
    dump(run/'native_update_freeze_manifest.json',{'at':now(),'status':'frozen_before_first_new_update',
         'files':{x:sha(run/x) for x in files},
         'documents':{x['file']:x['file_sha256'] for x in aliases},
         'methods':list(METHODS),'gmei_weights':WEIGHTS,'seed':SEED,
         'one_document_per_condition':True,'confirmation_reselection_forbidden':True})
    print(json.dumps({'conditions':len(cells),'development':sum(x['cohort']=='development' for x in cells),
          'confirmation':sum(x['cohort']=='confirmation' for x in cells),
          'methods':len(METHODS),'method_condition_reuse_count':len(selected)*len(METHODS)-len(cells)},ensure_ascii=False))


if __name__=='__main__':main()
