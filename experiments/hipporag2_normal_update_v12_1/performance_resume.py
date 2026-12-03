"""Operational-only validation acceleration, after audited safe CPU-stage pause."""
import argparse, fcntl, inspect, json, os, signal, sqlite3, sys, traceback
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import entry
import fast_vector_validation as fast
c=entry.c


def verify_test(run):
    result=c.read(run/'fast_vector_validation_tests.json')
    assert result['status']=='PASS' and result['code_sha256']==c.sha(fast.__file__)
    assert result['full_real_related_counts']=={'chunk':11656,'entity':122795,'fact':195233}
    return result


def pause(run,pid):
    verify_test(run)
    cmd=Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
    assert b'experiments/hipporag2_normal_update_v12_1/recovery.py' in cmd
    assert b'resume-recovered' in cmd and str(run).encode() in cmd
    with sqlite3.connect('file:'+str(run/'native_tasks.sqlite')+'?mode=ro',uri=True) as db:
        running=db.execute("select key from tasks where state='RUNNING'").fetchall()
        assert running==[('index:NORMAL_RELATED',)], running
        assert db.execute("select count(*) from requests where state='IN_FLIGHT'").fetchone()[0]==0
        assert db.execute("select count(*) from recovery_attempts where state='IN_FLIGHT'").fetchone()[0]==0
    c.put(run/'validation_pause_receipt.json',{'at':c.now(),'pid':pid,'task':'index:NORMAL_RELATED',
          'reason':'Replace only the slow vector integrity checker with tested equivalent Arrow-buffer checker',
          'paid_requests_in_flight_before_signal':0,'signal':'SIGINT','force_kill':False,
          'all_results_and_cache_preserved':True,'requires_process_exit_before_resume':True})
    os.kill(pid,signal.SIGINT)
    print('SIGINT sent only to verified project CPU-validation process',pid)


def resume(run):
    tests=verify_test(run);entry.verify(run);c.RUN=run
    from native_runner import pipeline
    from recovery import RecoveryLedger
    record={'version':'V12_1_EQUIVALENT_VECTOR_AUDIT_V1','at':c.now(),
            'scientific_inputs_algorithms_prompts_or_parameters_changed':False,
            'only_change':'Read Arrow numeric buffers rather than Python lists of all floating-point elements; unchanged per-ID SHA256(content+float32 vector bytes)',
            'original_validator_source_sha256':c.digest(inspect.getsource(pipeline.vector_preservation)),
            'replacement_sha256':c.sha(fast.__file__),
            'tests_sha256':c.sha(run/'fast_vector_validation_tests.json'),
            'reference_parity_rows':1536,'full_real_vector_count':tests['full_real_related_counts'],
            'API_budgets_unchanged':True,'SDK_automatic_retries':0,
            'native_graph_rebuild_remains_unmodified':True}
    path=run/'validation_performance_protocol.json'
    if path.exists():
        previous=c.read(path)
        assert all(previous[k]==v for k,v in record.items() if k!='at')
    else:c.put(path,record)
    pipeline.vector_preservation=fast.vector_preservation
    pipeline.Ledger=RecoveryLedger
    entry.execute(run)


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['pause-validation','resume-fast-audit']);p.add_argument('--run',required=True,type=Path);p.add_argument('--pid',type=int)
    a=p.parse_args();run=a.run.resolve()
    if a.mode=='pause-validation':pause(run,a.pid);return
    before=sys.stdout,sys.stderr
    class Tee:
        def __init__(self,a,b):self.a=a;self.b=b
        def write(self,s):self.a.write(s);self.b.write(s);self.b.flush()
        def flush(self):self.a.flush();self.b.flush()
    logfile=run/'logs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_resume-fast-audit.log')
    code=0
    with logfile.open('x') as f:
        sys.stdout=Tee(before[0],f);sys.stderr=Tee(before[1],f)
        try:resume(run)
        except BaseException:traceback.print_exc();code=1
        finally:sys.stdout,sys.stderr=before
    sys.exit(code)


if __name__=='__main__':main()
