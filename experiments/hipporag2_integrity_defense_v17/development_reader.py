"""Execute only the pre-frozen missing development Reader contexts after finite approval."""
from common import *
from request_ledger import Requests,Closed
import fcntl,sys,re
def main(authorization):
    run=current();budget=read(run/'development_authorization_request.json');request_file=Path(budget['request_set'])
    if sha(request_file)!=budget['request_set_sha256']:raise Closed('FROZEN_READER_REQUEST_SET_CHANGED')
    a=read(authorization)
    if a.get('development_request_sha256')!=sha(run/'development_authorization_request.json'):raise Closed('DEVELOPMENT_SCOPE_HASH_MISMATCH')
    lock=(run/'development_reader.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    from openai import OpenAI
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ['OPENAI_BASE_URL'],max_retries=0,timeout=180)
    api=Requests(run,'development_reader',authorization,lambda p:client.chat.completions.create(**p).model_dump(),os.environ['OPENAI_BASE_URL'])
    rows=[]
    for ph,task in read(request_file).items():
        p=task['payload'];assert digest(canonical(p))==ph
        r,key,hit=api.ask('reader',p);visible=r['choices'][0]['message']['content'];answer=re.split(r'(?i)\banswer\s*:',visible)[-1].strip()
        rows.append({'payload_sha256':ph,'payload':p,'endpoint_sha256':api.endpoint_hash,'request_sha256':key,'response_sha256':digest(canonical(r)),
            'raw_response':r,'answer':answer,'visible_response':visible,'bindings':task['bindings'],'cache_hit':hit})
        jsonl(run/'development_reader_results.jsonl',rows);put(run/'development_reader_resource_usage.json',api.summary())
        print('DEVELOPMENT_READER',len(rows),'/',budget['unique_requests'],'cache',hit,flush=True)
    put(run/'development_reader_state.json',{'status':'COMPLETED_PENDING_SOURCE_REVIEW','unique_requests':len(rows),'at':now()})
if __name__=='__main__':main(Path(sys.argv[1]))
