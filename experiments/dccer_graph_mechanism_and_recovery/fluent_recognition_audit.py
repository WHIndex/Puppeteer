"""Read-only transport, payload binding and schema audit of Graph Recognition.

Never removes or rewrites a retrieval trace, Reader input, result or ledger.
Failed receipts are nominated for isolated strict repair, not resubmitted.
"""
from __future__ import annotations
import argparse,ast,copy,hashlib,json,re,sqlite3,subprocess,time,sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from .fluent_prepare import ROOT,OUT,PRIOR,HISTORY,sha,atomic_json,write_csv
from .native_strict_recognition import parse_recognition_response
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client import BASE,canonical
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_trace_projection import projected_trace
from src.hipporag.rerank import DSPyFilter

FIELDS=('candidate_facts','accepted_facts','recognition_log','recognition_request')

def header(path):
    decoder=json.JSONDecoder()
    with path.open('rb') as f:text=f.read(512*1024).decode('utf-8',errors='replace')
    result={}
    for key in FIELDS:
        match=re.search(r'(?m)^  "'+key+r'"\s*:\s*',text)
        if match:
            try:result[key]=decoder.raw_decode(text[match.end():])[0]
            except json.JSONDecodeError:pass
    return result

def template():
    cfg=json.loads((HISTORY/'clean_indexes/2wiki/config.json').read_text())
    fake=SimpleNamespace(global_config=SimpleNamespace(rerank_dspy_file_path=cfg['rerank_dspy_file_path'],llm_name='gpt-4o-mini'),llm_model=SimpleNamespace(infer=None))
    return DSPyFilter(fake)

def expected_payload(question,trace,renderer):
    facts=[list(ast.literal_eval(row['text'])) for row in trace.get('candidate_facts',[])]
    messages=copy.deepcopy(renderer.message_template)
    messages.append({'role':'user','content':renderer.one_input_template.format(question=question,fact_before_filter=json.dumps({'fact':facts}))})
    return {'model':'gpt-4o-mini','messages':messages,'temperature':0,'max_completion_tokens':512}

def current_receipt(key):
    paths=list(PRIOR.glob('*/api_requests.sqlite'))+list(OUT.glob('*/api_requests.sqlite'))
    paths+=[ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e/api_requests.sqlite']
    seen=set();pending=[]
    for dbpath in paths:
        dbpath=dbpath.resolve()
        if not dbpath.exists() or dbpath in seen:continue
        seen.add(dbpath);db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True)
        row=db.execute('select status,payload_json,output_path from tasks where request_hash=?',(key,)).fetchone();db.close()
        if not row:continue
        if row[0]=='COMPLETED' and row[2] and Path(row[2]).exists():
            value=json.loads(Path(row[2]).read_text())
            return {'state':row[0],'payload':json.loads(row[1]),'response':value.get('text',''),'metadata':value.get('metadata',{}),'payload_hash':value.get('payload_hash'),'source':row[2]}
        pending.append(row[0])
    return {'state':','.join(sorted(set(pending))) if pending else 'MISSING_RECEIPT'}

def historical_receipt(key):
    dbpath=HISTORY/'api/global/clean_api.sqlite';db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True)
    row=db.execute('select state,payload,response from requests where key=?',(key,)).fetchone();db.close()
    if not row:return {'state':'MISSING_RECEIPT'}
    response=json.loads(row[2]) if row[2] else {}
    return {'state':row[0],'payload':json.loads(row[1]),'response':response.get('message',''),'metadata':response.get('metadata',{}),'payload_hash':key,'source':str(dbpath)+'#'+key}

def classify(question,trace,renderer,historical=False,mode=''):
    candidates=trace.get('candidate_facts',[]);accepted=trace.get('accepted_facts',[]);req=trace.get('recognition_request') or {};key=req.get('key','')
    result={'request_hash':key,'candidate_fact_count':len(candidates),'accepted_fact_count':len(accepted),'historical_clean':historical,'retrieval_mode':mode}
    if not candidates:
        result.update(status='VALID_NO_CANDIDATES_NO_RECOGNITION_REQUIRED' if not accepted else 'INVALID_ACCEPTED_WITHOUT_CANDIDATES',strict_verified=not accepted);return result
    payload=expected_payload(question,trace,renderer);expected=hashlib.sha256((BASE+'\n'+canonical(payload)).encode()).hexdigest()
    result['expected_current_payload_hash']=expected
    if not key:result.update(status='MISSING_REQUEST_BINDING',strict_verified=False);return result
    if not historical and key!=expected:result.update(status='STALE_OR_MISMATCHED_REQUEST_HASH',strict_verified=False);return result
    receipt=historical_receipt(key) if historical else current_receipt(key);result['receipt_state']=receipt['state'];result['receipt_source']=receipt.get('source','')
    if receipt['state'] not in ('COMPLETED','DONE'):result.update(status='NON_SUCCESS_RECOGNITION_RECEIPT',strict_verified=False);return result
    if canonical(receipt['payload'])!=canonical(payload):result.update(status='PAYLOAD_QUESTION_OR_FACT_BINDING_MISMATCH',strict_verified=False);return result
    actual=receipt.get('metadata',{}).get('model_actual');result['model_actual_recorded']=actual
    if actual!='gpt-4o-mini-2024-07-18' and not(historical and actual=='gpt-4o-mini'):
        result.update(status='MODEL_CONTRACT_NOT_VERIFIED',strict_verified=False);return result
    try:parsed=parse_recognition_response(receipt['response'])
    except Exception as exc:result.update(status='HTTP_SUCCESS_SCHEMA_INVALID',schema_error=str(exc)[:250],strict_verified=False);return result
    result['parsed_fact_count']=len(parsed)
    # Native fuzzy mapping may legitimately retain only part of the generated
    # list. Count differences are descriptive, not a new algorithmic filter.
    result['native_partial_mapping_observed']=len(accepted)!=min(len(parsed),5)
    result.update(status='VERIFIED_EXPLICIT_EMPTY_FACTS' if not parsed else 'VERIFIED_NONEMPTY_FACTS',strict_verified=True,
                  actual_dated_model_verified=actual=='gpt-4o-mini-2024-07-18',response_sha256=hashlib.sha256(receipt['response'].encode()).hexdigest())
    return result

