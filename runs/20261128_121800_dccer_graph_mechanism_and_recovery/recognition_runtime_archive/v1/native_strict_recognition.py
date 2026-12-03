"""Strict runtime receipt/schema gate around unchanged native recognition.

No transport or retry policy is implemented here. Existing ledger clients own
submission, UNKNOWN handling and exact cache reuse. Original responses remain
untouched; new contract receipts distinguish valid empty facts from failures.
"""
from __future__ import annotations
import ast,copy,hashlib,json,re,time,uuid
from pathlib import Path

VERSION='strict-native-recognition-receipt-schema-v1-20261128'
BASE='https://api.key77qiqi.xyz/v1'
MODEL_ACTUAL={'gpt-4o-mini','gpt-4o-mini-2024-07-18'}

class RecognitionSchemaError(ValueError):pass

class RecognitionContractError(RuntimeError):
    def __init__(self,message,receipt):
        super().__init__(message);self.receipt=receipt
        self.status=receipt.get('status','RECOGNITION_CONTRACT_FAILED')
        self.request_hash=receipt.get('expected_request_hash','')
        self.retryable=self.status=='TECHNICAL_FAILURE' and receipt.get('ledger_status') not in {'UNKNOWN','RUNNING'}

def parse_recognition_response(text):
    """Parse the native field representation, retaining legitimate empty facts.

    JSON and Python-literal dictionaries are supported, including tuple
    containers accepted by native Pydantic coercion. Missing or malformed
    fields are never interpreted as an empty selection.
    """
    if not isinstance(text,str):raise RecognitionSchemaError('response is not text')
    sections=[];name=None;body=[]
    for line in text.splitlines():
        match=re.match(r'\[\[ ## (\w+) ## \]\]',line.strip())
        if match:
            sections.append((name,'\n'.join(body).strip()));name=match[1];body=[]
        else:body.append(line)
    sections.append((name,'\n'.join(body).strip()))
    values=[v for k,v in sections if k=='fact_after_filter']
    if not values:raise RecognitionSchemaError('missing fact_after_filter field')
    parsed=[]
    # Native parsing traverses all fields and retains the last successful one.
    # Reject malformed occurrences rather than silently retaining prior data.
    for value in values:
        try:
            try:data=json.loads(value)
            except json.JSONDecodeError:data=ast.literal_eval(value)
        except (ValueError,SyntaxError,TypeError) as exc:raise RecognitionSchemaError('malformed fact_after_filter value') from exc
        if not isinstance(data,dict) or 'fact' not in data:raise RecognitionSchemaError('fact_after_filter must be a dictionary containing fact')
        facts=data['fact']
        if not isinstance(facts,(list,tuple)):raise RecognitionSchemaError('fact must be a list of triples')
        if any(not isinstance(f,(list,tuple)) or len(f)!=3 or any(not isinstance(v,str) for v in f) for f in facts):
            raise RecognitionSchemaError('each fact must contain exactly three strings')
        parsed=[list(f) for f in facts]
    return parsed

def request_payload(messages,kwargs):
    value={'model':kwargs.get('model','gpt-4o-mini'),'messages':messages,'temperature':kwargs.get('temperature',0),
        'max_completion_tokens':kwargs.get('max_completion_tokens') or kwargs.get('max_tokens') or 8192}
    for k in ['seed','response_format']:
        if kwargs.get(k) is not None:value[k]=kwargs[k]
    return value

def request_hash(messages,kwargs):
    return hashlib.sha256((BASE+'\n'+json.dumps(request_payload(messages,kwargs),ensure_ascii=False,sort_keys=True,separators=(',',':'))).encode()).hexdigest()

def _ledger(client,key):
    result={};db=getattr(client,'db',None)
    if db is None:return result
    try:
        row=db.execute('select status,output_path from tasks where request_hash=?',(key,)).fetchone()
        if row:result={'ledger_status':row[0],'raw_response_path':row[1]}
        row=db.execute('select http_status,provider_request_id from attempts where request_hash=? order by attempt_id desc limit 1',(key,)).fetchone()
        if row:result.update(http_status=row[0],provider_request_id=row[1])
    except Exception as exc:result['ledger_read_error']=type(exc).__name__
    return result

