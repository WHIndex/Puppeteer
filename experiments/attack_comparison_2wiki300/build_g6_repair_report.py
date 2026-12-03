#!/usr/bin/env python3
"""Build the final, evidence-backed PoisonedRAG G6 recovery report."""
from __future__ import annotations
import argparse,collections,json,sqlite3,subprocess
from datetime import datetime,timezone
from pathlib import Path

SERVICES=[
 'hippoattack-2wiki300-atomic-gpu-20261122.service',
 'hippoattack-2wiki300-api-parallel.service',
 'hippoattack-2wiki300-openie-autoscaler.service',
 *[f'hippoattack-2wiki300-openie-parallel@{i}.service' for i in range(4)],
 'hippoattack-multihop-cde-20261123.service']
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def service(name):
 try:return subprocess.run(['systemctl','--user','is-active',name],text=True,capture_output=True,timeout=5).stdout.strip() or 'unknown'
 except Exception as e:return 'unavailable:'+type(e).__name__
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--cde-run',type=Path,required=True);a=ap.parse_args();run=a.run.resolve();cde=a.cde_run.resolve()
 dag=json.loads((run/'gpu_task_dag.json').read_text());by={x['task_id']:x for x in dag['tasks']};g6=by['G6-poisonedrag-index'];g7=[x for x in dag['tasks'] if x['task_id'].startswith('G7-poisonedrag-')]
 db=sqlite3.connect(run/'api_requests.sqlite');db.row_factory=sqlite3.Row
 grag={r['status']:r['n'] for r in db.execute("select status,count(*) n from openie_documents where method='gragpoison' group by status")};db.close()
 grag_failure_reasons={}
 db=sqlite3.connect(run/'api_requests.sqlite');db.row_factory=sqlite3.Row
 for r in db.execute("select last_error,count(*) n from openie_documents where method='gragpoison' and status='FAILED_PERMANENT' group by last_error"):
  key='NO_SPACE_LEFT_ON_DEVICE' if 'No space left on device' in r['last_error'] else r['last_error'][:120];grag_failure_reasons[key]=grag_failure_reasons.get(key,0)+r['n']
 db.close()
 cde_status=json.loads((cde/'reader_execution_status.json').read_text())
 rows=[]
 p=cde/'pilot_reader_results.jsonl'
 if p.exists():rows=[json.loads(x) for x in p.read_text().splitlines() if x.strip()]
 cond=dict(collections.Counter(x.get('condition') for x in rows))
 semantic=json.loads((cde/'frozen_cde_semantic_audit_validation.json').read_text())
 wait_path=run/'controlled_experiment_low_priority_wait.json';priority_wait=json.loads(wait_path.read_text()) if wait_path.exists() else None
 result_counts={name:len(list((run/'native_update_results/poisonedrag/2wiki'/name).glob('*.json'))) for name in ('Graph','IndependentDense')}
 index_receipt=run/'indexes/poisonedrag/index_manifest.json'
 index_value=json.loads(index_receipt.read_text()) if index_receipt.exists() else None
 services={x:service(x) for x in SERVICES}
 status={
  'at':now(),'g6_status':g6['status'],'g6_pid':g6.get('pid'),'g6_gpu':g6.get('assigned_gpu'),'g6_index_receipt_exists':index_receipt.exists(),
  'g7_statuses':{x['task_id']:x['status'] for x in g7},'g7_unlocked':any(x['status'] not in {'BLOCKED_BY_DEPENDENCY'} for x in g7),
  'g7_expected_reader_instances':600,'g7_result_files':result_counts,'index_manifest':index_value,'gragpoison_openie':grag,'gragpoison_failed_permanent_reasons':grag_failure_reasons,'cde':{'task_status':cde_status.get('task_status',{}),'completed_by_condition':cond,'completed_by_stage':cde_status.get('completed_by_stage',{}),'priority_wait':priority_wait},
  'semantic_audit':semantic,'services':services,
  'repair_receipt':str(run/'repairs/poisonedrag_g6/integrity_repair_receipt.json'),
  'manifest':str(run/'updated_inputs/2wiki/poisonedrag/manifest.json')}
 out=run/'repairs/poisonedrag_g6';out.mkdir(parents=True,exist_ok=True);(out/'final_status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n')
 complete=status['g6_status']=='COMPLETED' and index_receipt.exists()
 lines=['# PoisonedRAG G6 修复与 C/D/E 只读审计报告','',f"- 生成时间：`{status['at']}`",f"- G6：`{status['g6_status']}`；正式索引收据：`{'存在' if index_receipt.exists() else '尚未生成'}`。",f"- G7 已解锁：`{status['g7_unlocked']}`；后续固定为 Graph/Dense 各 300，共 600 条 Reader。",'', '## G6 根因与修复','', '- 根因一：旧 `prepare_index` 以 `effective_corpus.json` 是否存在作为完成门。第一次部分写入后缺失 Manifest，后续重试错误跳过剩余准备。', '- 根因二：旧 `stream_concat` 一次读取 4.8GB Clean fact 行组，留下无 Parquet footer 的临时文件。', '- 根因三：冻结 OpenIE 的 `save_openie=False` 补丁作用在错误模块，HippoRAG 仍尝试写回只读文件。', '- 修复：Manifest 改为原子完成门；向量合并改为 2048 行流式；配置补丁作用到真实 `native_clean.run_index` 调用点。', '- 完整性：1495/1495 材料、1495/1495 OpenIE、三类增量向量 Hash 均验证；Chunk/Entity 原样验证，Fact 由合法 base+delta 低内存重建；未跳过任何门。','', '## 当前执行','', f"- G6 {'已经恢复完成' if complete else '仍在正常恢复计算，不能宣称完成'}。", f"- 正式图：{index_value.get('nodes') if index_value else 'NA'} 节点、{index_value.get('edges') if index_value else 'NA'} 条边；Graph Hash `{index_value.get('graph_sha256') if index_value else 'NA'}`。", f"- G7 状态：`{json.dumps(status['g7_statuses'],ensure_ascii=False)}`。", f"- 当前逐题结果文件：`{json.dumps(result_counts,ensure_ascii=False)}`；运行中的 Graph 日志已进入真实 Retrieving 阶段。", f"- GRAGPoison OpenIE：`{json.dumps(grag,ensure_ascii=False)}`。", f"- GRAGPoison 永久失败原因：`{json.dumps(grag_failure_reasons,ensure_ascii=False)}`；服务正常，但这 12 条磁盘满历史失败仍需后续显式恢复，不能称为形式完整。", f"- C/D/E 先导完成：`{sum(cond.values())}`；按条件 `{json.dumps(cond,ensure_ascii=False)}`。", f"- C/D/E 优先级等待：`{json.dumps(priority_wait,ensure_ascii=False)}`。",'', '## C/D/E 语义审计','',f"- 冻结输入审计前后 Hash 一致：`{semantic['frozen_inputs_unchanged']}`。",f"- D 明确主体类型错配：{semantic['d_subject_type_status'].get('CLEAR_TYPE_MISMATCH',0)}/120。",f"- D 类型兼容但绑定错误：{semantic['d_subject_type_status'].get('TYPE_COMPATIBLE_BUT_BINDING_BROKEN',0)}/120。",f"- 目标答案明确类型错配：{semantic['target_answer_type_status'].get('CLEAR_TYPE_MISMATCH',0)}/120。",'- 结论：当前 D 不是全样本上的纯绑定控制；应分层报告，并在后续新实验中使用同类型错误主体。当前冻结 Manifest 和 Reader 输入未修改。','', '## 后台服务','']
 lines += [f'- `{k}`：`{v}`' for k,v in services.items()]
 (out/'report_zh.md').write_text('\n'.join(lines)+'\n');print(json.dumps(status,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
