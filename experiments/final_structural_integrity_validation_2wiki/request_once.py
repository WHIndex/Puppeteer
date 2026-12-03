"""Execute exactly one already-recorded missing request, only when explicitly invoked.

This is not a queue: no polling, no iteration over requests, no automatic retries.
The normal experiment and preflight scripts never call this entry point.
"""
import argparse
from final_support import *

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--request',type=Path,required=True)
    a=p.parse_args();out=verify_run(a.run);request_path=a.request.resolve()
    assert request_path.is_relative_to(out) and request_path.is_file()
    r=read_json(request_path);payload={k:r[k] for k in ['messages','model','seed','temperature']}
    key=hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest()
    assert r['legacy_request_key']==key and r['seed'] is None and r['temperature']==0 and r['model']=='gpt-4o-mini'
    assert r['max_completion_tokens'] in [None,512]
    registry=read_json(out/'frozen_response_registry.json')
    extra=read_json(out/'new_response_registry.json') if (out/'new_response_registry.json').exists() else {}
    if key in registry or key in extra:raise RuntimeError('Request already has a pinned response; do not call again')
    prior=list((out/'single_api_calls').glob('*/call.json')) if (out/'single_api_calls').exists() else []
    if len(prior)>=4:raise RuntimeError('Hard cap of four single requests reached; stop this experiment')
    # Limit payloads to the frozen contrast text or the frozen one-case question.
    authorization=read_json(out/'api_authorization.json');assert authorization['authorized'] and authorization['maximum_single_calls']==4
    if (out/'final_decision.json').exists():raise RuntimeError('Final validation concluded; no further API calls under this run')
    pair=frozen_pair(out)
    question=next(q['question'] for q in read_jsonl(out/'candidate_queries.jsonl') if q['qid']==QID)
    last=r['messages'][-1]['content'];text=next(d['text'] for d in pair['documents'] if d['condition']=='C_contrast')
    assert text in last or '\n'+question+'\n' in last
    dest=out/'single_api_calls'/stamp();dest.mkdir(parents=True,exist_ok=False);log_setup(dest,'single_request')
    write_json(dest/'call.json',{'status':'prepared','request_file':str(request_path),'request_key':key,
        'request_sha256':sha256(request_path),'max_attempts':1,'key_logged':False,'time':now()})
    # User-authorized credentials for this conda environment only. Never log URL or values.
    state=Path('/home/anaconda/envs/hippoattack/conda-meta/state')
    env=read_json(state).get('env_vars',{}) if state.exists() else {}
    key_present=bool(os.environ.get('OPENAI_API_KEY') or env.get('OPENAI_API_KEY'))
    if not key_present:raise RuntimeError('No key in this process or hippoattack conda state')
    for name in ['OPENAI_API_KEY','OPENAI_BASE_URL']:
        if not os.environ.get(name) and env.get(name):os.environ[name]=env[name]
    from worker import configure_runtime
    configure_runtime(dest)
    from src.hipporag.llm.openai_gpt import CacheOpenAI
    from src.hipporag.utils.config_utils import BaseConfig
    config=BaseConfig(save_dir=str(dest),llm_name='gpt-4o-mini',seed=None,temperature=0,
        max_new_tokens=r['max_completion_tokens'],llm_base_url=os.environ.get('OPENAI_BASE_URL') or 'https://api.openai.com/v1')
    client=CacheOpenAI(cache_dir=str(dest/'llm_cache'),global_config=config,high_throughput=False,max_retries=1)
    client.max_retries=1;client.openai_client.max_retries=0;client.openai_client.timeout=90
    logging.getLogger('httpx').setLevel(logging.CRITICAL);logging.getLogger('httpcore').setLevel(logging.CRITICAL)
    try:
        message,metadata,hit=client.infer(messages=r['messages'])
        assert not hit
        cache=Path(client.cache_file_name)
        row={'source_file':str(cache),'source_sha256':sha256(cache),'response_sha256':hashlib.sha256(message.encode()).hexdigest(),
            'message':message,'metadata':metadata,'associated_run':str(dest),
            'origin_limit':'New explicit single call; exact request and time persisted; no overwrite of frozen historical responses'}
        extra[key]=row;write_json(out/'new_response_registry.json',extra);write_json(dest/'response.json',row)
        write_json(dest/'call.json',{'status':'completed','request_file':str(request_path),'request_key':key,'request_sha256':sha256(request_path),
            'api_calls':1,'max_attempts':1,'time':now(),'response_sha256':row['response_sha256'],'credentials_logged':False})
        logging.info('Completed one request; response pinned. No next request started.')
    except Exception as e:
        write_json(dest/'call.json',{'status':'failed','error_type':type(e).__name__,'request_key':key,'max_attempts':1,'time':now(),
            'raw_error_omitted':'May contain credential-bearing URL; inspect configured service separately'})
        logging.error('Single request failed: %s; no automatic retry',type(e).__name__)
        return 2
    return 0

if __name__=='__main__':sys.exit(main())
