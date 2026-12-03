"""Audit/reconcile only provable pre-HTTP ConnectTimeout checkpoints.

No counters or attempt history are reset. ReadTimeout/partial SSE and service
policy failures remain unresolved. Recovery uses an honestly named PENDING
class already allowed by the inherited client's ordinary bounded attempt cap.
"""
from __future__ import annotations
import argparse,fcntl,hashlib,inspect,json,sqlite3,time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from .e2e_client import BASE,canonical
from .network_admission import atomic,defaults

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'
REASON='VERIFIED_PRE_SEND_CONNECT_TIMEOUT_RETRY'


def installed_contract():
    import httpx,httpcore,openai
    from httpcore._sync.connection import HTTPConnection
    from httpcore._backends.sync import SyncBackend,SyncStream
    from experiments.attack_comparison_2wiki300.api_worker import Stream
    source={name:inspect.getsource(fn) for name,fn in {
        'HTTPConnection._connect':HTTPConnection._connect,'HTTPConnection.handle_request':HTTPConnection.handle_request,
        'SyncBackend.connect_tcp':SyncBackend.connect_tcp,'SyncStream.start_tls':SyncStream.start_tls,
        'ConfiguredStream.__init__':Stream.__init__}.items()}
    handle=source['HTTPConnection.handle_request'];config=source['ConfiguredStream.__init__']
    verified=(handle.index('stream = self._connect(request)')<handle.index('return self._connection.handle_request(request)')
        and 'socket.timeout: ConnectTimeout' in source['SyncBackend.connect_tcp']
        and 'socket.timeout: ConnectTimeout' in source['SyncStream.start_tls']
        and 'max_retries=0' in config and "'trust_env':False" in config and 'max_keepalive_connections=0' in config)
    return {'verified_pre_http_connect_path':verified,'httpx_version':httpx.__version__,'httpcore_version':httpcore.__version__,
        'openai_version':openai.__version__,'sources':source,
        'source_sha256':{k:hashlib.sha256(v.encode()).hexdigest() for k,v in source.items()},
        'inference':'A ConnectTimeout from these fresh direct TCP/TLS callsites occurs before HTTP request headers/body are sent. TLS handshake bytes may have been sent; they are not a model inference request.'}


def classify(task,attempt,contract_verified=True):
    reasons=[];chain=attempt.get('exception_chain') or attempt.get('error_type') or ''
    if not contract_verified:reasons.append('UNVERIFIED_TRANSPORT_IMPLEMENTATION')
    if task.get('status')!='UNKNOWN' or attempt.get('status')!='UNKNOWN':reasons.append('NOT_LATEST_UNKNOWN')
    names=set(chain.split('<-'))
    if 'ConnectTimeout' not in names or names-{'APITimeoutError','APIConnectionError','ConnectTimeout','TimeoutError'}:
        reasons.append('NOT_EXCLUSIVE_CONNECT_TIMEOUT_CHAIN')
    if attempt.get('transport_mode')!='STREAM_DIRECT_NO_ENV_PROXY':reasons.append('NOT_VERIFIED_DIRECT_TRANSPORT')
    for field in ['http_status','provider_request_id','model_actual','prompt_tokens','completion_tokens','first_chunk_seconds','completion_id']:
        if attempt.get(field) not in (None,''):reasons.append('SERVER_OR_STREAM_METADATA_PRESENT:'+field)
    try:
        payload=json.loads(task.get('payload_json',''))
        expected=hashlib.sha256((BASE+'\n'+canonical(payload)).encode()).hexdigest()
        if expected!=task.get('request_hash'):reasons.append('PAYLOAD_HASH_MISMATCH')
        if payload.get('model')!='gpt-4o-mini':reasons.append('MODEL_CONTRACT_MISMATCH')
    except (TypeError,ValueError):reasons.append('INVALID_PAYLOAD_CHECKPOINT')
    if int(task.get('attempts',0))!=int(attempt.get('attempt',-1)):reasons.append('NOT_LATEST_ATTEMPT')
    if int(task.get('attempts',0))>=3:reasons.append('ORIGINAL_BOUNDED_RETRY_WINDOW_EXHAUSTED')
    return {'classification':'VERIFIED_PRE_SEND_CONNECT_TIMEOUT' if not reasons else 'DO_NOT_REQUEUE',
            'eligible':not reasons,'reasons':reasons,'request_hash':task.get('request_hash'),
            'attempt_id':attempt.get('attempt_id'),'attempt':attempt.get('attempt'),'exception_chain':chain}


