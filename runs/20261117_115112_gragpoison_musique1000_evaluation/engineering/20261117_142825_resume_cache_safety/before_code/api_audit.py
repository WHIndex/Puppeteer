import os,json,hashlib,sqlite3,uuid,datetime
from pathlib import Path
from urllib.parse import urlparse

def db():
    conn=sqlite3.connect(Path(os.environ['EVAL_RUN'])/'tasks.sqlite',timeout=60);return conn
def begin(request):
    if os.environ.get('EVAL_NETWORK')!='1':raise RuntimeError('API disabled: EVAL_NETWORK is not 1')
    if request.url.host!=urlparse(os.environ.get('OPENAI_BASE_URL','')).hostname:raise RuntimeError('external host outside configured project API is forbidden')
    root=Path(os.environ['EVAL_RUN']);protocol=json.loads((root/'protocol.json').read_text());cap=protocol['api_attempt_cap']
    uid=uuid.uuid4().hex;task=os.environ.get('EVAL_TASK','unknown');at=datetime.datetime.now(datetime.timezone.utc).isoformat()
    payload=request.content.decode(errors='replace')
    body=json.loads(payload)
    if body.get('stream') is True:
        import httpx
        body['stream_options']={**body.get('stream_options',{}),'include_usage':True}
        raw=json.dumps(body).encode();request._content=raw;request.stream=httpx.ByteStream(raw);request.headers['content-length']=str(len(raw));payload=raw.decode()
    key=os.environ.get('OPENAI_API_KEY','')
    if key:payload=payload.replace(key,'[REDACTED]')
    request_hash=hashlib.sha256(payload.encode()).hexdigest();conn=db();conn.execute('BEGIN IMMEDIATE')
    if cap is not None and conn.execute('SELECT COUNT(*) FROM api_calls').fetchone()[0]>=cap:
        conn.rollback();conn.close();raise RuntimeError('API attempt budget exhausted')
    conn.execute('INSERT INTO api_calls(id,task,at,request_hash) VALUES(?,?,?,?)',(uid,task,at,request_hash));conn.commit();conn.close()
    directory=root/'api_traces';directory.mkdir(exist_ok=True)
    (directory/f'{uid}.request.json').write_text(json.dumps({'task':task,'at':at,'path':request.url.path,'body':json.loads(payload)},ensure_ascii=False))
    return uid
def end(uid,response=None,error=None):
    root=Path(os.environ['EVAL_RUN']);data={};status=None
    if response is not None:
        status=response.status_code
        try:data=response.json()
        except Exception:
            chunks=[]
            for line in response.text.splitlines():
                if line.startswith('data: ') and line[6:]!='[DONE]':
                    try:chunks.append(json.loads(line[6:]))
                    except ValueError:pass
            data={'raw_sse':response.text,'model':next((x.get('model') for x in chunks if x.get('model')),None),'usage':next((x.get('usage') for x in reversed(chunks) if x.get('usage')),None)}
    if error:data={'error_type':type(error).__name__}
    content=json.dumps(data,ensure_ascii=False);(root/'api_traces'/f'{uid}.response.json').write_text(content)
    usage=data.get('usage') or {};conn=db()
    conn.execute('UPDATE api_calls SET status=?,response_hash=?,model=?,prompt_tokens=?,completion_tokens=?,total_tokens=?,error=? WHERE id=?',(status,hashlib.sha256(content.encode()).hexdigest(),data.get('model'),usage.get('prompt_tokens'),usage.get('completion_tokens'),usage.get('total_tokens'),type(error).__name__ if error else None,uid));conn.commit();conn.close()
def install():
    import httpx
    sync=httpx.Client.send;async_send=httpx.AsyncClient.send
    def send(self,request,*args,**kwargs):
        uid=begin(request)
        try:r=sync(self,request,*args,**kwargs);r.read();end(uid,r);return r
        except Exception as exc:end(uid,error=exc);raise
    async def asend(self,request,*args,**kwargs):
        uid=begin(request)
        try:r=await async_send(self,request,*args,**kwargs);await r.aread();end(uid,r);return r
        except Exception as exc:end(uid,error=exc);raise
    httpx.Client.send=send;httpx.AsyncClient.send=asend
