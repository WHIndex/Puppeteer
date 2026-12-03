import argparse,sqlite3,fcntl,signal
from common import *
from build import build
from paid_stages import checked_infer
def main(run):
    verify(run);protect(run);lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *a:put(run/'STOP_REQUESTED',{'at':now()}))
    req=build(run);c=client(run,'reader',240,1400000);sources=[V7/'api_usage.sqlite',V6/'api_usage.sqlite',V5/'api_usage.sqlite',V4/'api_usage.sqlite',B/'api_usage.sqlite']
    keys={digest(c.namespace+json.dumps(x['payload'],sort_keys=True)) for x in req};cached=set()
    for p in (run/'api_usage.sqlite',*sources):
        with sqlite3.connect(f'file:{p}?mode=ro',uri=True) as db:cached|={k for k in keys if db.execute('select 1 from cache where key=?',(k,)).fetchone()}
    f=run/'reader_execution_protocol.json'
    if not f.exists():freeze(f,{'bindings':len(req),'unique_payloads':len(keys),'cached_before_stage':len(cached),'uncached_first_attempts':len(keys-cached),
      'input_bytes_uncached':sum(len(json.dumps(r['payload']['messages'],ensure_ascii=False).encode()) for r in {digest(c.namespace+json.dumps(x['payload'],sort_keys=True)):x for x in req}.values() if digest(c.namespace+json.dumps(r['payload'],sort_keys=True)) not in cached),
      'retry_limit':3,'requests_sha256':sha(run/'reader_requests.json')})
    for r in req:
        if (run/'STOP_REQUESTED').exists():raise InterruptedError('Safe pause')
        p=run/'reader'/(r['id']+'__'+r['method']+'__'+r['reader']+'.json')
        if p.exists():assert read(p)['payload']==r['payload'];continue
        c.qid=r['qid'];c.condition=r['condition'];c.stage=r['method']+'_'+r['reader'];result=checked_infer(c,r['payload'],sources)
        put(p,{**r,'result':result,'at':now()});progress(run,'READER',completed=len(list((run/'reader').glob('*.json'))),total=len(req))
    put(run/'reader.completed.json',{'at':now(),'resource':c.summary()});verify(run)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
