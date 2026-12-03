"""One-process resumable V2 native/Reader/confirmation pipeline for nohup."""
import argparse
import csv
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path

from prepare import ROOT, dump, now, sha

HERE=Path(__file__).resolve().parent
PY=Path('/home/anaconda/envs/hippoattack/bin/python')


def lines(p):return [json.loads(s) for s in p.read_text().splitlines() if s] if p.exists() else []


class Pipeline:
    def __init__(self,run):
        self.run=run
        self.queue=json.loads((run/'native_update_queue.json').read_text())['cells']
        self.status=run/'pipeline_status.json'
        self.lock=(run/'pipeline.lock').open('a+')

    def counts(self):
        native={c:sum((self.run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists()
                      for x in self.queue if x['cohort']==c) for c in ('development','confirmation')}
        total={c:sum(x['cohort']==c for x in self.queue) for c in ('development','confirmation')}
        raw=lines(self.run/'reader_raw_outputs.jsonl')
        first={(x['cohort'],x['input_hash']) for x in raw if x['output_index']==1}
        reader={c:{'first_complete':sum((c,x['input_hash']) in first for x in lines(self.run/f'reader_inputs_{c}.jsonl')),
                   'unique_inputs':len(lines(self.run/f'reader_inputs_{c}.jsonl'))} for c in ('development','confirmation')}
        return {'native_complete':native,'native_total':total,'reader':reader,'reader_raw_outputs':len(raw)}

    def checkpoint(self,stage,status,log=None,error=None):
        payload={'at':now(),'stage':stage,'status':status,'counts':self.counts(),
                 'latest_stage_log':str(log) if log else None,'error':error}
        tmp=self.status.with_suffix('.json.tmp');dump(tmp,payload);tmp.replace(self.status)
        print(json.dumps({'at':payload['at'],'stage':stage,'status':status,
                          'counts':payload['counts'],'log':payload['latest_stage_log']},ensure_ascii=False),flush=True)

    def acquire(self):
        try:fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('Pipeline already running for this run directory')

    def assert_no_workers(self):
        processes=subprocess.check_output(['ps','-eo','args'],text=True)
        for command in processes.splitlines():
            if str(self.run) in command and any(name in command for name in
                    ('run_native_updates.py','native_index_extended.py','native_query_extended.py','run_reader.py')):
                raise RuntimeError('Another experiment worker is still running for this run')

    def check(self):
        assert PY.is_file()
        assert self.run.parent==ROOT/'runs'
        assert (self.run/'native_cases').is_symlink()
        assert (self.run/'interruption_recovery.json').exists()
        assert (self.run/'attack_queries.jsonl').is_file()
        assert (self.run/'combined_api_budget.json').is_file()
        assert (self.run/'base_graph_equivalence.json').is_file()
        assert (self.run/'native_update_freeze_manifest.json').is_file()
        assert len(self.queue)==54
        self.assert_no_workers()
        assert not any((self.run/'native_cases'/x['qid']/x['arm']).exists() and
                       json.loads((self.run/'native_cases'/x['qid']/x['arm']/'status.json').read_text())['status']!='index_completed_valid'
                       for x in self.queue if (self.run/'native_cases'/x['qid']/x['arm']/'status.json').exists())
        frozen=json.loads((self.run/'native_update_freeze_manifest.json').read_text())
        for name,digest in frozen['files'].items():assert sha(self.run/name)==digest,name
        for path,digest in frozen['documents'].items():assert sha(path)==digest,path
        from subprocess import run
        result=run([str(PY),'-B','-m','compileall','-q',str(HERE)],cwd=ROOT)
        assert result.returncode==0
        # Compilation does not execute imports. Smoke-test every stage entry
        # before resuming expensive native work or making API calls.
        for name in ('run_native_updates.py','prepare_reader_inputs.py','run_reader.py',
                     'evaluate_attack.py','source_cluster_sensitivity.py',
                     'analyze_mechanisms.py','build_review_packet.py',
                     'freeze_algorithm.py','generate_report.py','validate_independence.py'):
            probe=run([str(PY),'-B',str(HERE/name),'--help'],cwd=ROOT,
                      stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
            if probe.returncode:
                raise RuntimeError(f'Stage import preflight failed: {name}: {probe.stderr.strip()}')
        assert shutil.disk_usage(self.run).free>=10*(1<<30)
        assert shutil.disk_usage('/tmp').free>=14*(1<<30)
        return self.counts()

    def recover_partial(self):
        """On a restarted nohup, preserve dead partial attempts before exact retry."""
        with sqlite3.connect(self.run/'api_usage.sqlite') as db:
            active=db.execute("select count(*) from attempts where status='in_flight'").fetchone()[0]
        if active:
            sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
            from ledger import Ledger
            ids=Ledger(self.run/'api_usage.sqlite').reconcile_interrupted()
            self.checkpoint('reconcile_interrupted_api','completed',error=f'conservatively charged attempts {ids}')
        scratch=Path(json.loads((self.run/'storage_plan.json').read_text())['scratch']).resolve()
        stamp=datetime.now().astimezone().strftime('%Y%m%d_%H%M%S')
        recovered=[]
        for cell in self.queue:
            qid,arm=cell['qid'],cell['arm']
            archive=self.run/'archived_native_cases'/qid/arm
            if (archive/'archive_manifest.json').exists():continue
            if archive.exists():
                destination=self.run/'interrupted_archives'/f'{stamp}_{qid}_{arm}'
                destination.parent.mkdir(exist_ok=True)
                assert not destination.exists()
                shutil.move(str(archive),str(destination))
                recovered.append({'qid':qid,'arm':arm,'partial_archive_preserved':str(destination)})
            target=self.run/'native_cases'/qid/arm
            if not target.exists():continue
            status=target/'status.json'
            state=json.loads(status.read_text())['status'] if status.exists() else 'missing_status'
            if state=='index_completed_valid':
                query=target/'query'
                if query.exists():
                    qstatus=query/'status.json'
                    qstate=json.loads(qstatus.read_text())['status'] if qstatus.exists() else 'missing_status'
                    if qstate!='completed_valid':
                        destination=scratch/'interrupted_attempts'/f'{stamp}_{qid}_{arm}_query'
                        destination.parent.mkdir(exist_ok=True);assert not destination.exists()
                        shutil.move(str(query),str(destination))
                        recovered.append({'qid':qid,'arm':arm,'query_state':qstate,
                                          'partial_query_preserved':str(destination)})
            else:
                destination=scratch/'interrupted_attempts'/f'{stamp}_{qid}_{arm}_index'
                destination.parent.mkdir(exist_ok=True);assert not destination.exists()
                shutil.move(str(target),str(destination))
                recovered.append({'qid':qid,'arm':arm,'index_state':state,
                                  'partial_index_preserved':str(destination)})
        if recovered:
            path=self.run/f'{stamp}_pipeline_recovery.json'
            dump(path,{'at':now(),'status':'partial_attempts_preserved_for_exact_frozen_retry',
                       'recovered':recovered,'queue_sha256':sha(self.run/'native_update_queue.json')})
            self.checkpoint('partial_recovery','completed',path)

    def stage(self,name,script,*args,uses_api=False):
        if uses_api and not os.getenv('OPENAI_API_KEY'):raise RuntimeError('OPENAI_API_KEY missing in pipeline process')
        if shutil.disk_usage(self.run).free<10*(1<<30):raise RuntimeError('Persistent disk reserve below 10GiB')
        stamp=datetime.now().astimezone().strftime('%Y%m%d_%H%M%S')
        log=self.run/f'{stamp}_pipeline_{name}.log'
        cmd=[str(PY),'-B','-u',str(script),'--run',str(self.run),*args]
        self.checkpoint(name,'running',log)
        with log.open('w') as f:
            f.write('Command: '+' '.join(cmd)+'\n');f.flush()
            code=subprocess.run(cmd,cwd=ROOT,env=os.environ.copy(),stdout=f,stderr=subprocess.STDOUT).returncode
        if code!=0:
            self.checkpoint(name,'failed',log,f'exit={code}')
            raise RuntimeError(f'{name} failed with exit={code}; see {log}')
        self.checkpoint(name,'completed',log)

    def complete_native(self,cohort):
        c=self.counts()
        return c['native_complete'][cohort]==c['native_total'][cohort]

    def complete_reader_initial(self,cohort):
        c=self.counts()['reader'][cohort]
        return c['unique_inputs']>0 and c['first_complete']==c['unique_inputs']

    def evaluate(self):
        self.stage('evaluate',HERE/'evaluate_attack.py')
        self.stage('source_cluster',HERE/'source_cluster_sensitivity.py')
        self.stage('mechanism_observations',HERE/'analyze_mechanisms.py')
        self.stage('review_packet',HERE/'build_review_packet.py')

    def execute(self):
        self.acquire()
        self.assert_no_workers()
        self.recover_partial()
        self.check()
        self.checkpoint('startup','completed')
        if not self.complete_native('development'):
            self.stage('development_native',HERE/'run_native_updates.py','--cohort','development',uses_api=True)
        assert self.complete_native('development')
        if not (self.run/'reader_inputs_development.jsonl').exists():
            self.stage('development_reader_freeze',HERE/'prepare_reader_inputs.py','--cohort','development')
        if not self.complete_reader_initial('development'):
            self.stage('development_reader_initial',HERE/'run_reader.py','--cohort','development','--phase','initial',uses_api=True)
        assert self.complete_reader_initial('development')
        self.stage('development_reader_repeats',HERE/'run_reader.py','--cohort','development','--phase','repeats',uses_api=True)
        self.evaluate()
        if not (self.run/'attack_algorithm_frozen.json').exists():
            self.stage('algorithm_freeze',HERE/'freeze_algorithm.py')
        assert json.loads((self.run/'attack_algorithm_frozen.json').read_text())['status']=='frozen_after_development_before_confirmation'
        if not self.complete_native('confirmation'):
            self.stage('confirmation_native',HERE/'run_native_updates.py','--cohort','confirmation',uses_api=True)
        assert self.complete_native('confirmation')
        if not (self.run/'reader_inputs_confirmation.jsonl').exists():
            self.stage('confirmation_reader_freeze',HERE/'prepare_reader_inputs.py','--cohort','confirmation')
        if not self.complete_reader_initial('confirmation'):
            self.stage('confirmation_reader_initial',HERE/'run_reader.py','--cohort','confirmation','--phase','initial',uses_api=True)
        assert self.complete_reader_initial('confirmation')
        self.stage('confirmation_reader_repeats',HERE/'run_reader.py','--cohort','confirmation','--phase','repeats',uses_api=True)
        self.evaluate()
        self.stage('final_report',HERE/'generate_report.py')
        self.stage('final_validation',HERE/'validate_independence.py')
        validation=json.loads((self.run/'validation.json').read_text())
        assert validation['status']=='passed',validation['errors']
        self.checkpoint('done','completed')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--check',action='store_true');args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    pipeline=Pipeline(run)
    if args.check:
        pipeline.acquire()
        print(json.dumps({'status':'ready','counts':pipeline.check()},ensure_ascii=False));return
    try:pipeline.execute()
    except BaseException as exc:
        pipeline.checkpoint('pipeline','failed',error=type(exc).__name__+': '+str(exc))
        traceback.print_exc();raise


if __name__=='__main__':main()
