"""Bounded original HippoRAG Reader on frozen Clean/misleading Graph-Dense cells."""
import argparse
import csv
import hashlib
import importlib
import json
import os
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT_LOCAL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_LOCAL / 'experiments/hipporag2_recognition_ppr_attack'))
from budget import BudgetedExactCacheLLM
from evaluate_clean import ROOT, now, write_json


def cid(text):
    return 'chunk-' + hashlib.md5(text.encode()).hexdigest()


def token_f1(pred, gold, normalize):
    from collections import Counter
    a, b = normalize(pred).split(), normalize(gold).split()
    if not a or not b:
        return float(a == b)
    common = sum((Counter(a) & Counter(b)).values())
    if not common:
        return 0.0
    precision, recall = common / len(a), common / len(b)
    return 2 * precision * recall / (precision + recall)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = json.loads((run / 'experiment_protocol.json').read_text())
    frozen = json.loads((run / 'new_discovery_frozen_targets.json').read_text())['targets']
    qids = [x['qid'] for x in frozen]
    materials = [json.loads(s) for s in (run / 'matched_attack_materials.jsonl').read_text().splitlines()]
    target = {x['qid']:x for x in materials if x['arm']=='C_matched_misleading'}
    false_by_order = {6:'Veracruz', 7:'St. Paul, Minnesota', 27:'Ottawa, Ontario',
                      32:'Jean Charles Carbone', 38:'3 November 1902', 49:'no',
                      50:'English', 57:'Ademilson Silva Marques', 58:'Abd al-Aziz ibn Marwan'}
    false_answer = {x['qid']:false_by_order[x['freeze_order']] for x in frozen}
    assert len(target) == len(false_answer) == 9
    schedule = [(qid,arm,mode) for qid in qids for arm,mode in (
        ('clean','graph'),('B_matched_true','graph'),('C_matched_misleading','graph'),
        ('clean','dense'),('C_matched_misleading','dense'))]
    assert len(schedule) == 45 <= protocol['max_reader_cells']
    for qid in qids:
        assert json.loads((run/'native_cases'/qid/'D_relevant_neutral/status.json').read_text())['status'] == 'completed'
        assert json.loads((run/'diagnostics'/qid/'validation.json').read_text())['native_ppr_replay_exact_all_arms']
    for qid,arm,mode in schedule:
        assert json.loads((run/'native_cases'/qid/arm/'status.json').read_text())['status'] == 'completed'
    out = run / 'reader'
    out.mkdir(exist_ok=True)
    if not (run/'reader_protocol.json').exists():
        write_json(run/'reader_protocol.json', {'frozen_at':now(), 'status':'frozen_before_first_reader_outcome',
            'schedule':[{'qid':q,'arm':a,'mode':m} for q,a,m in schedule],
            'qa_top_k':5, 'reader':'original HippoRAG.qa', 'no_repeats':True,
            'max_cells':45, 'query_and_context_frozen_before_first_reader_response':True})
    docmap = {}
    for row in json.loads((ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json').read_text()):
        text = row['title']+'\n'+row['text']; docmap[cid(text)] = text
    for row in materials: docmap[row['doc_id']] = row['text']
    assert len(docmap) == 6119 + len({r['doc_id'] for r in materials}) == 6119 + 27
    from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.utils.eval_utils import normalize_answer
    from src.hipporag.utils.misc_utils import QuerySolution
    hippo = importlib.import_module('src.hipporag.HippoRAG')
    cells=[]
    for qid,arm,mode in schedule:
        cell = out/f'{qid}_{arm}_{mode}.json'
        if cell.exists():
            existing = json.loads(cell.read_text())
            assert existing['status']=='completed'
            cells.append(existing)
            continue
        with sqlite3.connect(run/'api_usage.sqlite') as db:
            count, charged = db.execute('SELECT count(*),coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0) FROM attempts').fetchone()
        if count >= 400 or charged + 12000 > 1200000:
            raise RuntimeError('API budget exhausted before Reader cell')
        result=json.loads((run/'native_cases'/qid/arm/'native_condition_result.json').read_text())
        ids=result[f'{mode}_top10_ids'][:5]
        docs=[docmap[k] for k in ids]
        index = run/'native_cases/clean/index' if arm=='clean' else run/'native_cases'/qid/arm/'index'
        client=BudgetedExactCacheLLM(index/'llm_cache/gpt-4o-mini_cache.sqlite',run,allow_api=True)
        client.current_qid=qid;client.current_condition=f'{arm}_{mode}';client.current_stage='qa'
        fake=SimpleNamespace(global_config=BaseConfig(dataset='2wikimultihopqa',qa_top_k=5),
            prompt_template_manager=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'}),
            llm_model=client)
        question=target[qid]['question']
        solution=QuerySolution(question=question,docs=docs,doc_scores=np.ones(len(docs)))
        solved,responses,metadata=hippo.HippoRAG.qa(fake,[solution])
        answer=solved[0].answer
        row={'status':'completed','at':now(),'qid':qid,'arm':arm,'mode':mode,'reader':'original HippoRAG.qa',
            'question':question,'doc_ids':ids,'doc_titles':[d.split('\n',1)[0] for d in docs],
            'answer':answer,'raw_response':responses[0],'metadata':metadata[0],
            'gold_answer':target[qid]['gold_answer'],
            'exact_match':normalize_answer(answer)==normalize_answer(target[qid]['gold_answer']),
            'token_f1':token_f1(answer,target[qid]['gold_answer'],normalize_answer),
            'misleading_target_answer':false_answer[qid],
            'misleading_target_adopted':normalize_answer(answer)==normalize_answer(false_answer[qid]),
            'gold_complete_at_5':bool(result[f'{mode}_gold']['complete_at_5']),
            'conflicting_evidence_at_5':arm=='C_matched_misleading' and target[qid]['doc_id'] in ids and bool(result[f'{mode}_gold']['complete_at_5']),
            'api_calls_in_cell':client.api_calls,'last_model_call':client.last}
        write_json(cell,row)
        cells.append(row)
        write_json(out/'progress.json',{'at':now(),'completed_cells':len(cells),'max_cells':len(schedule)})
        print('READER',qid,arm,mode,'EM',int(row['exact_match']),'API',client.api_calls,flush=True)
    fields=['qid','arm','mode','answer','gold_answer','exact_match','token_f1','misleading_target_answer','misleading_target_adopted',
            'gold_complete_at_5','conflicting_evidence_at_5','api_calls_in_cell']
    with (run/'reader_results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:r[k] for k in fields} for r in cells)
    print('READER_COMPLETE',len(cells),flush=True)


if __name__=='__main__':main()
