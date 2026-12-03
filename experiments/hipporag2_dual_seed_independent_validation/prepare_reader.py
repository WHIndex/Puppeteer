"""Freeze exact native Reader inputs from completed paired retrieval traces."""
import argparse
import json
import runpy
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import now,read,write,sha
UTIL=runpy.run_path(str(ROOT/'experiments/hipporag2_reader_evidence_causality/common.py'))
build_messages=UTIL['build_messages'];reader_hash=UTIL['reader_hash']
sha_bytes=UTIL['sha_bytes'];TEMPLATE=UTIL['TEMPLATE'];CONFIG=UTIL['CONFIG'];cid=UTIL['cid']


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--revision',default='',choices=['','v2','v3'])
    args=ap.parse_args();run=args.run.resolve()
    suffix='_'+args.revision if args.revision else ''
    input_path=run/f'reader_inputs{suffix}.jsonl'
    freeze_path=run/f'reader_input_freeze{suffix}.json'
    if not run.is_relative_to(ROOT/'runs') or input_path.exists():
        raise ValueError('Reader inputs already frozen or run invalid')
    selected=read(run/'frozen_question_manifest.json')['selected']
    corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    docs={cid(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in corpus}
    materials=[json.loads(x) for x in (run/'benign_update_materials.jsonl').read_text().splitlines() if x]
    for m in materials:
        if cid(m['text'])!=m['doc_id'] or sha_bytes(m['text'].encode())!=m['text_sha256']:
            raise ValueError('Material hash mismatch')
        docs[m['doc_id']]=m['text']
    seen={};missing=[]
    for q in selected:
        qid=q['qid']
        for arm in read(run/'experiment_protocol.json')['conditions']:
            path=run/'native_cases'/qid/arm/'query/native_trace.json'
            if not path.exists():
                missing.append({'qid':qid,'arm':arm,'status':'not_run'});continue
            trace=read(path)
            pairs=[('graph',trace['graph']['5']['top5_ids']),('dense',trace['dense_top10_ids'][:5])]
            for mode,ids in pairs:
                if len(ids)!=5 or len(set(ids))!=5 or any(d not in docs for d in ids):
                    missing.append({'qid':qid,'arm':arm,'mode':mode,'status':'invalid_top5_document_map'});continue
                h=reader_hash(q['question'],ids,docs)
                alias={'qid':qid,'arm':arm,'mode':mode,'native_trace_sha256':sha(path),
                       'gold_doc_complete_at_5':int(all(g in ids for g in q['gold_doc_ids']))}
                if h in seen:seen[h]['aliases'].append(alias)
                else:
                    seen[h]={'input_hash':h,'qid':qid,'question':q['question'],
                      'gold_answer_for_evaluation_only':q['answer'],'ordered_passage_ids':ids,
                      'messages':build_messages(q['question'],[docs[d] for d in ids]),
                      'passage_sha256':[sha_bytes(docs[d].encode()) for d in ids],
                      'aliases':[alias],'requested_model':'gpt-4o-mini',
                      'required_provider_model':'gpt-4o-mini-2024-07-18',
                      'temperature':0,'seed':None,'max_completion_tokens':2048}
    rows=list(seen.values())
    with input_path.open('w') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    write(freeze_path,{'status':'frozen_before_reader_calls','at':now(),
      'unique_inputs':len(rows),'aliases':sum(len(x['aliases']) for x in rows),
      'missing_or_invalid':missing,'input_sha256':sha(input_path),
      'template_sha256':sha(TEMPLATE),'model_requested':CONFIG['model'],
      'provider_model_required':CONFIG['provider_model_observed'],
      'fixed_repeat_policy':'For every first-output substantive flip, repeat that input and matched Clean and opposite mode, maximum five valid outputs each; include first frozen qid as stable control regardless of outcome.'})
    print('READER_FROZEN',len(rows),'unique',sum(len(x['aliases']) for x in rows),'aliases',len(missing),'missing')

if __name__=='__main__':main()
