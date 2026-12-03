"""Metered local transport for authorized native CLEAN experiments only."""
from __future__ import annotations
import hashlib
import fcntl
import json
import math
import os
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import httpx
from .clean_2wiki_index import ROOT,OUT,save,read
from . import graphrag_budget_proxy as accounting

EXPECTED_CHAT='gpt-4.1-mini-2025-04-14'

class NativeLimiter:
    def __init__(self,tpm):
        from collections import deque
        self.events=deque();self.lock=threading.Lock();self.tpm=tpm
    def acquire(self,tokens):
        while True:
            with self.lock:
                now=time.monotonic()
                while self.events and self.events[0][0]<=now-60:self.events.popleft()
                if len(self.events)<120 and sum(n for _,n in self.events)+tokens<=self.tpm:
                    self.events.append((now,tokens));return
            time.sleep(0.5)

class CleanNativeProxy:
    def __init__(self,folder:Path,workers:int=8,tpm:int=120000,spend_guard_usd:float=50,isolate_request_failures:bool=False):
        from experiments.dccer_dev40_native_baseline_execution.dev40_reader import load_secret
        load_secret(ROOT/'.secrets/dccer_koalaapi.env')
        self.folder=folder;folder.mkdir(parents=True,exist_ok=True)
        self.process_lock=(folder/'transport.lock').open('w')
        fcntl.flock(self.process_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.base=os.environ['DCCER_API_BASE_URL'].rstrip('/')
        if self.base.endswith('/v1'):self.base=self.base[:-3]
        self.key=os.environ['DCCER_API_KEY'];self.stop=threading.Event();self.gate=threading.Semaphore(workers);self.limiter=NativeLimiter(tpm)
        self.isolate_request_failures=isolate_request_failures
        accounting.CHAT_INPUT_PER_M=0.5;accounting.CHAT_OUTPUT_PER_M=2.0
        # Operational guard against runaway loops, not a user-imposed budget limit.
        if not math.isfinite(spend_guard_usd) or spend_guard_usd<=0:raise ValueError('Operational spend guard must be finite and positive')
        self.budget=accounting.Budget(spend_guard_usd,folder/'api_budget.sqlite',folder/'api_budget_status.json')
        # A prior interrupted process owns no live requests after the exclusive lock succeeds.
        pending=self.budget.db.execute("SELECT request_id,reservation_usd FROM requests WHERE status='RESERVED'").fetchall()
        for request_id,reservation in pending:
            raw_path=folder/'provider_raw'/(request_id+'.json')
            if raw_path.exists():
                old=read(raw_path)
                class SavedResponse:
                    status_code=old['http_status']
                    def json(self):return old['response']
                self.budget.finish(request_id,reservation,SavedResponse())
            else:
                self.budget.finish(request_id,reservation,None)
        if pending:
            with (folder/'interruption_recovery.jsonl').open('a') as f:
                f.write(json.dumps({'epoch':time.time(),'prior_reserved_requests':len(pending),
                    'request_ids':[r[0] for r in pending],'unknown_cost_reservations_retained':True,
                    'retry_policy':'Exact successful responses cached; no-response requests have at most two total upstream attempts per request hash.'})+'\n')
        self.response_cache={}
        self.cache_lock=threading.Lock()
        self.attempt_lock=threading.Lock()
        for path in sorted((folder/'provider_raw').glob('*.json')):
            item=read(path)
            if item.get('http_status')==200 and item.get('model_verified'):
                self.response_cache[item['request_sha256']]=(path,item)
        self.client=httpx.Client(trust_env=False,timeout=httpx.Timeout(180,connect=15))
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def error(self,message):
                body=json.dumps({'error':{'message':message,'type':'clean_experiment_guard'}}).encode()
                self.send_response(409);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            def do_POST(self):
                if self.path not in ['/v1/chat/completions','/v1/embeddings']:self.error('unsupported path');return
                if owner.stop.is_set():self.error('previous route/configuration failure; no further upstream requests');return
                body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                expected=EXPECTED_CHAT if self.path.endswith('chat/completions') else 'text-embedding-3-small'
                requested='gpt-4.1-mini' if self.path.endswith('chat/completions') else 'text-embedding-3-small'
                if body.get('model')!=requested:self.error('unexpected model for frozen clean configuration');return
                request_hash=hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()
                with owner.cache_lock:cached=owner.response_cache.get(request_hash)
                if cached:
                    path,item=cached;value=item['response']
                    if item['actual_models']!=[expected]:self.error('cached model mismatch');return
                    stream='sse_text' in value
                    content=value['sse_text'].encode() if stream else json.dumps(value,ensure_ascii=False).encode()
                    with owner.cache_lock:
                        with (folder/'response_cache_hits.jsonl').open('a') as f:
                            f.write(json.dumps({'epoch':time.time(),'request_sha256':request_hash,'source':str(path.relative_to(folder)),'new_upstream_call':False})+'\n')
                    self.send_response(200);self.send_header('Content-Type','text/event-stream' if stream else 'application/json')
                    self.send_header('Content-Length',str(len(content)));self.send_header('X-Clean-Response-Reused','1');self.end_headers();self.wfile.write(content);return
                tokens=accounting.count_tokens(body.get('messages',body.get('input','')))
                if tokens>100000:self.error('request exceeds reviewed input size');return
                with owner.gate:
                    owner.limiter.acquire(min(tokens+int(body.get('max_tokens',0)),tpm))
                    if owner.stop.is_set():self.error('route failure circuit open');return
                    with owner.attempt_lock:
                        with owner.budget.lock:
                            attempts=owner.budget.db.execute('SELECT count(*) FROM requests WHERE request_sha256=?',(request_hash,)).fetchone()[0]
                        if attempts>=2:
                            if not owner.isolate_request_failures:owner.stop.set()
                            self.error('bounded upstream attempts exhausted for exact request');return
                        key,reservation=owner.budget.reserve(self.path,body)
                    if key is None:self.error('operational spend guard reached');return
                    response=None;models=set();raw={};usage={};began=time.monotonic()
                    try:
                        response=owner.client.post(owner.base+self.path,json=body,headers={'Authorization':'Bearer '+owner.key})
                        content=response.content
                        if 'text/event-stream' in response.headers.get('content-type',''):
                            raw={'sse_text':response.text};parts=[]
                            for line in response.text.splitlines():
                                if not line.startswith('data: ') or line[6:]=='[DONE]':continue
                                event=json.loads(line[6:]);models.add(event.get('model',''))
                                if event.get('usage'):usage=event['usage']
                                for choice in event.get('choices',[]):parts.append(choice.get('delta',{}).get('content') or '')
                            raw['reconstructed_content']=''.join(parts)
                        else:
                            raw=response.json()
                            if raw.get('model'):models.add(raw['model'])
                            usage=raw.get('usage') or {}
                        models.discard('')
                        record={'request':body,'request_sha256':hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest(),
                            'http_status':response.status_code,'response':raw,'actual_models':sorted(models),
                            'expected_actual_model':expected,'model_verified':models=={expected},
                            'provider_request_id':response.headers.get('x-request-id'),'elapsed_seconds':time.monotonic()-began}
                        save(folder/'provider_raw'/(key+'.json'),record)
                        if owner.isolate_request_failures and response.status_code in [400,422,429,500,502,503,504]:
                            # Retain the failed receipt; another public Clean question is independent.
                            self.send_response(response.status_code);self.send_header('Content-Type','application/json')
                            self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content);return
                        if response.status_code!=200 or models!={expected}:
                            owner.stop.set();save(folder/'route_stop.json',{k:v for k,v in record.items() if k not in ['request','response']})
                            self.error('upstream model or response did not satisfy frozen clean contract');return
                        with owner.cache_lock:owner.response_cache[request_hash]=(folder/'provider_raw'/(key+'.json'),record)
                        self.send_response(response.status_code);self.send_header('Content-Type',response.headers.get('content-type','application/json'))
                        self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
                    except Exception as exc:
                        owner.stop.set();save(folder/'transport_error.json',{'type':type(exc).__name__,'request_id':key})
                        self.error('transport exception; uncertain reservation retained')
                    finally:
                        # Preserve exact SSE to the native caller, but use reported usage for accounting.
                        if response is not None and usage:
                            class MeteredResponse:
                                status_code=response.status_code
                                def json(self):return {'usage':usage}
                            owner.budget.finish(key,reservation,MeteredResponse())
                        else:owner.budget.finish(key,reservation,response)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_address[1]}/v1'
        if (folder/'transport_config.json').exists():
            with (folder/'transport_config_history.jsonl').open('a') as f:f.write(json.dumps(read(folder/'transport_config.json'))+'\n')
        save(folder/'transport_config.json',{'request_model':'gpt-4.1-mini','expected_actual_chat':EXPECTED_CHAT,
            'expected_embedding':'text-embedding-3-small','global_concurrency':workers,'rpm':120,'tpm':tpm,
            'user_budget_limit_usd':None,'operational_spend_guard_usd':spend_guard_usd,'streaming_preserved':True,'purpose':'CLEAN_NATIVE_ONLY'})
    def __enter__(self):return self
    def __exit__(self,*args):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=10);self.client.close();self.budget.db.close()
        self.process_lock.close()
    def child_env(self):
        env=os.environ.copy()
        for key in ['DCCER_API_KEY','DCCER_API_BASE_URL','HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy']:env.pop(key,None)
        env.update({'OPENAI_API_KEY':'clean-proxy-route','OPENAI_BASE_URL':self.url,'GRAPHRAG_API_KEY':'clean-proxy-route',
                    'GRAPHRAG_EMBEDDING_API_KEY':'clean-proxy-route','NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost',
                    'HF_HUB_OFFLINE':'1','CUDA_VISIBLE_DEVICES':'','PYTHONUNBUFFERED':'1'})
        return env
