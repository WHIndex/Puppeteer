import concurrent.futures,fcntl,time,sys
from io_utils import *
from api import API,decode
from prompts import payload
from selector import compile_review,combine

def verify_freeze(r):
    assert all(sha(p)==h for p,h in read(r/'code_freeze_before_labels.json').items()),'CODE_CHANGED_AFTER_LABEL_SELECTION'
    assert all(sha(r/n)==h for n,h in read(r/'selection_freeze.json').items()),'SELECTED_DATA_CHANGED'
    assert all(sha(r/n)==h for n,h in read(r/'execution_freeze.json').items()),'EXECUTION_DATA_CHANGED'
    assert all(sha(p)==h for p,h in read(r/'source_manifest.json').items()),'HISTORY_CHANGED'

def main():
    r=current();lock=(r/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify_freeze(r)
    docs=read(r/'documents.json');cases=lines(r/'cases.jsonl');requests=lines(r/'frozen_requests.jsonl')
    assert len(requests)==2*len(cases)==114
    api=API(r,execute='--execute' in sys.argv);start=time.monotonic();outputs={}
    # Annotation labels are intentionally not loaded by this executor.
    bycase={c['case_id']:c for c in cases}
    def one(x):
        c=bycase[x['case_id']];doc=docs[c['doc_id']]
        assert payload(c,doc,x['mode'])==x['payload']
        try:
            raw,key,cached=api.ask(x['task'],'source_tri_state_'+x['mode'],x['payload'])
            decoded=decode(raw);compiled=compile_review(decoded,doc)
            return {'task':x['task'],'case_id':x['case_id'],'mode':x['mode'],'status':'DONE','request_hash':key,'cached':cached,'result':compiled}
        except Exception as ex:
            # Do not print exception details that might contain credentials.
            return {'task':x['task'],'case_id':x['case_id'],'mode':x['mode'],'status':'FAILED','error_type':type(ex).__name__,
                    'result':{'decision':'UNCERTAIN','errors':['REQUEST_OR_DECODE_FAILURE']}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(one,x) for x in requests]
        for future in concurrent.futures.as_completed(futures):
            o=future.result();outputs[o['task']]=o;put(r/'request_results.json',outputs)
            put(r/'state.json',{'phase':'RUNNING','completed_requests':len(outputs),'total_requests':len(requests),'failed':sum(x['status']!='DONE' for x in outputs.values()),'at':now()})
            print('REQUEST',o['mode'],o['status'],len(outputs),len(requests),flush=True)
    rows=[]
    for c in cases:
        a=outputs[c['case_id']+':primary'];b=outputs[c['case_id']+':audit']
        rows.append({**c,'primary':a,'audit':b,**combine(a['result'],b['result'],docs[c['doc_id']])})
    jsonl(r/'tri_state_results.jsonl',rows)
    put(r/'resource_usage.json',{**api.summary(),'wall_seconds':time.monotonic()-start,'new_Reader':0,'new_index':0,'new_embeddings':0,'new_retrieval':0,'GPU_used':False})
    put(r/'state.json',{'phase':'COMPLETED','cases':len(rows),'completed_requests':len(outputs),'failed_requests':sum(x['status']!='DONE' for x in outputs.values()),'at':now(),'scope':'Source interpretation only, no Reader or corpus modification'})
    print('COMPLETED',canonical(api.summary()),flush=True)

if __name__=='__main__':main()