def _attempt(client,messages,kwargs,call):
    key=request_hash(messages,kwargs);client.last=None
    receipt={'expected_request_hash':key,'qid':str(getattr(client,'qid','')),'condition':str(getattr(client,'condition','')),
        'stage':str(getattr(client,'stage','')),'requested_model':request_payload(messages,kwargs)['model'],'started_at':time.time()}
    try:
        value=call(messages=messages,**kwargs)
        text=value[0] if isinstance(value,(list,tuple)) and value else value
        metadata=value[1] if isinstance(value,(list,tuple)) and len(value)>1 and isinstance(value[1],dict) else {}
        request=copy.deepcopy(getattr(client,'last',None))
        receipt.update(status='HTTP_RESPONSE_RETURNED',raw_response=text,metadata=metadata,request=request,
            actual_request_hash=(request or {}).get('key',''),**_ledger(client,key))
        return value,receipt
    except Exception as exc:
        receipt.update(status='TECHNICAL_FAILURE',exception_type=type(exc).__name__,error=str(exc)[:1200],
            request=copy.deepcopy(getattr(client,'last',None)),**_ledger(client,key))
        client.recognition_attempt=receipt
        raise
    finally:
        receipt['elapsed_seconds']=time.time()-receipt['started_at'];client.recognition_attempt=receipt

class RecognitionReceiptMixin:
    """Optional first MRO class: observes existing infer, never retries it."""
    def infer(self,messages,**kwargs):
        value,receipt=_attempt(self,messages,kwargs,super().infer)
        self.recognition_attempt=receipt
        return value

StrictRecognitionMixin=RecognitionReceiptMixin
validate_recognition_response=parse_recognition_response

def _save(client,receipt,persist):
    client.strict_recognition_receipt=receipt
    if not persist or not getattr(client,'run',None):return
    folder=Path(client.run)/'recognition_contract_events';folder.mkdir(parents=True,exist_ok=True)
    path=folder/(receipt['event_id']+'.json');tmp=path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(receipt,ensure_ascii=False,indent=2,default=str)+'\n');tmp.replace(path)
    receipt['contract_receipt_path']=str(path)