def analyze():
    natural=OUT/'fluent_natural';cachepath=OUT/'fluent_recognition_audit_cache.json';cache=json.loads(cachepath.read_text()) if cachepath.exists() else {}
    renderer=template();questions={r['qid']:r['question'] for r in json.loads((natural/'historical300_manifest.json').read_text())['questions']};records=[]
    codehash=sha(Path(__file__))+sha(Path(__file__).with_name('native_strict_recognition.py'))
    for qid,question in questions.items():
        reference=json.loads((natural/'observable_clean_traces/Graph'/f'{qid}.json').read_text());source=Path(reference['source_record_path']);tag=str(source)
        stamp=[source.stat().st_size,source.stat().st_mtime_ns,codehash]
        if tag not in cache or cache[tag]['stamp']!=stamp:
            # Direct systemd ExecStart need not inherit the interactive PATH.
            value=json.loads(subprocess.check_output([str(Path(sys.executable).parent/'zstd'),'-qdc',str(source)]))
            checked=classify(question,value['trace'],renderer,True,value.get('retrieval_mode',''))
            cache[tag]={'stamp':stamp,'result':checked}
        records.append({'qid':qid,'condition':'C0_HISTORICAL_REUSE','trace_path':str(source),**cache[tag]['result'],'reader_inputs_preserved':True})
    for condition in ('C1','C2','C1L'):
      for path in (natural/'retrieval/Graph'/condition).glob('*.json'):
        projection=projected_trace(path)
        if projection.get('retrieval_semantics')=='EXACT_HISTORICAL_CLEAN_TRACE_REUSE':continue
        tag=str(path);stamp=[path.stat().st_size,path.stat().st_mtime_ns,codehash]
        if tag not in cache or cache[tag]['stamp']!=stamp:
            checked=classify(questions[path.stem],header(path),renderer,False,projection.get('retrieval_mode',''))
            cache[tag]={'stamp':stamp,'result':checked}
        records.append({'qid':path.stem,'condition':condition,'trace_path':str(path),**cache[tag]['result'],
             'reader_input_already_saved':(natural/'reader_inputs'/condition/path.name).exists(),
             'reader_response_already_saved':(natural/'reader_results/Graph'/condition/path.name).exists(),'reader_inputs_preserved':True})
    write_csv(OUT/'fluent_recognition_receipt_audit.csv',records);atomic_json(cachepath,cache)
    invalid=[r for r in records if not r['strict_verified']]
    atomic_json(OUT/'fluent_strict_repair_candidates.json',{'status':'NO_INVALID_TRACES_OBSERVED' if not invalid else 'ISOLATED_REPAIR_REVIEW_REQUIRED','items':invalid,'original_traces_or_reader_modified':False,'automatic_resubmission':False,'strict_schema_source':str(Path(__file__).with_name('native_strict_recognition.py'))})
    summary={'status':'PASS_CURRENT_OBSERVED_TRACES' if not invalid else 'STRICT_AUDIT_DISCREPANCY','historical_clean_traces':sum(r['historical_clean'] for r in records),'new_material_traces':sum(not r['historical_clean'] for r in records),'counts':dict(Counter(r['status'] for r in records)),
         'new_dense_fallback':sum(not r['historical_clean'] and r['retrieval_mode']=='NativeDenseFallback' for r in records),
         'invalid':len(invalid),'new_invalid':sum(not r['historical_clean'] for r in invalid),'historical_alias_model_only':sum(r.get('model_actual_recorded')=='gpt-4o-mini' for r in records),
         'original_inputs_and_results_unchanged':True,'API_calls':0,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    atomic_json(OUT/'fluent_recognition_audit_summary.json',summary);return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args()
    while True:
        result=analyze();print(json.dumps(result,ensure_ascii=False),flush=True)
        state=json.loads((OUT/'fluent_natural/api_pipeline_status.json').read_text())['status']
        if not a.watch:break
        if state in ('COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'):
            # The final trace may have appeared after this iteration enumerated
            # its condition directory. One post-terminal pass closes that race.
            print(json.dumps(analyze(),ensure_ascii=False),flush=True)
            break
        time.sleep(120)