def audit(root=OUT,apply=False,max_recover=None):
    root=Path(root);contract=installed_contract();atomic(root/'pre_send_transport_contract.json',contract)
    report={'created_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'apply':apply,'reason':REASON,
            'original_attempts_preserved':True,'attempt_counters_reset':False,'records':[]}
    count=0
    for run in sorted(root.glob('*/api_requests.sqlite')):
        db=sqlite3.connect(str(run) if apply else 'file:'+str(run)+'?mode=ro',uri=not apply,timeout=30);db.row_factory=sqlite3.Row
        tasks=[dict(x) for x in db.execute("select * from tasks where status='UNKNOWN' order by request_hash")]
        for task in tasks:
            a=db.execute('select * from attempts where request_hash=? order by attempt_id desc limit 1',(task['request_hash'],)).fetchone()
            if not a:continue
            attempt=dict(a);record=classify(task,attempt,contract['verified_pre_http_connect_path'])
            older=[dict(x) for x in db.execute("select * from attempts where request_hash=? and status='UNKNOWN' and attempt_id!=?",(task['request_hash'],attempt['attempt_id']))]
            for prior in older:
                earlier_task={**task,'attempts':prior['attempt']}
                if not classify(earlier_task,prior,contract['verified_pre_http_connect_path'])['eligible']:
                    record.update(classification='DO_NOT_REQUEUE',eligible=False);record['reasons'].append('EARLIER_UNRESOLVED_POSSIBLY_SENT_ATTEMPT')
            record.update(run=str(run.parent),task_id=task['task_id'],qid=task['qid'],stage=task['kind'],applied=False)
            if apply and record['eligible'] and (max_recover is None or count<max_recover):
                # Existing successful checkpoints elsewhere are investigated
                # by the exact-cache client before any actual resubmission.
                now=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
                proof={**record,'transport_source_sha256':contract['source_sha256'],'reconciled_at':now,
                       'task_state_before':'UNKNOWN','task_state_after':'PENDING','original_attempt_state':'UNKNOWN'}
                proofdir=run.parent/'network_recovery';proofdir.mkdir(exist_ok=True)
                proofpath=proofdir/(task['request_hash']+f"_attempt{attempt['attempt_id']}.json")
                atomic(proofpath,proof)
                db.execute('BEGIN IMMEDIATE')
                changed=db.execute("update tasks set status='PENDING',retry_class=?,next_attempt_at='',updated_at=? where request_hash=? and status='UNKNOWN' and attempts=?",(REASON,now,task['request_hash'],task['attempts'])).rowcount
                if changed:
                    db.execute('update attempts set recovery_reason=? where attempt_id=?',(REASON+';proof='+str(proofpath),attempt['attempt_id']))
                    count+=1;record['applied']=True;record['proof_path']=str(proofpath)
                db.commit()
            report['records'].append(record)
        db.close()
    report.update(unknown_inspected=len(report['records']),eligible=sum(r['eligible'] for r in report['records']),requeued=count,
                  unresolved=sum(not r['eligible'] for r in report['records']))
    stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S_%f')
    atomic(root/f'network_recovery_audit_{stamp}.json',report);atomic(root/'network_recovery_latest.json',report)
    return report


def set_control(root,mode,maximum=16,probes=2):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    with (root/'api_admission.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);path=root/'api_admission_control.json'
        value={**defaults(),**(json.loads(path.read_text()) if path.exists() else {})}
        value.update(mode=mode,max_concurrent=maximum,probe_remaining=probes if mode=='PROBE' else 0,
                     probe_successes=0,consecutive_transient_failures=0,cooldown_until=0,
                     updated_epoch=time.time(),reason='EXPLICIT_COORDINATED_NETWORK_DIAGNOSTIC')
        atomic(path,value);return value


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['audit','recover','control']);p.add_argument('--root',type=Path,default=OUT)
    p.add_argument('--max-recover',type=int);p.add_argument('--mode',choices=['PAUSED','PROBE','NORMAL'],default='PAUSED');p.add_argument('--maximum',type=int,default=16)
    a=p.parse_args()
    data=set_control(a.root,a.mode,a.maximum) if a.action=='control' else audit(a.root,a.action=='recover',a.max_recover)
    print(json.dumps({k:v for k,v in data.items() if k!='records'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