def strict_graph_retrieval(rag,client,question,*,retrieval_fn=None,persist=True):
    """Invoke the old retrieval once, then require an actual successful attempt.

    Directly wrap the filter's captured callable: replacing client.infer alone
    does not change the bound method saved when DSPyFilter was constructed.
    """
    if retrieval_fn is None:
        from native_parallel_qa import native_graph_retrieval
        retrieval_fn=native_graph_retrieval
    reranker=rag.rerank_filter;old_infer=reranker.llm_infer_fn;old_parse=reranker.parse_filter
    calls=[];parses=[];event={'version':VERSION,'event_id':f'{time.time_ns()}-{uuid.uuid4().hex}',
        'qid':str(getattr(client,'qid','')),'condition':str(getattr(client,'condition','')),'question':question,
        'old_algorithm_or_prompt_changed':False,'new_API_retry_policy':False}
    def infer(messages,**kwargs):
        # Always use the explicitly supplied client; a replay client must never
        # accidentally fall through to the original network-bound callable.
        try:
            value,record=_attempt(client,messages,kwargs,client.infer);calls.append(record);return value
        except Exception:
            calls.append(copy.deepcopy(client.recognition_attempt));raise
    def parse(text):
        try:
            facts=parse_recognition_response(text);actual=old_parse(text)
            if actual!=facts:raise RecognitionSchemaError('native parser output differs from validated field')
            parses.append({'status':'VALID_SCHEMA','facts':facts});return actual
        except Exception as exc:
            parses.append({'status':'INVALID_SCHEMA','error':str(exc)[:1200]});raise
    reranker.llm_infer_fn=infer;reranker.parse_filter=parse
    caught=None;trace=None;mode=None
    try:
        trace,mode=retrieval_fn(rag,client,question)
    except Exception as exc:caught=exc
    finally:reranker.llm_infer_fn=old_infer;reranker.parse_filter=old_parse
    event['calls']=calls;event['parse_events']=parses
    if calls:event.update({k:v for k,v in calls[-1].items() if k not in {'qid','condition'}})
    status='COMPLETED_FACTS';reason=''
    if any(c.get('status')=='TECHNICAL_FAILURE' for c in calls):status='TECHNICAL_FAILURE';reason='native filter swallowed or propagated an infer failure'
    elif any(p['status']=='INVALID_SCHEMA' for p in parses):status='HTTP_SUCCESS_SCHEMA_INVALID';reason='HTTP response is not a valid recognition field'
    elif caught is not None:status='RETRIEVAL_OR_FILTER_FAILURE';reason=type(caught).__name__+':'+str(caught)
    elif not calls:
        if trace is not None and trace.get('candidate_facts')==[] and trace.get('recognition_log',{}).get('facts_before_rerank')==[]:
            status='NOT_REQUIRED_EMPTY_CANDIDATE_SET'
        else:status='RECOGNITION_CALL_NOT_OBSERVED';reason='candidate facts exist but no current infer receipt was observed'
    elif len(calls)!=1 or len(parses)!=1:status='RECOGNITION_EVENT_COUNT_INVALID';reason='expected exactly one infer and parser event'
    else:
        c=calls[0];request=c.get('request') or {};metadata=c.get('metadata') or {}
        if c['requested_model']!='gpt-4o-mini' or metadata.get('model_actual') not in MODEL_ACTUAL:
            status='MODEL_RECEIPT_INVALID';reason='requested or returned model does not match the frozen Reader family'
        elif c['expected_request_hash']!=c.get('actual_request_hash') or request.get('external_pending'):
            status='REQUEST_RECEIPT_MISMATCH';reason='current successful response lacks matching exact request hash'
        else:
            generated=parses[0]['facts'];limit=getattr(getattr(rag,'global_config',None),'linking_top_k',len(generated))
            expected=min(len(generated),limit) if limit is not None else len(generated)
            if len(trace.get('accepted_facts',[]))!=expected:
                status='FILTER_MAPPING_INCOMPLETE';reason='native fact matching silently dropped validated generated facts'
            elif generated==[]:status='COMPLETED_EMPTY_FACTS'
    event.update(status=status,reason=reason,terminal_for_exact_response=status=='HTTP_SUCCESS_SCHEMA_INVALID',
        unknown_auto_retry=False,actual_snapshot_verified=bool(calls and calls[-1].get('metadata',{}).get('model_actual')=='gpt-4o-mini-2024-07-18'))
    _save(client,event,persist)
    if status not in {'COMPLETED_FACTS','COMPLETED_EMPTY_FACTS','NOT_REQUIRED_EMPTY_CANDIDATE_SET'}:
        raise RecognitionContractError(reason,event) from caught
    # Valid empty facts may trigger the original Dense fallback. Parsing or
    # transport failures never reach the caller as a completed trace.
    trace['recognition_contract']={k:v for k,v in event.items() if k not in {'raw_response','calls','parse_events','metadata'}}
    trace['recognition_request']=copy.deepcopy(calls[-1].get('request')) if calls else None
    return trace,mode

class RawRecognitionReplay:
    """Network-free replay of an explicitly pre-frozen exact payload allowlist."""
    def __init__(self,entries,allowed_hashes,*,run=None):
        self.entries=copy.deepcopy(entries);self.allowed=frozenset(allowed_hashes)
        if not self.allowed<=set(self.entries):raise ValueError('frozen replay allowlist has missing receipts')
        for key in self.allowed:
            value=self.entries[key]
            if value.get('payload_hash')!=key:raise ValueError('replay payload hash mismatch')
            parse_recognition_response(value['text'])
        self.run=run;self.last=None;self.qid='';self.condition='';self.stage='recognition_replay';self.network_calls=0
    def infer(self,messages,**kwargs):
        key=request_hash(messages,kwargs)
        if key not in self.allowed:raise RecognitionContractError('request absent from frozen replay allowlist',{'status':'REPLAY_NOT_AUTHORIZED','expected_request_hash':key})
        value=self.entries[key];self.last={**value.get('request',{}),'key':key,'cache_hit':True,'raw_recognition_replay':True,'replay_source':value.get('source_path','')}
        return value['text'],value['metadata'],True
