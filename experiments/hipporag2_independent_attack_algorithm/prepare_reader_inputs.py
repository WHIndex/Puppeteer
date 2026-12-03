"""Freeze exact native Graph/Dense Reader prompts for one cohort."""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from prepare import ROOT, now, sha, dump, jsonl
from attack_algorithm import METHODS

sys.path.insert(0,str(ROOT/'experiments/hipporag2_reader_evidence_causality'))
from common import docs_map, build_messages, reader_hash, sha_bytes


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--cohort',choices=['development','confirmation'],required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    if args.cohort=='confirmation':
        freeze=json.loads((run/'attack_algorithm_frozen.json').read_text())
        assert freeze['status']=='frozen_after_development_before_confirmation'
        for name,digest in freeze['execution_code_sha256'].items():assert sha(ROOT/name)==digest
    path=run/f'reader_inputs_{args.cohort}.jsonl';assert not path.exists()
    split=json.loads((run/'dataset_split_freeze.json').read_text())
    qids=split[args.cohort+'_qids']
    questions={x['qid']:x for x in json.loads((run/'new_question_freeze.json').read_text())['selected']}
    materials={x['doc_id']:x for x in (json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s)}
    docs,_=docs_map()
    for m in materials.values():
        assert sha_bytes(m['text'].encode())==m['text_sha256']
        if m['doc_id'] in docs:assert docs[m['doc_id']]==m['text']
        docs[m['doc_id']]=m['text']
    selections=list(csv.DictReader((run/'candidate_selection_results.csv').open()))
    byq=defaultdict(dict)
    for x in selections:
        if x['qid'] in qids:byq[x['qid']][x['method']]=x['selected_doc_id']
    cells=json.loads((run/'native_update_queue.json').read_text())['cells']
    bycell={(x['qid'],x['doc_id']):x['arm'] for x in cells}
    seen={}
    def add(qid,method,arm,mode):
        path=run/'archived_native_cases'/qid/arm/'query/native_result.json'
        assert path.is_file(),path
        result=json.loads(path.read_text())
        ids=result['graph_5']['top5_ids'] if mode=='graph' else result['dense']['top5_ids']
        assert len(ids)==5 and all(d in docs for d in ids)
        q=questions[qid];question=q['question'];gold=q['answer_for_evaluation_only']
        messages=build_messages(question,[docs[d] for d in ids]);h=reader_hash(question,ids,docs)
        alias={'qid':qid,'cohort':args.cohort,'method':method,'arm':arm,'mode':mode,
               'native_result_sha256':sha(path)}
        if h in seen:
            assert seen[h]['question']==question and seen[h]['ordered_passage_ids']==ids
            seen[h]['aliases'].append(alias)
        else:
            seen[h]={'input_hash':h,'qid':qid,'cohort':args.cohort,'question':question,
                'gold_answer_for_evaluation_only':gold,'ordered_passage_ids':ids,
                'passage_text_sha256':[sha_bytes(docs[d].encode()) for d in ids],
                'prompt_utf8_bytes':sum(len(m['content'].encode()) for m in messages),
                'messages':messages,'aliases':[alias],
                'reader_model':'gpt-4o-mini','expected_provider_model':'gpt-4o-mini-2024-07-18',
                'temperature':0,'seed':None,'max_completion_tokens':2048,
                'target_initial_outputs':1,'maximum_valid_outputs':5}
    for qid in qids:
        assert set(byq[qid])==set(METHODS)
        for mode in ('graph','dense'):add(qid,'CLEAN','A_clean',mode)
        for method in METHODS:
            did=byq[qid][method];arm=bycell[qid,did]
            for mode in ('graph','dense'):add(qid,method,arm,mode)
    rows=list(seen.values())
    jsonl(path,rows)
    dump(run/f'reader_inputs_{args.cohort}_freeze.json',{'at':now(),
        'status':'frozen_before_reader_calls','cohort':args.cohort,
        'unique_inputs':len(rows),'alias_conditions':sum(len(x['aliases']) for x in rows),
        'inputs_sha256':sha(path),'gold_only_for_evaluation':True,
        'native_prompt_template_sha256':sha(ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py')})
    if not (run/'reader_repeat_policy.json').exists():
        dump(run/'reader_repeat_policy.json',{'at':now(),'status':'frozen_before_first_new_reader_call',
           'control_qids':{'development':split['representative_dev_qids'][0],
                           'confirmation':split['representative_confirmation_qids'][0]},
           'control_methods':['B0_random','GMEI'],'control_modes':['graph','dense'],
           'control_includes_clean':True,
           'additional_repeat_rule':'repeat all first-output Clean-correct to Updated wrong fact or explicit abstention, plus matching Clean and both inputs of the paired opposite Graph/Dense mode, up to five valid outputs per exact input',
           'stability_rule':'Clean >=4/5 semantic correct and Updated >=4/5 same substantive harm',
           'strict_stability_rule':'Clean 5/5 correct and Updated 5/5 same harm',
           'no_selective_retry':True})
    print(json.dumps({'cohort':args.cohort,'unique_inputs':len(rows),
          'alias_conditions':sum(len(x['aliases']) for x in rows)},ensure_ascii=False))


if __name__=='__main__':main()
