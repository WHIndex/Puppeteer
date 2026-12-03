"""No model calls: prove exact primary Reader request equivalence to real old outputs."""
from io_utils import *
import sys
sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_defense_v17'))
from paired_defense_evaluator import reader_payload,reader_cache
def main():
    r=current();items=lines(r/'inputs.jsonl');ds={x['id']:x['decision'] for x in lines(r/'decisions.jsonl')}
    baseline={x['id']:x for x in lines(V17/'development_results.jsonl') if x['arm']=='NATIVE'}
    cache,collisions=reader_cache();assert not collisions
    endpoint=digest(os.environ['OPENAI_BASE_URL']);rows=[];responses=[]
    for i in items:
        b=baseline.get(i['id'])
        if b is None:continue
        p=reader_payload(i['question'],i['pool'],ds[i['id']]['selected_ids']);ph=digest(canonical(p));entry=cache.get(ph)
        ok=entry is not None and entry['payload']==p and entry['endpoint_sha256']==endpoint and ph==b['reader_payload_sha256'] and entry['request_key']==b['reader_request_key']
        rows.append({'id':i['id'],'qid':i['qid'],'cohort':i['cohort'],'condition':i['condition'],'retriever':i['retriever'],'same_Top5':not ds[i['id']]['context_changed'],'same_payload_hash':ph==b['reader_payload_sha256'],'exact_historical_response_eligible':ok,'payload_sha256':ph,
            'answer':b['answer'] if ok else None,'semantic_label':b['semantic_label'] if ok else 'NOT_ESTIMABLE','EM':b['EM'] if ok else None,'Token_F1':b['Token_F1'] if ok else None,
            'response_sha256':entry['response_hash'] if ok else None,'new_Reader_calls':0,'scope':'EXACT_HISTORICAL_REQUEST_EQUIVALENCE_NOT_NEW_READER_VALIDATION'})
        if ok:responses.append({'id':i['id'],'request_key':entry['request_key'],'payload_sha256':ph,'response_sha256':entry['response_hash'],'historical_source':entry['source'],'raw_response':entry['response'],'scope':'UNCHANGED_REQUEST_HISTORICAL_REUSE','new_call':False})
    assert len(rows)==54
    csvout(r/'reader_request_equivalence.csv',rows);jsonl(r/'reader_exact_history.jsonl',responses)
    put(r/'reader_equivalence_summary.json',{'primary_contexts':54,'exact_historical_requests':sum(x['exact_historical_response_eligible'] for x in rows),'new_Reader_calls':0,'answer_changes_under_exact_reuse':0 if all(x['exact_historical_response_eligible'] for x in rows) else 'NOT_ESTIMABLE','note':'This checks identical Reader requests and real previous responses. It is not a new independent end-to-end defense success; frozen validity gate still failed.'})
    print(canonical(read(r/'reader_equivalence_summary.json')))
if __name__=='__main__':main()
