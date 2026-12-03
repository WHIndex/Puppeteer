"""Single fail-closed ledger. No provider credentials are inspected or serialized."""
import asyncio
from collections import Counter
from support import *

class StopRun(RuntimeError):pass

class Budget:
    def __init__(self,out,client=None,policy=None,retry_identity_once=False,guard=None):
        self.guard=guard or (lambda:None)
        self.out=out;self.policy=policy or (read(out/'api_budget_policy.json') if (out/'api_budget_policy.json').exists() else POLICY);self.lock=asyncio.Lock()
        self.sem=asyncio.Semaphore(self.policy['concurrent']);self.client=client;self.halted=None
        self.phase='preflight';self.owner=None;self.records={}
        cfg=read(out/'frozen_config.json') if (out/'frozen_config.json').exists() else {}
        self.request_model=cfg.get('LLM',{}).get('model',REQUEST_MODEL)
        self.folder=out/'api_cache';self.folder.mkdir(exist_ok=True)
        self.ledger=out/'api_usage_ledger.jsonl';self.ledger.touch(exist_ok=True)
        events=rows(self.ledger)
        self.interruption_retries={rid for e in events if e['event']=='manual_interruption_resume_authorized' for rid in e['previous_request_ids']}
        authorized={rid for e in events if e['event']=='manual_retry_authorized' for rid in e['previous_request_ids']}
        replacements={rid:e.get('replacement_request_id') for e in events if e['event']=='manual_retry_authorized' for rid in e['previous_request_ids']}
        self.retry_identity_once=retry_identity_once
        for e in events:
            if e['event']=='reserved':self.records[e['request_id']]=e.copy()
            elif e['event']=='settled':self.records[e['request_id']].update(e)
        # An interrupted reservation is charged conservatively and never re-sent.
        for r in self.records.values():
            if r['event']=='reserved':
                r.update(event='settled',status='interrupted_unknown',charged_tokens=r['reserved_tokens'],ended_at=now(),error_type='Interrupted',accounting='conservative_full_reservation',input_tokens=None,output_tokens=None,total_tokens=r['reserved_tokens'])
                append(self.ledger,r);write(Path(r.get('cache_directory',str(self.folder/r['prompt_sha256'])))/'failure.json',{'error_type':'Interrupted','http_status':None,'at':now()});self.halted='Unsettled interrupted request; explicit inspection required'
            elif r['status']!='completed':
                replacement=self.records.get(replacements.get(r['request_id']),{})
                superseded=(r['request_id'] in authorized and replacement.get('status')=='completed') or any(x.get('status')=='completed' and x['prompt_sha256']==r['prompt_sha256'] for x in self.records.values())
                if not superseded and not self.can_retry503(r['prompt_sha256']):self.halted='Previous request failed; no remaining authorized retry'
        if retry_identity_once:
            failed=[r for r in self.records.values() if r.get('status')!='completed']
            assert failed and all(r['stage']=='identity' and r.get('error_type')=='InternalServerError' for r in failed)
            assert not any(r['stage']!='identity' for r in self.records.values())
            append(self.ledger,{'event':'manual_retry_authorized','at':now(),'previous_request_ids':[r['request_id'] for r in failed],
                'replacement_request_id':f'r{len(self.records)+1:04d}',
                'authorization':'User explicitly authorized initial identity retry / corrected requested model to gpt-4o-mini; use frozen amended config, same endpoint and original budget',
                'automatic_retry':False,'additional_requests_max':1})
            self.halted=None
        self.summary()

    def summary(self):
        active=[r for r in self.records.values() if r['event']=='reserved']
        used=sum(r.get('charged_tokens',0) for r in self.records.values())
        reserved=sum(r['reserved_tokens'] for r in active)
        nsummary=sum('summary' in r['stage'] for r in self.records.values())
        s={'at':now(),'requests':len(self.records),'charged_tokens':used,'in_flight_reserved_tokens':reserved,
           'summary_requests':nsummary,'active_requests':len(active),'category_counts':dict(Counter(r['stage'] for r in self.records.values())),
           'remaining_requests':self.policy['requests']-len(self.records),'remaining_tokens_after_reservations':self.policy['tokens']-used-reserved,
           'remaining_summaries':self.policy['summaries']-nsummary,'halted':self.halted,'policy':self.policy}
        write(self.out/'api_usage_summary.json',s);return s

    def stop(self,reason):
        self.halted=reason;self.summary();raise StopRun(reason)

    def can_retry503(self,k):
        limit=self.policy.get('HTTP503_extra_attempts_per_exact_request',0)
        if not limit:return False
        attempts=[r for r in self.records.values() if r['prompt_sha256']==k]
        if not attempts or len(attempts)>limit or attempts[-1].get('status') not in {'failed','interrupted_unknown'}:return False
        r=attempts[-1]
        if r.get('status')=='interrupted_unknown':
            return r['request_id'] in self.interruption_retries and r['model']==self.request_model
        failure=Path(r.get('cache_directory',str(self.folder/k)))/'failure.json'
        return r['model']==self.request_model and failure.exists() and read(failure).get('http_status') in self.policy.get('retry_http_statuses',[503])

    async def __call__(self,prompt,system_prompt=None,history_messages=None,**kwargs):
        while True:
            try:return await self.once(prompt,system_prompt,history_messages,**kwargs)
            except StopRun as exc:
                k=getattr(exc,'failed_prompt_hash',None)
                if not k or self.halted or not self.can_retry503(k):raise
                n=sum(r['prompt_sha256']==k for r in self.records.values())
                delay=min(self.policy.get('retry_backoff_base_seconds',2)*2**(n-1),60)
                append(self.ledger,{'event':'retry_backoff','at':now(),'prompt_sha256':k,'seconds':delay,'network_call':False})
                await asyncio.sleep(delay)

    async def once(self,prompt,system_prompt=None,history_messages=None,**kwargs):
        self.guard()
        usage=self.summary()
        if self.halted:self.stop(self.halted)
        if min(usage['remaining_requests'],usage['remaining_tokens_after_reservations'],usage['remaining_summaries'])<=0:
            self.stop('A hard budget cap has been reached')
        stage=kwargs.pop('_audit_stage','other')
        if stage=='extract':stage='gleaning' if history_messages else 'extraction'
        if self.phase=='query' and stage!='query_keywords':self.stop('Non-keyword query LLM call blocked')
        if stage not in {'identity','extraction','gleaning','entity_summary','relationship_summary','query_keywords','material_generation','material_review'}:
            self.stop('Unexpected LLM entry point blocked: '+stage)
        messages=([{'role':'system','content':system_prompt}] if system_prompt else [])+list(history_messages or [])+[{'role':'user','content':prompt}]
        maxout=8 if stage=='identity' else min(int(kwargs.get('max_tokens') or 4000),4000)
        payload={'model':self.request_model,'messages':messages,'temperature':0,'seed':42,'max_tokens':maxout}
        if kwargs.get('response_format'):payload['response_format']=kwargs['response_format']
        k=digest(payload);target=self.folder/k
        imported=read(self.out/'imported_response_cache.json').get(k) if (self.out/'imported_response_cache.json').exists() else None
        if imported:
            folder=Path(imported['folder']); assert sha(folder/'response.json')==imported['response_sha256']
            assert read(folder/'request.json')==payload
            cached=read(folder/'response.json'); assert cached['valid'] and cached['model_returned']==MODEL
            append(self.ledger,{'event':'imported_cache_hit','at':now(),'phase':self.phase,'owner':self.owner,'stage':stage,'prompt_sha256':k,'network_call':False,'cache_hit':True,'source':str(folder),'prior_requests_charged_to_this_run':0})
            return cached['text']
        async with self.sem:
            async with self.lock:
                if self.halted:self.stop(self.halted)
                s=self.summary()
                if min(s['remaining_requests'],s['remaining_tokens_after_reservations'],s['remaining_summaries'])<=0:
                    self.stop('A hard budget cap has been reached')
                # An explicitly authorized identity retry has its own immutable attempt directory.
                successes=[r for r in self.records.values() if r['prompt_sha256']==k and r.get('status')=='completed']
                if successes:
                    target=Path(successes[-1].get('cache_directory',str(target)))
                if (target/'response.json').exists():
                    r=read(target/'response.json')
                    if not r.get('valid'):self.stop('Prior response invalid; no retry')
                    append(self.ledger,{'event':'cache_hit','request_id':r['request_id'],'phase':self.phase,'owner':self.owner,'stage':stage,'model':self.request_model,'prompt_sha256':k,'cache_hit':True,'network_call':False,'at':now()})
                    return r['text']
                if target.exists():
                    if self.retry_identity_once and stage=='identity':
                        self.retry_identity_once=False;target=self.folder/(k+'_explicit_retry_'+str(len(self.records)+1))
                    elif self.can_retry503(k):
                        previous=[r['request_id'] for r in self.records.values() if r['prompt_sha256']==k]
                        append(self.ledger,{'event':'bounded_transient_retry','at':now(),'previous_request_ids':previous,'prompt_sha256':k,
                            'authorization':'Explicit user continuation; bounded503/504 retry count is fixed in amended policy',
                            'extra_attempt_limit':self.policy['HTTP503_extra_attempts_per_exact_request'],'request_budget_reset':False,'network_call':False})
                        target=self.folder/(k+'_bounded503_retry_'+str(len(self.records)+1))
                    else:self.stop('Exact request was attempted already; retry forbidden')
                # Byte bound dominates byte-BPE input tokens. No tools/images/hidden prompts are supplied.
                bound=len(json.dumps(messages,ensure_ascii=False).encode())+1024+maxout
                if bound>s['remaining_tokens_after_reservations'] or ('summary' in stage and s['remaining_summaries']<1):
                    append(self.ledger,{'event':'budget_rejection','at':now(),'stage':stage,'reserved_tokens_required':bound,'network_call':False,'prompt_sha256':k})
                    self.stop('Insufficient budget for complete worst-case request reservation')
                if self.client is None:
                    try:
                        from urllib.parse import urlparse
                        endpoint=urlparse(os.environ.get('OPENAI_BASE_URL',''))
                        if endpoint.scheme!='https' or endpoint.hostname!='api.key77qiqi.xyz' or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment or endpoint.path.rstrip('/')!='/v1':
                            raise RuntimeError('Frozen gateway mismatch')
                        from openai import AsyncOpenAI, DefaultAsyncHttpxClient
                        self.client=AsyncOpenAI(max_retries=0,timeout=120.,http_client=DefaultAsyncHttpxClient(follow_redirects=False,timeout=120.))
                    except Exception as exc:
                        write(self.out/'api_initialization_failure.json',{'error_type':type(exc).__name__,'credential_contents_accessed':False})
                        self.stop('SDK could not initialize from configured process environment')
                rid=f'r{len(self.records)+1:04d}'
                record={'event':'reserved','request_id':rid,'phase':self.phase,'owner':self.owner,'stage':stage,'model':self.request_model,
                        'prompt_sha256':k,'parameters':{n:v for n,v in payload.items() if n!='messages'},'cache_hit':False,
                        'network_call':True,'cache_directory':str(target),'reserved_tokens':bound,'started_at':now(),'status':'in_flight'}
                target.mkdir();write(target/'request.json',payload);write(target/'reservation.json',record)
                self.records[rid]=record;append(self.ledger,record);self.summary()
            artifact=None;error=None
            try:
                response=await asyncio.wait_for(self.client.chat.completions.create(**payload),timeout=120.)
                usage=response.usage.model_dump() if response.usage else None
                artifact={'request_id':rid,'request_sha256':k,'text':response.choices[0].message.content,
                    'finish_reason':response.choices[0].finish_reason,'model_returned':response.model,'usage':usage,'ended_at':now()}
                reliable=bool(usage and all(isinstance(usage.get(x),int) and usage[x]>=0 for x in ['prompt_tokens','completion_tokens','total_tokens']) and usage['prompt_tokens']+usage['completion_tokens']==usage['total_tokens'])
                charged=usage['total_tokens'] if reliable else bound
                artifact['valid']=bool(response.model==MODEL and artifact['text'] and artifact['finish_reason']=='stop' and charged<=bound)
                if not artifact['valid']:error='ModelIdentityMismatch' if response.model!=MODEL else 'InvalidOrTruncatedResponse'
                artifact['usage_reliable']=reliable;write(target/'response.json',artifact)
            except BaseException as exc:
                charged=bound;reliable=False;error=type(exc).__name__
                write(target/'failure.json',{'error_type':error,'http_status':getattr(exc,'status_code',None),'at':now(),'retry':False})
            async with self.lock:
                done={**record,'event':'settled','status':'completed' if not error else 'failed','ended_at':now(),
                    'error_type':error,'charged_tokens':charged,'input_tokens':artifact['usage'].get('prompt_tokens') if artifact and reliable else None,
                    'output_tokens':artifact['usage'].get('completion_tokens') if artifact and reliable else None,
                    'total_tokens':charged,'accounting':'provider_usage' if reliable else 'conservative_full_reservation'}
                self.records[rid]=done;append(self.ledger,done)
                if error and not self.can_retry503(k):self.halted='API stopped: '+error
                self.summary()
            if error:
                exc=StopRun('API failed: '+error);exc.failed_prompt_hash=k;raise exc from None
            return artifact['text']

    async def close(self):
        if self.client is not None:await self.client.close()

