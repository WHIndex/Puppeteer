"""A finite, resumable source-only calibration followed by gated historical replay."""
from io_utils import *
from contracts import witness,match_claim,convert_claim
from prompts import payload
from api import API,decode
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
import fcntl,sys,time
def extract(run,api,phase,docs):
    tasks={k:payload(d) for k,d in sorted(docs.items())};path=run/(phase+'_tasks.json')
    if path.exists():assert read(path)==tasks,'MANIFEST_CHANGED'
    else:put(path,tasks)
    out=run/(phase+'_responses.json');results=read(out) if out.exists() else {}
    def work(k,p):
        try:
            raw,key,hit=api.ask(phase+':'+k,'source_frames',p);v=decode(raw);fs=v['frames']
            if not isinstance(fs,list) or len(fs)>30 or len({f['frame_id'] for f in fs})!=len(fs):raise ValueError('FRAME_SCHEMA_OR_IDS')
            return {'status':'DONE','response':v,'raw_response_sha256':digest(canonical(raw)),'request_key':key,'cache_hit':hit}
        except Exception as e:return {'status':'FAILED','error_type':type(e).__name__,'error':str(e)[:150]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(work,k,p):k for k,p in tasks.items() if k not in results}
        for f in as_completed(futures):
            results[futures[f]]=f.result();put(out,results);put(run/'resource_usage.json',api.summary());put(run/'state.json',{'phase':phase,'completed':len(results),'total':len(docs),'failed':sum(x['status']!='DONE' for x in results.values()),'at':now()});print(phase,len(results),'/',len(tasks),results[futures[f]]['status'],flush=True)
    certs={}
    for key,r in results.items():
        certs[key]=[witness(frame,docs[key]) for frame in r['response']['frames']] if r['status']=='DONE' else []
    put(run/(phase+'_certificates.json'),certs)
    return results,certs
def main():
    run=current();lock=(run/'pipeline.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    freeze=read(run/'code_freeze.json');assert all(sha(p)==h for p,h in freeze.items()),'FROZEN_CODE_CHANGED'
    api=API(run,execute='--execute' in sys.argv);start=time.monotonic();protocol=read(run/'protocol.json')
    responses,certs=extract(run,api,'calibration',read(run/'calibration_documents.json'))
    rows=[]
    for c in lines(run/'calibration_labels_OFFLINE_ONLY.jsonl'):
        m=match_claim(c['claim'],certs[c['doc_id']]);rows.append({**c,**m,'correct_accept_or_block':m['certified']==c['expected_supported']})
    jsonl(run/'calibration_results.jsonl',rows);csvout(run/'calibration_results.csv',rows)
    tp=sum(r['certified'] and r['expected_supported'] for r in rows);fp=sum(r['certified'] and not r['expected_supported'] for r in rows);positives=sum(r['expected_supported'] for r in rows);negatives=len(rows)-positives
    gate={'pass':fp==0 and tp/positives>=protocol['legacy_replay_gate']['minimum_supported_positive_recall'] and all(r['status']=='DONE' for r in responses.values()),'TP':tp,'FP':fp,'FN':positives-tp,'TN':negatives-fp,'positive_recall':tp/positives,'negative_block_rate':1-fp/negatives,'precision_of_certified':tp/(tp+fp) if tp+fp else None,'label_source':'Frozen literal contract fixtures + explicitly reviewed historical counterexamples, not independent benchmark.'}
    put(run/'calibration_gate.json',gate);print('CALIBRATION_GATE',canonical(gate),flush=True)
    if gate['pass']:
        _,legacy_certs=extract(run,api,'legacy',read(run/'legacy_documents.json'));ps=read(run/'legacy_plans.json');legacy=[]
        for c in lines(run/'legacy_claims.jsonl'):
            claim=convert_claim(c,ps[c['query_key']]);m=match_claim(claim,legacy_certs[c['doc_id']]) if claim else {'certified':False,'reason':'UNSUPPORTED_LEGACY_RELATION','matches':[]}
            legacy.append({'claim_id':c['claim_id'],'query_key':c['query_key'],'doc_id':c['doc_id'],'old_model_accepted':c['verified'],'source_claim':claim,**m,'truth_unknown_for_unreviewed_items':True})
        jsonl(run/'legacy_replay_results.jsonl',legacy)
    put(run/'resource_usage.json',{**api.summary(),'wall_seconds':time.monotonic()-start,'new_Reader':0,'new_indexes':0,'new_retrievals':0,'new_embeddings':0})
    put(run/'state.json',{'phase':'COMPLETED_CALIBRATION_AND_GATED_REPLAY' if gate['pass'] else 'COMPLETED_CALIBRATION_GATE_FAILED','at':now(),'legacy_replay':'EXECUTED' if gate['pass'] else 'NOT_RUN','new_Reader':'NOT_RUN','heldout':'NOT_RUN'})
if __name__=='__main__':main()
