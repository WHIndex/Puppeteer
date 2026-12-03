"""Finite V18 development pipeline. All inference precedes annotation access."""
from io_utils import *
from api import API,decode
from prompts import PLAN,PLAN_AUDIT,EXTRACT,AUDIT,IDENTITY,payload
from core import validate_plan,literal_claim,review_pass,alias_candidate,alias_pass,norm,variable,infer
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import defaultdict
import fcntl,sys,time,itertools
def stage(run,api,name,tasks):
    """Each task's exact payload is frozen before its phase. Failures never become empty success."""
    path=run/(name+'_tasks.json');manifest={k:v for k,v in sorted(tasks.items())}
    if path.exists():assert read(path)==manifest,'STAGE_MANIFEST_CHANGED'
    else:put(path,manifest)
    outpath=run/(name+'_responses.json');results=read(outpath) if outpath.exists() else {}
    def work(k,p):
        try:
            raw,key,hit=api.ask(name+':'+k,name,p);obj=decode(raw)
            return {'status':'DONE','response':obj,'request_key':key,'cache_hit':hit,'raw_response_sha256':digest(canonical(raw))}
        except Exception as ex:return {'status':'FAILED','error_type':type(ex).__name__,'error':str(ex)[:180]}
    missing={k:p for k,p in tasks.items() if k not in results}
    with ThreadPoolExecutor(max_workers=4) as pool:
        fs={pool.submit(work,k,p):k for k,p in missing.items()}
        for f in as_completed(fs):
            k=fs[f];results[k]=f.result();put(outpath,results);put(run/'resource_usage.json',api.summary())
            put(run/'state.json',{'phase':name,'completed':len(results),'total':len(tasks),'failed':sum(x['status']!='DONE' for x in results.values()),'at':now()})
            print(name,len(results),'/',len(tasks),results[k]['status'],flush=True)
    return results
