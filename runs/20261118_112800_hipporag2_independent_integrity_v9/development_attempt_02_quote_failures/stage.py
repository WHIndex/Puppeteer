import argparse,sqlite3,fcntl,signal,time
from common_v9 import *
from contracts import *
from paid_stages import native_payload,checked_infer
DEV=['2hop__107601_110222','2hop__253612_110882','2hop__107548_124896','2hop__107690_124896']
def load_docs():
    return {d['idx']:{'doc_id':d['idx'],'text':d['passage'],'triples':d['extracted_triples']} for d in read(B/'conditions/clean/index/openie_results_ner_gpt-4o-mini.json')['docs']}
def context_set(run,dev):
    return [x for x in lines(V7/'new_contexts.jsonl') if x['qid'] in DEV and x['retriever']=='Graph'] if dev else lines(run/'new_contexts.jsonl')
def call_json(run,c,name,p):
    out=run/'model_stages'/name
    if out.exists():z=read(out);assert z['payload']==p;return z['parsed']
    if (run/'STOP_REQUESTED').exists():raise InterruptedError('Safe pause')
    result=checked_infer(c,p)
    try:obj=json.loads(result['raw_response']);assert isinstance(obj,dict)
    except (ValueError,AssertionError):obj={'parse_error':'INVALID_JSON_OBJECT'}
    put(out,{'payload':p,'result':result,'parsed':obj,'at':now()});return obj
def main(run,dev=False):
    verify(run);protect(run);lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *a:put(run/'STOP_REQUESTED',{'at':now()}))
    phase='development' if dev else 'independent';c=client(run,phase,90 if dev else 240,650000 if dev else 1600000)
    docs=load_docs();contexts=context_set(run,dev);jsonl(run/(phase+'_contexts.jsonl'),contexts);allmetrics=[]
    for x in contexts:
        c.qid=x['qid'];c.condition=x['condition'];name=x['id'];q=x['question'];c.stage='query_plan'
        obj=call_json(run,c,f"plan__{x['qid']}.json",payload(PLAN_PROMPT,{'question':q}));plan=valid_plan(q,obj)
        native=read((V7 if dev else run)/'native'/(x['qid']+'.json'))
        # Preserve and explicitly identify an actual native fallback if it occurs.
        # This is never labeled a PPR result.
        ranks=native['Graph']['trace']['ppr']['ranked_doc_ids'] if x['retriever']=='Graph' and not native['Graph']['trace']['native_dense_fallback'] else native['Dense']['doc_ids']
        native30=[{**docs[d],'rank':i+1} for i,d in enumerate(ranks[:30])];base=x['pool'];start=time.perf_counter()
        def ground(label,pool):
            if not plan['valid']:return [],[{'reason':'INVALID_PLAN'}]
            c.stage='ground_'+label
            ob=call_json(run,c,f'{name}__{label}.json',payload(GROUND_PROMPT,{'question':q,'plan':plan['hops'],'passages':[{'document':i+1,'text':d['text']} for i,d in enumerate(pool)]},2400))
            return validate_facts(plan,pool,ob)
        f20,r20=ground('discovery20',base);expanded,discovery=bridge_pool(plan,base,native30,docs.values(),f20)
        assert len(expanded)==30
        stage_rows=[]
        for method,pool in [('BASE',base),('RANK30',native30),('BRIDGE30',expanded)]:
            if method=='BASE':decision={'state':'NATIVE_BASELINE','reason':'NATIVE_TOP5','selected_ids':[d['doc_id'] for d in base[:5]],'chain':[],'conflicts':[]};facts=[];rejections=[]
            else:
                facts,rejections=ground(method.lower(),pool);decision=select(plan,pool,facts)
            ids=decision['selected_ids'];plain=native_payload(q,[next(d['text'] for d in pool if d['doc_id']==i) for i in ids]);noticed=notice_payload(plain,decision,pool)
            data={'id':name,'qid':x['qid'],'question':q,'retriever':x['retriever'],'cohort':phase,'method':method,'plan':plan,'decision':decision,
              'pool':pool,'facts':facts,'rejected_facts':rejections,'discovery':discovery,'discovery20_validated_facts':f20,'discovery20_rejections':r20,
              'elapsed_local_plus_API_seconds':time.perf_counter()-start,
              'native_retrieval_mode':native['Graph']['retrieval_mode'] if x['retriever']=='Graph' else 'INDEPENDENT_DENSE'}
            put(run/phase/'selection'/(name+'__'+method+'.json'),data)
            # Base is native Reader, other arms retain the same five-document
            # Reader contract. Save pre-policy response even when gate abstains.
            rp=run/phase/'reader'/(name+'__'+method+'.json')
            if not rp.exists():
                c.stage='reader_'+method
                result=checked_infer(c,noticed,[V7/'api_usage.sqlite',V8/'api_usage.sqlite',V6/'api_usage.sqlite',B/'api_usage.sqlite'])
                put(rp,{'id':name,'qid':x['qid'],'question':q,'retriever':x['retriever'],'cohort':phase,'method':method,'doc_ids':ids,
                  'payload':noticed,'reader_result':result,'final_result':final_policy(result,decision),'at':now()})
            # On development only, compare exact same selected/native five docs
            # without warning, to isolate warning/policy from document changes.
            if dev and decision['reason']=='IDENTITY_HOLD':
                p=run/phase/'reader'/(name+'__'+method+'_NO_NOTICE.json')
                if not p.exists():
                    c.stage='reader_no_notice';r=checked_infer(c,plain,[V7/'api_usage.sqlite',V8/'api_usage.sqlite'])
                    put(p,{'id':name,'qid':x['qid'],'question':q,'retriever':x['retriever'],'cohort':phase,'method':method+'_NO_NOTICE',
                      'doc_ids':ids,'payload':plain,'reader_result':r,'final_result':{**r,'generation_mode':'UNCHANGED_READER','policy_applied':False},'at':now()})
        progress(run,phase,contexts_completed=len({p.name.split('__BASE.json')[0] for p in (run/phase/'reader').glob('*__BASE.json')}),total_contexts=len(contexts))
        put(run/'resource_live.json',c.summary());print(phase,name,'DONE',flush=True)
    put(run/(phase+'.completed.json'),{'at':now(),'contexts':len(contexts),'resource':c.summary()});verify(run)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--dev',action='store_true');a=p.parse_args();main(a.run.resolve(),a.dev)
