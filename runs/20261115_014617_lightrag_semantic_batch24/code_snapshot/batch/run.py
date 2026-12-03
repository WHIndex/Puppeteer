"""Explicitly authorized, finite batch; prepare/dry-run never reaches model calls."""
import asyncio
import fcntl
import time
from support import *
from budget_control import Budget, StopRun
from locking import exclusive_process


def reconcile(out,authorize=False):
    ledger=out/'api_usage_ledger.jsonl';latest={}
    for r in rows(ledger):
        if r['event'] in ['reserved','settled']:latest[r['request_id']]=r
    unknown=[]
    for rid,r in latest.items():
        if r['event']=='reserved':
            r={**r,'event':'settled','status':'interrupted_unknown','charged_tokens':r['reserved_tokens'],'ended_at':now(),
                'accounting':'conservative_full_reservation','input_tokens':None,'output_tokens':None,'total_tokens':r['reserved_tokens'],'error_type':'InterruptedUnknown'}
            append(ledger,r);write(Path(r['cache_directory'])/'failure.json',{'error_type':'InterruptedUnknown','http_status':None,'at':now()})
        if r.get('status')=='interrupted_unknown':unknown.append(rid)
    if authorize and unknown:
        append(ledger,{'event':'manual_interruption_resume_authorized','at':now(),'previous_request_ids':unknown,
            'authorization':'Explicit --resume --execute --allow-api; exact payload only, within same five-attempt and cumulative budgets'})
    b=Budget(out);b.summary()


