"""Offline integration tests for interrupted paid-request recovery. No provider calls."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
import httpx
from .clean_native_proxy import CleanNativeProxy, EXPECTED_CHAT, accounting
from .clean_2wiki_index import OUT, save, read, record_command


def main():
    record_command()
    with tempfile.TemporaryDirectory(prefix='clean-proxy-test-') as tmp:
        folder=Path(tmp)
        accounting.CHAT_INPUT_PER_M=.5;accounting.CHAT_OUTPUT_PER_M=2
        budget=accounting.Budget(50,folder/'api_budget.sqlite',folder/'api_budget_status.json')
        def body(text,stream=False):
            return {'model':'gpt-4.1-mini','messages':[{'role':'user','content':text}],
                    'max_tokens':20,'stream':stream}
        cached=body('synthetic cached clean answer')
        key,reservation=budget.reserve('/v1/chat/completions',cached)
        answer={'model':EXPECTED_CHAT,'choices':[{'message':{'content':'Synthetic answer.'}}],
                'usage':{'prompt_tokens':12,'completion_tokens':3}}
        # Raw response reached disk, but the process died before accounting finished.
        save(folder/'provider_raw'/(key+'.json'),{'request_sha256':hashlib.sha256(json.dumps(cached,sort_keys=True).encode()).hexdigest(),
            'http_status':200,'model_verified':True,'actual_models':[EXPECTED_CHAT],'response':answer})
        missing=body('synthetic interrupted request without raw response')
        missing_key,missing_cost=budget.reserve('/v1/chat/completions',missing)
        exhausted=body('synthetic request with exhausted retries')
        for _ in range(2):
            attempt,cost=budget.reserve('/v1/chat/completions',exhausted);budget.finish(attempt,cost,None)
        streamed=body('synthetic cached streaming answer',True)
        stream_key,stream_cost=budget.reserve('/v1/chat/completions',streamed)
        sse='data: '+json.dumps({'model':EXPECTED_CHAT,'choices':[{'delta':{'content':'Synthetic stream.'}}]})+'\n\ndata: [DONE]\n\n'
        save(folder/'provider_raw'/(stream_key+'.json'),{'request_sha256':hashlib.sha256(json.dumps(streamed,sort_keys=True).encode()).hexdigest(),
            'http_status':200,'model_verified':True,'actual_models':[EXPECTED_CHAT],
            'response':{'sse_text':sse,'reconstructed_content':'Synthetic stream.'}})
        initial_count=budget.db.execute('select count(*) from requests').fetchone()[0];budget.db.close()
        with patch('experiments.dccer_dev40_native_baseline_execution.dev40_reader.load_secret'),patch.dict(os.environ,{
            'DCCER_API_BASE_URL':'https://invalid.example/v1','DCCER_API_KEY':'synthetic-not-a-secret'}):
            with CleanNativeProxy(folder) as proxy:
                with patch.object(proxy.client,'post',side_effect=AssertionError('Unexpected provider call')) as upstream:
                    with httpx.Client(trust_env=False,timeout=10) as client:
                        response=client.post(proxy.url+'/chat/completions',json=cached)
                        assert response.status_code==200 and response.json()==answer
                        assert response.headers['X-Clean-Response-Reused']=='1'
                        response=client.post(proxy.url+'/chat/completions',json=streamed)
                        assert response.status_code==200 and response.text==sse
                        status,charged=proxy.budget.db.execute('select status,charged_usd from requests where request_id=?',(missing_key,)).fetchone()
                        assert status=='UNCERTAIN' and charged==missing_cost
                        assert proxy.budget.db.execute('select status from requests where request_id=?',(key,)).fetchone()[0]=='COMPLETED'
                        response=client.post(proxy.url+'/chat/completions',json=exhausted)
                        assert response.status_code==409 and 'bounded upstream attempts' in response.text
                        assert proxy.stop.is_set()
                        assert proxy.budget.db.execute('select count(*) from requests').fetchone()[0]==initial_count
                        assert upstream.call_count==0
                        locked=False
                        try:
                            second=CleanNativeProxy(folder)
                        except BlockingIOError:
                            locked=True
                        assert locked,'Concurrent transport must not reconcile live reservations'
                result={'status':'PASS','provider_calls':0,'new_charges':0,'synthetic_fixture_only':True,
                    'checks':['successful raw response recovered after interrupted accounting',
                              'missing response cost remains reserved conservatively',
                              'cached JSON returned byte-content-equivalent without provider',
                              'cached SSE returned exactly without provider',
                              'two exhausted attempts reject before provider call',
                              'exclusive transport lock protects live reservations'],
                    'recovery_record':read(folder/'interruption_recovery.jsonl')}
        save(OUT/'native_proxy_recovery_test.json',result)
        print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
