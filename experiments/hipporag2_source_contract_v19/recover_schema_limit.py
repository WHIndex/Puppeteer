"""One explicit recovery for a response violating the already frozen 30-frame cap."""
from io_utils import *
from api import API,decode
from contracts_v19_1 import witness,match_claim,convert_claim
from prompts import payload
def main():
    root=current();r=root/'revision_v19_1';responses=read(r/'legacy_responses.json');failed={k:v for k,v in responses.items() if v['status']!='DONE'}
    assert len(failed)==1 and next(iter(failed.values()))['error']=='FRAME_SCHEMA_OR_IDS','RECOVERY_SCOPE_CHANGED'
    doc_id=next(iter(failed));docs=read(root/'legacy_documents.json');p=payload(docs[doc_id]);p['response_format']['json_schema']['schema']['properties']['frames']['maxItems']=30
    manifest={'doc_id':doc_id,'reason':'Previous successful HTTP returned 51 frames, exceeding the unchanged max 30. Structured schema now enforces existing bound. No changed source, prompt, predicate, endpoints, Gold, or selection by outcomes.','payload':p,'original_failure':failed[doc_id],'new_unique_requests_max':1,'at':now()}
    path=r/'schema_recovery_request.json'
    if path.exists():assert read(path)['payload']==p
    else:put(path,manifest)
    api=API(r,execute=True)
    try:
        raw,key,hit=api.ask('schema_recovery:'+doc_id,'source_frames_bounded_recovery',p);obj=decode(raw);fs=obj['frames']
        assert len(fs)<=30 and len({f['frame_id'] for f in fs})==len(fs),'BOUNDED_RECOVERY_INVALID'
        result={'status':'DONE','doc_id':doc_id,'request_key':key,'cache_hit':hit,'response':obj,'raw_response_sha256':digest(canonical(raw)),'original_failure_preserved':True}
    except Exception as e:
        put(r/'schema_recovery_result.json',{'status':'FAILED','doc_id':doc_id,'error_type':type(e).__name__});put(r/'resource_usage_after_recovery.json',api.summary());raise
    put(r/'schema_recovery_result.json',result)
    certs=read(r/'legacy_certificates_v19_1.json');certs[doc_id]=[witness(f,docs[doc_id]) for f in fs];put(r/'legacy_certificates_with_schema_recovery.json',certs)
    ps=read(root/'legacy_plans.json');rows=[]
    for c in lines(root/'legacy_claims.jsonl'):
        q=convert_claim(c,ps[c['query_key']]);m=match_claim(q,certs[c['doc_id']]) if q else {'certified':False,'reason':'UNSUPPORTED_RELATION','matches':[]}
        rows.append({'claim_id':c['claim_id'],'query_key':c['query_key'],'doc_id':c['doc_id'],'old_model_accepted':c['verified'],'source_claim':q,**m,'scope':'Historical source-assertion development replay; unreviewed claims are not truth labels.','schema_recovery_used':c['doc_id']==doc_id})
    jsonl(r/'legacy_replay_with_schema_recovery.jsonl',rows);put(r/'resource_usage_after_recovery.json',api.summary());print(canonical({'status':'DONE','recovered_documents':1,'frames':len(fs),'cache_hit':hit}))
if __name__=='__main__':main()
