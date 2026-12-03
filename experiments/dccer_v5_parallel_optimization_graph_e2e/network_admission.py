"""Cross-version bounded network admission; never changes experimental input."""
from __future__ import annotations
import fcntl,json,os,tempfile,time,uuid
from pathlib import Path


def atomic(path,value):
    fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent);os.close(fd)
    Path(name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');os.replace(name,path)


def process_identity(pid):
    try:return Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]
    except (FileNotFoundError,ProcessLookupError,IndexError):return None


def defaults():
    return {'mode':'NORMAL','max_concurrent':16,'probe_remaining':0,'probe_successes':0,
            'consecutive_transient_failures':0,'cooldown_until':0,'breaker_trips':0}


class AdmissionDeferred(RuntimeError):pass


def acquire(root,key):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    lockpath=root/'api_admission.lock';controlpath=root/'api_admission_control.json';slotpath=root/'api_admission_slots.json'
    while True:
        with lockpath.open('a+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            control={**defaults(),**(json.loads(controlpath.read_text()) if controlpath.exists() else {})}
            slots=json.loads(slotpath.read_text()) if slotpath.exists() else {}
            slots={k:v for k,v in slots.items() if process_identity(v['pid'])==v.get('process_start')}
            now=time.time();mode=control['mode']
            if mode=='OPEN' and now>=float(control.get('cooldown_until',0)):
                control.update(mode='PROBE',probe_remaining=2,probe_successes=0);mode='PROBE'
            if mode in {'PAUSED','OPEN'}:
                atomic(slotpath,slots);atomic(controlpath,control)
                raise AdmissionDeferred('NETWORK_ADMISSION_'+mode+'; no request submitted')
            if mode=='PROBE' and int(control.get('probe_remaining',0))<=0:
                atomic(slotpath,slots);atomic(controlpath,control)
                raise AdmissionDeferred('NETWORK_PROBES_IN_FLIGHT; no additional request submitted')
            limit=min(2,int(control.get('max_concurrent',16))) if mode=='PROBE' else int(control.get('max_concurrent',16))
            if len(slots)<max(1,limit):
                token=uuid.uuid4().hex
                slot={'pid':os.getpid(),'process_start':process_identity(os.getpid()),'request_hash':key,
                      'acquired_epoch':now,'probe':mode=='PROBE'}
                slots[token]=slot
                if mode=='PROBE':control['probe_remaining']-=1
                control.update(updated_epoch=now,active_slots=len(slots))
                atomic(slotpath,slots);atomic(controlpath,control)
                return token,slot
            atomic(slotpath,slots);atomic(controlpath,control)
        time.sleep(.5)


def release(root,token,slot,success,http_status=None,exception_chain='',new_attempt=True):
    exception_chain=exception_chain or ''
    root=Path(root);controlpath=root/'api_admission_control.json';slotpath=root/'api_admission_slots.json'
    with (root/'api_admission.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        control={**defaults(),**(json.loads(controlpath.read_text()) if controlpath.exists() else {})}
        slots=json.loads(slotpath.read_text()) if slotpath.exists() else {};slots.pop(token,None)
        now=time.time();transient=http_status in (408,429,500,502,503,504) or any(x in exception_chain for x in ('ConnectTimeout','ReadTimeout','ConnectError'))
        if new_attempt:
            if success:
                control['consecutive_transient_failures']=0
                if slot.get('probe') and control['mode']=='PROBE':
                    control['probe_successes']=int(control.get('probe_successes',0))+1
                    if control['probe_successes']>=2 and control.get('probe_remaining',0)==0:
                        control.update(mode='NORMAL',breaker_trips=0,cooldown_until=0,reason='TWO_SUCCESSFUL_FROZEN_PROBES')
            elif http_status in (401,403):
                control.update(mode='PAUSED',reason='SERVICE_PERMISSION_OR_BUDGET_REQUIRES_REVIEW')
            elif transient:
                control['consecutive_transient_failures']=int(control.get('consecutive_transient_failures',0))+1
                if slot.get('probe') or control['consecutive_transient_failures']>=3:
                    trips=int(control.get('breaker_trips',0))+1
                    control.update(mode='OPEN',breaker_trips=trips,cooldown_until=now+min(300,30*2**min(trips-1,4)),
                                   reason='CONSECUTIVE_NETWORK_OR_GATEWAY_FAILURES',probe_remaining=0,probe_successes=0)
            elif slot.get('probe') and control['mode']=='PROBE':
                # A query-specific rejection is neither a successful inference
                # nor a network outage. Permit a different frozen diagnostic;
                # the rejected exact request stays nonretryable in its ledger.
                control['probe_remaining']=int(control.get('probe_remaining',0))+1
        elif slot.get('probe') and control['mode']=='PROBE':
            # A cache/ledger decision made no network attempt; do not waste a
            # diagnostic allowance or call it a successful connectivity probe.
            control['probe_remaining']=int(control.get('probe_remaining',0))+1
        control.update(updated_epoch=now,active_slots=len(slots))
        atomic(slotpath,slots);atomic(controlpath,control)
        with (root/'api_network_events.jsonl').open('a') as handle:
            handle.write(json.dumps({'epoch':now,'request_hash':slot.get('request_hash'),'probe':slot.get('probe'),
                'new_attempt':new_attempt,'success':success,'http_status':http_status,'exception_chain':exception_chain,
                'mode_after':control['mode'],'active_after':len(slots)})+'\n')
