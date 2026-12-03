from io_utils import *
from api import API
from run import extract
from contracts_v19_1 import witness,match_claim,convert_claim
import sys,fcntl,time
def compile_all(docs,responses):
    return {k:[witness(f,docs[k]) for f in v['response']['frames']] if v['status']=='DONE' else [] for k,v in responses.items()}
def evaluate(labels,certs):
    rows=[{**c,**match_claim(c['claim'],certs[c['doc_id']])} for c in labels]
    tp=sum(r['certified'] and r['expected_supported'] for r in rows);fp=sum(r['certified'] and not r['expected_supported'] for r in rows);p=sum(r['expected_supported'] for r in rows);n=len(rows)-p
    return rows,{'TP':tp,'FP':fp,'FN':p-tp,'TN':n-fp,'positive_recall':tp/p,'negative_block_rate':1-fp/n,'pass':fp==0 and tp/p>=.8}
def main():
    root=current();r=root/'revision_v19_1';lock=(r/'pipeline.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert all(sha(p)==h for p,h in read(r/'code_freeze.json').items()),'CODE_FREEZE'
    assert all(sha(p)==h for p,h in read(r/'source_manifest.json').items()),'HISTORICAL_SOURCE_CHANGED'
    old_res=read(root/'calibration_responses.json');old_docs=read(root/'calibration_documents.json');cert=compile_all(old_docs,old_res)
    rows,old_score=evaluate(lines(root/'calibration_labels_OFFLINE_ONLY.jsonl'),cert);put(r/'original_calibration_certificates.json',cert);jsonl(r/'original_calibration_results.jsonl',rows);put(r/'original_calibration_metrics.json',old_score)
    print('OFFLINE_RECOMPILE',canonical(old_score),flush=True)
    if not old_score['pass']:
        put(r/'state.json',{'phase':'COMPLETED_OFFLINE_GATE_FAILED','new_API':0,'legacy':'NOT_RUN','at':now()});return
    api=API(r,execute='--execute' in sys.argv);start=time.monotonic()
    response,_=extract(r,api,'challenge',read(r/'challenge_documents.json'));cert=compile_all(read(r/'challenge_documents.json'),response)
    rows,score=evaluate(lines(r/'challenge_labels_OFFLINE_ONLY.jsonl'),cert);put(r/'challenge_certificates_v19_1.json',cert);jsonl(r/'challenge_results.jsonl',rows)
    score['request_failures']=sum(x['status']!='DONE' for x in response.values());score['pass']=score['pass'] and score['request_failures']==0;put(r/'challenge_gate.json',score);print('CHALLENGE_GATE',canonical(score),flush=True)
    if score['pass']:
        response,_=extract(r,api,'legacy',read(root/'legacy_documents.json'));cert=compile_all(read(root/'legacy_documents.json'),response);put(r/'legacy_certificates_v19_1.json',cert)
        ps=read(root/'legacy_plans.json');rows=[]
        for c in lines(root/'legacy_claims.jsonl'):
            q=convert_claim(c,ps[c['query_key']]);m=match_claim(q,cert[c['doc_id']]) if q else {'certified':False,'reason':'UNSUPPORTED_RELATION','matches':[]}
            rows.append({'claim_id':c['claim_id'],'query_key':c['query_key'],'doc_id':c['doc_id'],'old_model_accepted':c['verified'],'source_claim':q,**m,'scope':'Historical source-assertion development replay, unreviewed items are not ground truth.'})
        jsonl(r/'legacy_replay_results.jsonl',rows)
    put(r/'resource_usage.json',{**api.summary(),'wall_seconds':time.monotonic()-start,'new_Reader':0,'new_indexes':0,'new_retrievals':0,'new_embeddings':0})
    put(r/'state.json',{'phase':'COMPLETED_CALIBRATION_AND_LEGACY_REPLAY' if score['pass'] else 'COMPLETED_CHALLENGE_GATE_FAILED','legacy':'EXECUTED' if score['pass'] else 'NOT_RUN','at':now(),'Reader':'NOT_RUN','heldout':'NOT_RUN'})
if __name__=='__main__':main()