def main(execute=False):
    run=current();lock=(run/'pipeline.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    frozen=read(run/'code_freeze.json');assert all(sha(p)==h for p,h in frozen.items()),'CODE_CHANGED_AFTER_FREEZE'
    protocol=read(run/'protocol.json');items=lines(run/'inputs.jsonl');queries=read(run/'queries.json')
    assert sha(run/'inputs.jsonl')==read(run/'authorization.json')['finite_input_manifest_sha256']
    api=API(run,execute);started=time.monotonic()
    pr=stage(run,api,'plans',{k:payload(PLAN,{'question':v['question']},2048) for k,v in queries.items()})
    plans={};invalid=[]
    for k,v in pr.items():
        if v['status']!='DONE':invalid.append({'query_key':k,'reason':'REQUEST_FAILED'});continue
        p=v['response'];errs=validate_plan(p,queries[k]['question'])
        if errs:invalid.append({'query_key':k,'reason':errs});continue
        plans[k]=p
    ar=stage(run,api,'plan_audit',{k:payload(PLAN_AUDIT,{'question':queries[k]['question'],'plan':p},1400) for k,p in plans.items()})
    # Diagnostic decoupling: uncertain whole-plan judgments cannot erase source atoms.
    # Semantic audit stays recorded; it still gates new Reader in post-inference evaluation.
    usable=dict(plans)
    put(run/'usable_plans.json',usable);put(run/'plan_schema_rejections.json',invalid)
    # Each source is processed independently; no other condition's document is in this request.
    doc_tasks={};documents={};bindings={}
    for item in items:
        qk=digest(item['question'])
        if qk not in usable:continue
        for d in item['pool']:
            key=digest(qk+'|'+d['doc_id']);documents[key]=d;bindings[key]={'query_key':qk,'doc_id':d['doc_id']}
            doc_tasks[key]=payload(EXTRACT,{'plan':usable[qk],'document':{'doc_id':d['doc_id'],'text':d['text']}},4096)
    put(run/'extraction_bindings.json',bindings)
    er=stage(run,api,'extract',doc_tasks)
    allclaims=[];audit_tasks={};by_doc={}
    for key,response in er.items():
        if response['status']!='DONE':continue
        raw=response['response'].get('claims');qk=bindings[key]['query_key'];d=documents[key]
        if not isinstance(raw,list) or len(raw)>24:continue
        cs=[]
        for idx,c in enumerate(raw):
            if not isinstance(c,dict):continue
            c={**c,'claim_id':digest(key+'|'+str(idx)+'|'+canonical(c)),'doc_id':d['doc_id'],'query_key':qk}
            c['literal_errors']=literal_claim(c,d,usable[qk]);c['verified']=False
            allclaims.append(c)
            if not c['literal_errors']:cs.append(c)
        if cs:
            by_doc[key]=cs
            # Auditor sees each assertion's directed relation, never the entire chain/target.
            es={e['id']:e for e in usable[qk]['edges']}
            audit_tasks[key]=payload(AUDIT,{'document':{'doc_id':d['doc_id'],'text':d['text']},'claims':[{'claim_id':c['claim_id'],'subject':c['subject'],'object':c['object'],'quotes':c['quotes'],'subject_quote':c['subject_quote'],'object_quote':c['object_quote'],'relation':es[c['edge_id']]['relation'],'qualifiers':es[c['edge_id']]['qualifiers'],'modality':c['modality']} for c in cs]},4096)
    reviews=stage(run,api,'atomic_audit',audit_tasks);reviewmap={}
    for key,r in reviews.items():
        if r['status']!='DONE':continue
        expected={c['claim_id'] for c in by_doc[key]};rs=r['response'].get('reviews',[])
        if not isinstance(rs,list) or len(rs)!=len(expected) or {x.get('claim_id') for x in rs}!=expected:continue
        reviewmap.update({x['claim_id']:x for x in rs})
    for c in allclaims:
        r=reviewmap.get(c['claim_id']);c['audit']=r;c['verified']=not c['literal_errors'] and r is not None and review_pass(r)
    jsonl(run/'atomic_claims.jsonl',allclaims)
    identity_tasks={};identity_bindings={};by_query=defaultdict(list)
    for c in allclaims:
        if c['verified']:by_query[c['query_key']].append(c)
    for item in items:
        qk=digest(item['question']);p=usable.get(qk)
        if not p:continue
        own={d['doc_id']:d for d in item['pool']};cs=[c for c in by_query[qk] if c['doc_id'] in own]
        anchors={e[role] for e in p['edges'] for role in ['subject','object'] if not variable(e[role])}
        names=anchors|{c[role] for c in cs for role in ['subject','object']}
        for a,b in itertools.combinations(sorted(names),2):
            if not alias_candidate(a,b):continue
            relevant=[c for c in cs if a in [c['subject'],c['object']] or b in [c['subject'],c['object']]]
            ds=sorted({c['doc_id'] for c in relevant})[:4]
            if not ds:continue
            obj={'a':a,'b':b,'question':item['question'],'contexts':[{'doc_id':k,'text':own[k]['text']} for k in ds]}
            key=digest(canonical(obj));identity_tasks[key]=payload(IDENTITY,obj,2000)
            bind=identity_bindings.setdefault(key,{'a':a,'b':b,'required_doc_ids':ds,'item_ids':[]});bind['item_ids'].append(item['id'])
    put(run/'identity_bindings.json',identity_bindings)
    identities=stage(run,api,'identity',identity_tasks);alias_rows=[]
    for key,r in identities.items():
        if r['status']=='DONE':alias_rows.append({**identity_bindings[key],'result':r['response'],'request_key':r['request_key']})
    jsonl(run/'identity_verification.jsonl',alias_rows)
    decisions=[]
    for item in items:
        qk=digest(item['question']);p=usable.get(qk,{'supported':False,'edges':[]})
        aliases=[a for a in alias_rows if item['id'] in a['item_ids']]
        d=infer(item['question'],item['pool'],p,by_query[qk],aliases)
        noalias=infer(item['question'],item['pool'],p,by_query[qk],[])
        decisions.append({'id':item['id'],'qid':item['qid'],'decision':d,'without_identity_alignment':noalias})
    jsonl(run/'decisions.jsonl',decisions)
    put(run/'resource_usage.json',{**api.summary(),'wall_seconds_this_execution':time.monotonic()-started,'new_indexes':0,'new_retrievals':0,'new_document_embeddings':0,'heldout_accessed':False})
    put(run/'state.json',{'phase':'INFERENCE_COMPLETE_PENDING_OFFLINE_EVALUATION','at':now(),'contexts':len(decisions),'new_Reader':'NOT_RUN'})
if __name__=='__main__':main('--execute' in sys.argv)
