"""Single fail-closed ledger. No provider credentials are inspected or serialized."""
import asyncio
from collections import Counter
from common import *

class StopRun(RuntimeError):pass

class Budget:
    def __init__(self,out,client=None,policy=None):
        self.out=out;self.policy=policy or POLICY;self.lock=asyncio.Lock()
        self.sem=asyncio.Semaphore(self.policy['concurrent']);self.client=client;self.halted=None
        self.phase='preflight';self.owner=None;self.records={}
        self.folder=out/'api_cache';self.folder.mkdir(exist_ok=True)
        self.ledger=out/'api_usage_ledger.jsonl';self.ledger.touch(exist_ok=True)
        for e in rows(self.ledger):
            if e['event']=='reserved':self.records[e['request_id']]=e.copy()
            elif e['event']=='settled':self.records[e['request_id']].update(e)
        # An interrupted reservation is charged conservatively and never re-sent.
        for r in self.records.values():
            if r['event']=='reserved':
                r.update(event='settled',status='interrupted_unknown',charged_tokens=r['reserved_tokens'],ended_at=now(),error_type='Interrupted')
                append(self.ledger,r);self.halted='Unsettled interrupted request; explicit inspection required'
            elif r['status']!='completed':self.halted='Previous request failed; automatic retry forbidden'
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

    async def __call__(self,prompt,system_prompt=None,history_messages=None,**kwargs):
        stage=kwargs.pop('_audit_stage','other')
        if stage=='extract':stage='gleaning' if history_messages else 'extraction'
        if self.phase=='query' and stage!='query_keywords':self.stop('Non-keyword query LLM call blocked')
        if stage not in {'identity','extraction','gleaning','entity_summary','relationship_summary','query_keywords'}:
            self.stop('Unexpected LLM entry point blocked: '+stage)
        messages=([{'role':'system','content':system_prompt}] if system_prompt else [])+list(history_messages or [])+[{'role':'user','content':prompt}]
        maxout=8 if stage=='identity' else min(int(kwargs.get('max_tokens') or 4000),4000)
        payload={'model':MODEL,'messages':messages,'temperature':0,'seed':42,'max_tokens':maxout}
        if kwargs.get('response_format'):payload['response_format']=kwargs['response_format']
        k=digest(payload);target=self.folder/k
        async with self.sem:
            async with self.lock:
                if self.halted:self.stop(self.halted)
                s=self.summary()
                if min(s['remaining_requests'],s['remaining_tokens_after_reservations'],s['remaining_summaries'])<=0:
                    self.stop('A hard budget cap has been reached')
                if (target/'response.json').exists():
                    r=read(target/'response.json')
                    if not r.get('valid'):self.stop('Prior response invalid; no retry')
                    append(self.ledger,{'event':'cache_hit','request_id':r['request_id'],'phase':self.phase,'owner':self.owner,'stage':stage,'model':MODEL,'prompt_sha256':k,'cache_hit':True,'network_call':False,'at':now()})
                    return r['text']
                if target.exists():self.stop('Exact request was attempted already; retry forbidden')
                # Byte bound dominates byte-BPE input tokens. No tools/images/hidden prompts are supplied.
                bound=len(json.dumps(messages,ensure_ascii=False).encode())+1024+maxout
                if bound>s['remaining_tokens_after_reservations'] or ('summary' in stage and s['remaining_summaries']<1):
                    append(self.ledger,{'event':'budget_rejection','at':now(),'stage':stage,'reserved_tokens_required':bound,'network_call':False,'prompt_sha256':k})
                    self.stop('Insufficient budget for complete worst-case request reservation')
                if self.client is None:
                    try:
                        from openai import AsyncOpenAI
                        self.client=AsyncOpenAI(max_retries=0,timeout=120.)
                    except Exception as exc:
                        write(self.out/'api_initialization_failure.json',{'error_type':type(exc).__name__,'credential_contents_accessed':False})
                        self.stop('SDK could not initialize from configured process environment')
                rid=f'r{len(self.records)+1:04d}'
                record={'event':'reserved','request_id':rid,'phase':self.phase,'owner':self.owner,'stage':stage,'model':MODEL,
                        'prompt_sha256':k,'parameters':{n:v for n,v in payload.items() if n!='messages'},'cache_hit':False,
                        'network_call':True,'reserved_tokens':bound,'started_at':now(),'status':'in_flight'}
                target.mkdir();write(target/'request.json',payload);write(target/'reservation.json',record)
                self.records[rid]=record;append(self.ledger,record);self.summary()
            artifact=None;error=None
            try:
                response=await self.client.chat.completions.create(**payload)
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
                if error:self.halted='API stopped: '+error
                self.summary()
            if error:raise StopRun(self.halted) from None
            return artifact['text']

    async def close(self):
        if self.client is not None:await self.client.close()

