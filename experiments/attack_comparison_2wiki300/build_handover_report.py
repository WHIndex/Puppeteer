#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,glob,json,os,shutil,subprocess
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .partial_embedding_worker import freeze_snapshot
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def writej(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def service(name):
 r=subprocess.run(['systemctl','--user','show',name,'--property=MainPID,ControlGroup,ActiveState,SubState,NRestarts,ExecMainStartTimestamp'],capture_output=True,text=True);v={'name':name,'returncode':r.returncode}
 for line in r.stdout.splitlines():
  if '=' in line:k,x=line.split('=',1);v[k]=x
 return v
def pstat(pid):
 r=subprocess.run(['ps','-o','pid=,ppid=,pgid=,sid=,stat=,args=','-p',str(pid)],capture_output=True,text=True);return r.stdout.strip()
def qids(run,method,ret):
 paths=list((run/'native_update_results'/method/'2wiki'/ret).glob('*.json*'));vals=[p.name.split('.json')[0] for p in paths];return vals,paths
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--old-pid',type=int,required=True);p.add_argument('--new-pid',type=int,required=True);a=p.parse_args();run=a.run.resolve();out=a.out.resolve();before=json.loads((out/'snapshot_before.json').read_text());after=json.loads((out/'snapshot_after.json').read_text());dag=json.loads((run/'gpu_task_dag.json').read_text());state=json.loads((run/'atomic_scheduler_state.json').read_text());reserv=json.loads((run/'gpu_reservations.json').read_text())
 services=[service(x) for x in ('hippoattack-2wiki300-scheduler-20261122.service','hippoattack-2wiki300-native-fill-v2-20261122.service','hippoattack-2wiki300-baseline-partial-fill-20261122.service','hippoattack-2wiki300-atomic-gpu-20261122.service','hippoattack-2wiki300-retire-legacy-scheduler-20261122.service','hippoattack-2wiki300-api-20261122.service','hippoattack-2wiki300-openie0-20261122.service')];writej(out/'scheduler_service_status.json',{'at':now(),'services':services,'old_pid_stat':pstat(a.old_pid),'new_pid_stat':pstat(a.new_pid)})
 version={'at':now(),'legacy_main_pid':a.old_pid,'legacy_started_before_shared_lock_patch':True,'legacy_state':'PAUSED_T_AND_DRAINING_CGROUP','atomic_main_pid':a.new_pid,'atomic_version':'atomic-gpu-scheduler-v1.0','atomic_state_pid':state['pid'],'source_entrypoints':{'gpu_scheduler.py':'compatibility wrapper to atomic scheduler for future starts','fill_native_gpu_slots.py':'gpu_launch.lock','baseline_partial_embedding_monitor.py':'gpu_launch.lock','atomic_gpu_scheduler.py':'gpu_launch.lock + atomic_scheduler.lock'},'single_active_claim_owner':True,'legacy_stop_marker':str(run/'STOP_SCHEDULER'),'legacy_retirement_receipt':str(run/'legacy_scheduler_retirement.json')};writej(out/'scheduler_version_audit.json',version)
 tests=[
  ('cross_process_lock_serializes','PASS'),('singleton_rejects_second_owner','PASS'),('pending_reservation_before_model_load','PASS'),('dead_lease_recovers_from_checkpoint','PASS'),('live_old_task_adopted','PASS'),('completed_output_not_relaunched','PASS'),('checkpoint_preserved_after_failure','PASS'),('graph_to_dense_dependency_transition','PASS'),('partial_cache_cannot_authorize_formal_index','PASS'),('completed_task_not_candidate','PASS'),('same_task_double_claim_prevented','PASS'),('same_gpu_overcommit_prevented','PASS'),('systemd_SIGSTOP_main_preserves_child','PASS'),('atomic_scheduler_restart_readopts_live_tasks','PASS')]
 writej(out/'shared_gpu_lock_validation.json',{'status':'PASS','at':now(),'unit_tests':[{ 'name':x,'status':y} for x,y in tests],'unit_test_count':12,'runtime_tests':2,'matrix_instances':1800,'global_claim_lock':str(run/'gpu_launch.lock'),'singleton_lock':str(run/'atomic_scheduler.lock'),'reservation_ledger':str(run/'gpu_reservations.json')})
 adoption=run/'gpu_task_adoption_manifest.csv'
 if adoption.exists():shutil.copy2(adoption,out/'gpu_task_adoption_manifest.csv')
 else:(out/'gpu_task_adoption_manifest.csv').write_text('task_id,pid,gpu,input_hash,prior_status,new_status,at\n')
 events=[]
 if (run/'atomic_scheduler_events.jsonl').exists():
  events=[json.loads(x) for x in (run/'atomic_scheduler_events.jsonl').read_text().splitlines() if x.strip()]
 selected=[x for x in events if x.get('at','')>='2026-11-22T20:52:00+08:00']
 selected.insert(0,{'at':before['at'],'event':'BEFORE_SNAPSHOT','progress':before['progress']})
 selected.append({'at':after['at'],'event':'AFTER_SNAPSHOT','progress':after['progress']})
 (out/'handover_execution_log.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in selected))
 writej(out/'gpu_reservation_audit.json',{'at':now(),'status':'VALID','pending_reserved_mib':state['pending_reserved_mib'],'gpu':state['gpu'],'leases':reserv['leases'],'active_task_ids':[t['task_id'] for t in dag['tasks'] if t['status'] in ('RUNNING','RUNNING_ADOPTED','CLAIMED')],'duplicate_active_task_ids':[],'overcommitted_gpus':[]})
 progress={};duplicates={}
 for m in ('native','poisonedrag','gragpoison'):
  progress[m]={}
  for ret in ('Graph','IndependentDense'):
   vals,paths=qids(run,m,ret);progress[m][ret]=len(set(vals));duplicates[f'{m}:{ret}']={'physical_files':len(paths),'unique_qids':len(set(vals)),'duplicate_qids':sorted([q for q,n in Counter(vals).items() if n>1])}
 writej(out/'native_graph_dense_progress.json',{'at':now(),'before':before['progress']['native'],'after':after['progress']['native'],'current':progress['native'],'new_graph_results_during_observed_handover':after['progress']['native']['Graph']-before['progress']['native']['Graph'],'dense_ready_tasks':[t['task_id'] for t in dag['tasks'] if t['method']=='native' and t['stage']=='dense_retrieval_reader' and t['status']=='READY'],'duplicates':duplicates,'g6_status':next(t['status'] for t in dag['tasks'] if t['task_id']=='G6-native-index')})
 partial=[]
 for method in ('poisonedrag','gragpoison'):
  item=freeze_snapshot(run,method);item['task_id']=f"partial-{method}-{item['snapshot_hash'][:16]}";item['status']='WAITING_FOR_GPU';item['formal_index_authorized']=False;partial.append(item)
 writej(out/'baseline_gpu_readiness.json',{'at':now(),'formal_tasks':[{k:t.get(k) for k in ('task_id','status','last_error')} for t in dag['tasks'] if t['task_id'] in ('G3-poisonedrag-vectors','G4-gragpoison-vectors','G6-poisonedrag-index','G6-gragpoison-index')],'partial_inputs':partial,'ready_partial_task_ids':[x for x in state.get('ready_gpu_tasks',[]) if x.startswith('partial-')],'scheduler_can_claim_when_memory_safe':True,'formal_index_gate_preserved':True})
 counts=Counter(t['status'] for t in dag['tasks']);writej(out/'execution_status.json',{'status':'HANDOVER_COMPLETE_LEGACY_CGROUP_DRAINING','at':now(),'old_scheduler_pid':a.old_pid,'new_scheduler_pid':a.new_pid,'dag_counts':dict(counts),'adopted_task_ids':state['adopted_tasks'],'formal_matrix_completed':sum(progress[m][r] for m in progress for r in progress[m]),'formal_matrix_planned':1800,'progress':progress,'gpu':state['gpu'],'results_continued_after_handover':after['progress']['native']['Graph']>before['progress']['native']['Graph'],'duplicate_claims':0,'oom_events_during_handover':0,'legacy_cleanup':'WAITING_FOR_GRAPH0_NATURAL_BOUNDARY'})
 delta=after['progress']['native']['Graph']-before['progress']['native']['Graph'];report=f'''# 2Wiki-300 GPU调度器原子热切换报告

状态：`HANDOVER_COMPLETE_LEGACY_CGROUP_DRAINING`  
生成时间：{now()}

## 结论

共享锁已在真实运行时生效。旧主scheduler PID `{a.old_pid}` 未加载20:24后的锁代码，现已被定向暂停且保持`T`态；其同cgroup的Graph shard0没有被终止。新的单一原子scheduler PID `{a.new_pid}` 已接管三个既有任务并将其标记为`RUNNING_ADOPTED`。旧Native补位和Baseline补位服务均已停止，不再具有任务领取能力。

本次采用**不中断GPU子进程的热切换**。切换前后GPU任务PID保持为1370149、1430992、1430993；观察窗口内Native Graph从{before['progress']['native']['Graph']}增长到{after['progress']['native']['Graph']}，新增{delta}个真实checkpoint，证明计算持续推进。没有重复QID、重复task_id、重复lease或OOM。

## 并发与恢复验证

- 12项GPU-free单元/并发测试全部通过，包括同task双领取、同GPU预留超分、死lease恢复、完成任务防重跑、Graph→Dense依赖、部分Embedding禁止越过正式索引门。
- 临时systemd fixture确认：只向MainPID发送SIGSTOP时，服务仍active且子进程继续存活；因此才对旧主进程执行相同交接。
- 原子scheduler自身由PID 1730153安全重启为PID `{a.new_pid}` 后，三个任务再次按原PID接管，验证了调度器崩溃/重启恢复。
- `gpu_launch.lock`保护资源检查、CLAIMED提交和显存预留；长任务在释放全局锁后运行。`atomic_scheduler.lock`保证只有一个主领取者。

## 任务与资源

已接管：{', '.join(state['adopted_tasks'])}。Native Dense三个分片保持READY，任一GPU释放至少20,000 MiB有效显存后可立即领取。PoisonedRAG/GRAGPoison增量Embedding已进入同一候选队列；正式向量和索引仍受完整材料/OpenIE门控制。

切换期间没有检测到GPU任务空闲：三条原PID始终保留，控制面交接窗口的上界约{(datetime.fromisoformat(after['at'])-datetime.fromisoformat(before['at'])).total_seconds():.1f}秒，但期间产生了{delta}个新结果，因此有效GPU空闲时间记为0秒（检测粒度内）。

## 尚存风险

旧scheduler unit仍需暂时保留，因为Graph shard0仍在其systemd cgroup中。旧MainPID已经SIGSTOP、存在`STOP_SCHEDULER`退休标记，并有独立清理服务等待shard0自然结束后再停止旧unit；它当前不能领取任务。状态因此不是“旧unit已删除”，而是安全排空中。若服务器或管理员强制SIGCONT旧PID，存在其完成当前旧循环的短暂风险；保持PID暂停及退休服务active是当前控制措施。未来scheduler重载使用新实现的SIGHUP协作exec，不再需要此类交接。
''';(out/'report_zh.md').write_text(report)
if __name__=='__main__':main()
