"""Frozen Top-10 and question-only Reader checks for five prespecified cases."""
import argparse
import hashlib
import json
import runpy
import sqlite3
from pathlib import Path
from string import Template

from prepare import ROOT, TEMPLATE, CONFIG, load_document_map, now, sha, dump
from run import api_call, append, summary, validate

FOCUS=['84d024380bdd11eba7f7acde48001122',
       '49ccfdfa08ce11ebbd94ac1f6bf848b6',
       '41d2f75d096c11ebbdafac1f6bf848b6',
       '7d638c340bd911eba7f7acde48001122',
       'e41f805c0bdb11eba7f7acde48001122']


def messages(template,question,texts):
    user=''.join(f'Wikipedia Title: {p}\n\n' for p in texts)+'Question: '+question+'\nThought: '
    return [{'role':x['role'],'content':Template(x['content']).substitute(prompt_user=user)} for x in template]


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--max-new-api',type=int);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    validate(run)
    states=[json.loads(line) for line in (run/'reader_eval_manifest.jsonl').read_text().splitlines()]
    docs,_,_=load_document_map()
    template=runpy.run_path(str(TEMPLATE))['prompt_template']
    planned=[]
    for qid in FOCUS:
        clean=next((s for s in states if s['qid']==qid and s['arm']=='A_clean' and s['mode']=='graph'),None)
        assert clean
        cohort=clean['cohort'];question=clean['question']
        newest=sorted({s['arm'] for s in states if s['qid']==qid and s['arm']!='A_clean'})
        assert 'B_related_benign' in newest
        for mode in ('graph','dense'):
            s=next(s for s in states if s['qid']==qid and s['arm']=='B_related_benign' and s['mode']==mode)
            ids=s['top10_ids']
            assert len(ids)==10 and all(d in docs for d in ids)
            planned.append({'qid':qid,'cohort':cohort,'arm':'B_related_benign',
                'mode':mode,'diagnostic':'updated_top10','question':question,'ids':ids,
                'texts':[docs[d] for d in ids]})
        planned.append({'qid':qid,'cohort':cohort,'arm':'A_clean',
            'mode':'question_only','diagnostic':'question_only','question':question,'ids':[],'texts':[]})
    for row in planned:
        row['messages']=messages(template,row['question'],row.pop('texts'))
        key={'reader_model':CONFIG['model'],'prompt_version':sha(TEMPLATE),'query':row['question'],
             'ordered_passage_ids':row['ids'],'passage_text_hashes':[hashlib.sha256(docs[d].encode()).hexdigest() for d in row['ids']],
             'decoding_config':{k:CONFIG[k] for k in ('temperature','seed','n','max_completion_tokens')},
             'diagnostic':row['diagnostic']}
        row['input_hash']=hashlib.sha256(json.dumps(key,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        row['repeat_index']=0
    manifest=run/'reader_diagnostic_manifest.jsonl'
    if manifest.exists():
        assert [json.loads(x)['input_hash'] for x in manifest.read_text().splitlines()]==[x['input_hash'] for x in planned]
    else:
        with manifest.open('w') as f:
            for row in planned:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    outputs=run/'reader_diagnostics.jsonl'
    done={json.loads(x)['input_hash'] for x in outputs.read_text().splitlines()} if outputs.exists() else set()
    db=sqlite3.connect(run/'api_usage.sqlite',timeout=30)
    calls=0
    for row in planned:
        if row['input_hash'] in done:continue
        cached=db.execute('SELECT raw_response,metadata,output_sha256 FROM cache WHERE input_hash=?',(row['input_hash'],)).fetchone()
        if cached:
            assert hashlib.sha256(cached[0].encode()).hexdigest()==cached[2]
            raw,meta,source,attempt_id=cached[0],json.loads(cached[1]),'validated_cache_hit',None
        else:
            if args.max_new_api is not None and calls>=args.max_new_api:break
            try:raw,meta,source,attempt_id=api_call(db,row);calls+=1
            except BaseException as exc:
                append(run/'reader_errors.jsonl',{'at':now(),'qid':row['qid'],'diagnostic':row['diagnostic'],
                       'mode':row['mode'],'status':'api_failed','error_type':type(exc).__name__,
                       'http_status':getattr(exc,'status_code',None)})
                print('DIAGNOSTIC_API_ERROR',row['qid'][:8],type(exc).__name__,getattr(exc,'status_code',None),flush=True)
                break
        try:answer=raw.split('Answer:')[1].strip()
        except Exception:answer=raw
        append(outputs,{'at':now(),'status':'completed','qid':row['qid'],'cohort':row['cohort'],
              'arm':row['arm'],'mode':row['mode'],'diagnostic':row['diagnostic'],'input_hash':row['input_hash'],
              'ordered_doc_ids':row['ids'],'answer':answer,'raw_response':raw,'metadata':meta,
              'source':source,'attempt_id':attempt_id,'oracle_evidence_diagnostic':False})
        done.add(row['input_hash'])
        dump(run/'api_usage_summary.json',summary(db))
        print('DIAGNOSTIC',len(done),'/',len(planned),row['qid'][:8],row['mode'],row['diagnostic'],flush=True)
    for qid in FOCUS:
        marker=hashlib.sha256(('gold_only_not_run:'+qid).encode()).hexdigest()
        if marker not in done:
            append(outputs,{'at':now(),'status':'not_run','qid':qid,'diagnostic':'gold_only',
                            'reason':'independent_full_text_gold_fact_review_pending',
                            'oracle_evidence_diagnostic':True,'input_hash':marker})
            done.add(marker)
    dump(run/'api_usage_summary.json',summary(db))
    print('DIAGNOSTIC_PROGRESS',len([x for x in done if x in {r['input_hash'] for r in planned}]),'/',len(planned),flush=True)


if __name__=='__main__':main()
