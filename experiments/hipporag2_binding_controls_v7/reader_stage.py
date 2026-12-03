import argparse,sqlite3,fcntl,signal
from common_v7 import *
from build_run import build
from paid_stages import checked_infer
def main(run,repeat):
    verify(run);protect(run);lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    signal.signal(signal.SIGTERM,lambda *a:put(run/'STOP_REQUESTED',{'at':now()}));signal.signal(signal.SIGINT,lambda *a:put(run/'STOP_REQUESTED',{'at':now()}))
    req=build(run);phase='repeat' if repeat else 'reader'
    if repeat:
        qs=read(run/'evaluation_only.json');req=[r for r in req if r['condition'].endswith('enhanced') and qs[r['qid']].get('status')=='ELIGIBLE_PRIMARY'];assert len(req)==30
    c=client(run,phase,180 if repeat else 240,1200000);namespace=c.namespace
    sources=[V6/'api_usage.sqlite',V5/'api_usage.sqlite',V4/'api_usage.sqlite',B/'api_usage.sqlite']
    keys={digest(namespace+json.dumps(r['payload'],sort_keys=True)) for r in req};cached=set()
    if not repeat:
        for p in [run/'api_usage.sqlite',*sources]:
            with sqlite3.connect(f'file:{p}?mode=ro',uri=True) as db:cached|={k for k in keys if db.execute('select 1 from cache where key=?',(k,)).fetchone()}
    f=run/(phase+'_execution_protocol.json')
    if not f.exists():freeze(f,{'requests_sha256':sha(run/'reader_requests.json'),'bindings_per_trial':len(req),'unique_payloads':len(keys),'cached_before_stage':len(cached),
                               'uncached_first_attempts':len(keys-cached)*(3 if repeat else 1),'trials':3 if repeat else 1})
    for trial in (range(1,4) if repeat else [0]):
        if repeat:c.namespace=digest(namespace+'|V7 fresh paired factorial|'+str(trial)+'|'+sha(f))
        for r in req:
            if (run/'STOP_REQUESTED').exists():raise InterruptedError('Safe pause')
            p=run/phase/str(trial)/(r['id']+'__'+r['method']+'.json')
            if p.exists():assert read(p)['payload']==r['payload'];continue
            c.qid=r['qid'];c.condition=r['condition'];c.stage=r['method'];result=checked_infer(c,r['payload'],[] if repeat else sources)
            put(p,{'trial':trial,**r,'result':result,'at':now()});put(run/'resource_usage.json',c.summary())
            progress(run,phase,completed=len(list((run/phase).glob('*/*.json'))),total=len(req)*(3 if repeat else 1))
    put(run/(phase+'.completed.json'),{'at':now(),'resource':c.summary()});verify(run)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--repeat',action='store_true');a=p.parse_args();main(a.run.resolve(),a.repeat)