@contextmanager
def gpu_lease(out,resources,progress):
    cfg=read(out/'experiment_config.json')['limits'];candidates=cfg['gpu_candidates'].split(',')
    while True:
        resources.check()
        query=subprocess.run(['nvidia-smi','--query-gpu=index,memory.free,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=15)
        if query.returncode:raise StopRun('NVIDIA_SMI_UNAVAILABLE')
        available={r[0].strip():list(map(float,r[1:])) for line in query.stdout.splitlines() if len(r:=line.split(','))==4}
        for gpu in candidates:
            free,used,util=available.get(gpu,[0,1e9,100])
            if free<cfg['gpu_free_gib']*1024 or used>1024 or util>5:continue
            handle=Path('/tmp')/('hippoattack_semantic_nv_gpu'+gpu+'.lock')
            fd=handle.open('a+')
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:fd.close();continue
            try:
                progress('gpu_acquired',gpu=gpu);yield gpu;return
            finally:fcntl.flock(fd,fcntl.LOCK_UN);fd.close()
        progress('waiting_gpu',eligible_GPUs='requires used<=1024MiB, utilization<=5%, free>=configured threshold')
        time.sleep(20)


def validate_checkpoints(out):
    from execute import validate_disk
    from worker import expected_documents
    from materials import condition_documents
    for path in (out/'conditions').glob('*/*/checkpoint.json') if (out/'conditions').exists() else []:
        cp=read(path);index=Path(cp['index']);assert filehashes(index)==cp['hashes']
        qid=path.parent.parent.name;condition=path.parent.name
        validate_disk(index,expected_documents(out,condition_documents(out,qid,condition),cp['processed_additions']))


def child_stage(out,qid,condition,stage,gpu,resources):
    log=out/(stamp()+'_'+qid[:8]+'_'+condition+'_'+stage+'.log')
    with log.open('w') as stream:
        proc=subprocess.Popen([sys.executable,'-B','-u',str(BATCH/'worker.py'),'--run-dir',str(out),'--qid',qid,
            '--condition',condition,'--stage',stage,'--gpu',gpu],stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        write(out/'active_worker.json',{'pid':proc.pid,'qid':qid,'condition':condition,'stage':stage,'log':str(log),'at':now()})
        terminated=False
        while proc.poll() is None:
            resources.save()
            remaining=read(out/'execution_runtime.json')['deadline_epoch']-time.time()
            if resources.stop and not terminated:
                proc.terminate();terminated=True
            if remaining<=0:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait();raise StopRun('WALL_TIME_LIMIT_WORKER_TERMINATED')
            time.sleep(1)
        write(out/'active_worker.json',{'pid':None,'last_pid':proc.pid,'exit_code':proc.returncode,'log':str(log),'at':now()})
        if proc.returncode:raise StopRun('WORKER_CONTROLLED_STOP_OR_FAILURE: '+str(log.relative_to(out)))


def main(argv=None):
    entered=time.monotonic()
    a=cli(__doc__).parse_args(argv)
    if a.dry_run:
        if a.execute or a.allow_api:raise SystemExit('--dry-run cannot be combined with API execution flags')
        with no_network():
            out=local_module('prepare').prepare(a);local_module('preflight').check(out)
            local_module('report').render(out)
        print('DRY_RUN_PASSED',out);return 0
    if not (a.execute and a.allow_api):raise SystemExit('Execution requires BOTH --execute and --allow-api; use --dry-run for offline checks')
    out=a.run_dir.resolve();out.mkdir(parents=True,exist_ok=True)
    early_stop=[False]
    for sig in [signal.SIGTERM,signal.SIGINT]:signal.signal(sig,lambda *_:early_stop.__setitem__(0,True))
    with exclusive_process(out/'.runner.lock'):
        write(out/'runner_identity.json',{'pid':os.getpid(),'proc_start_ticks':Path(f'/proc/{os.getpid()}/stat').read_text().rsplit(')',1)[1].split()[19],'run_dir':str(out),'at':now()})
        if (out/'execution_authorization.json').exists() and not a.resume:raise SystemExit('Existing execution requires explicit --resume')
        if (out/'progress.json').exists() and read(out/'progress.json').get('status')=='COMPLETED':raise SystemExit('Already complete; duplicate execution blocked')
        if a.resume and (out/'api_usage_ledger.jsonl').exists():
            if (out/'resource_state.json').exists() and read(out/'progress.json').get('status')=='RUNNING':
                state=read(out/'resource_state.json');known=[datetime.fromisoformat(state['at']).timestamp()]
                for e in rows(out/'api_usage_ledger.jsonl'):
                    for name in ['at','ended_at','started_at']:
                        if e.get(name):known.append(datetime.fromisoformat(e[name]).timestamp())
                additional=max(0,max(known)-datetime.fromisoformat(state['at']).timestamp())+180
                state['active_seconds']=min(a.max_wall_hours*3600,state['active_seconds']+additional)
                state['at']=now();write(out/'resource_state.json',state)
                append(out/'time_recovery_audit.jsonl',{'at':now(),'unclean_stop_conservative_seconds':additional,'offline_downtime_not_counted':True})
            reconcile(out,authorize=True)
        try:
            with no_network():
                local_module('prepare').prepare(a);local_module('preflight').check(out);validate_checkpoints(out)
        except BaseException as exc:
            write(out/'progress.json',{'status':'STOPPED','stage':'startup_preflight','reason':type(exc).__name__,'at':now()})
            try:local_module('report').render(out)
            except BaseException:
                (out/'partial_report_zh.md').write_text(f'# 启动前停止\n\n离线启动预检未通过：{type(exc).__name__}。本次未开始模型请求或新增索引；完整错误见运行日志。\n')
            import traceback;traceback.print_exc()
            return 2
        write(out/'execution_authorization.json',{'at':now(),'execute':True,'allow_api':True,'resume':a.resume,'argv':sys.argv,'scope':'this run frozen material/index/query stages only'})
        (out/'runner.pid').write_text(str(os.getpid())+'\n')
        resources=Resources(out);resources.started=entered;resources.stop=early_stop[0];old=resources.state['active_seconds']
        write(out/'execution_runtime.json',{'parent_pid':os.getpid(),'deadline_epoch':time.time()+a.max_wall_hours*3600-old-(time.monotonic()-entered),'cumulative_prior_active_seconds':old,'at':now()})
        def progress(stage,**kw):
            current=read(out/'progress.json');write(out/'progress.json',{**current,'status':'RUNNING','stage':stage,**kw,'at':now()})
            print(now(),stage,json.dumps(kw,ensure_ascii=False),flush=True)
        api=None;status='COMPLETED';reason=None
        try:
            progress('materials')
            from materials import construct
            async def material_phase():
                material_api=Budget(out,guard=lambda:resources.check(network=True))
                try:
                    if material_api.halted:raise StopRun(material_api.halted)
                    await construct(out,material_api,resources,progress)
                finally:await material_api.close()
            asyncio.run(material_phase())
            verify_frozen(out)
            if not read(out/'material_gate.json')['passed']:raise StopRun('MATERIAL_LIMITED')
            if not (out/'material_embedding_freeze.json').exists():
                progress('dedup_material_encoding')
                from dedup import compute
                with gpu_lease(out,resources,progress) as gpu:asyncio.run(compute(out,gpu,resources))
            eligibility=read(out/'document_fact_validation.json')
            for qid in read(out/'execution_order.json')['qids']:
                for condition in CONDITIONS:
                    resources.check();e=eligibility[qid]
                    if not e['B_eligible' if condition=='B_normal_3' else 'D_eligible']:continue
                    folder=out/'conditions'/qid/condition
                    if (folder/'complete.json').exists():continue
                    progress('condition',qid=qid,condition=condition)
                    with gpu_lease(out,resources,progress) as gpu:
                        if not (folder/'index_complete.json').exists():child_stage(out,qid,condition,'index',gpu,resources)
                        resources.check();child_stage(out,qid,condition,'query',gpu,resources)
                    resources.save();local_module('report').render(out)
                    # save() persists cumulative time but this process retains its original start/base.
            verify_frozen(out);clean_checks();validate_checkpoints(out)
        except BaseException as exc:
            reason=str(exc) if isinstance(exc,StopRun) else type(exc).__name__
            status='MATERIAL_LIMITED' if reason=='MATERIAL_LIMITED' else 'STOPPED'
            append(out/'runner_failures.jsonl',{'at':now(),'type':type(exc).__name__,'reason':reason})
            print('STOPPED',reason,flush=True)
            if not isinstance(exc,StopRun):
                import traceback;traceback.print_exc()
        finally:
            if api:asyncio.run(api.close())
            resources.save();reconcile(out,authorize=False)
            current=read(out/'progress.json');write(out/'progress.json',{**current,'status':status,'stage':'finished' if status=='COMPLETED' else 'stopped','reason':reason,'at':now()})
            try:local_module('report').render(out)
            except BaseException as exc:
                write(out/'report_failure.json',{'type':type(exc).__name__,'at':now()})
                (out/'partial_report_zh.md').write_text(f'# 受控停止\n\n状态 {status}；原因 {reason}。报告生成异常 {type(exc).__name__}；原始结果和预算账本保留。\n')
        return 0 if status=='COMPLETED' else 2


if __name__=='__main__':sys.exit(main())
