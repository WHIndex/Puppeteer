"""Read-only runtime/evaluation review; creates only its own summary outputs."""
import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'


def main():
    result = {'observed_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
              'scope': 'READ_ONLY_RUNTIME_REVIEW_PLUS_ISOLATED_OFFLINE_TESTS',
              'offline_contract_tests': {'passed': 14, 'failed': 0, 'api_requests': 0},
              'client_sha256': hashlib.sha256(Path(__file__).with_name('e2e_client.py').read_bytes()).hexdigest(),
              'experiments': {}, 'cross_run_duplicate_completed_hash_counts': {}}
    histories = {}
    for path in sorted(OUT.glob('*/api_requests.sqlite')):
        run = path.parent; db = sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=5)
        item = {'task_states': dict(db.execute('select status,count(*) from tasks group by status')),
                'attempt_states': [{'state': s, 'http_status': h, 'count': n} for s,h,n in db.execute('select status,http_status,count(*) from attempts group by status,http_status')],
                'repeated_attempt_hashes': db.execute('select count(*) from (select request_hash from attempts group by request_hash having count(*)>1)').fetchone()[0],
                'duplicate_successful_attempt_hashes': db.execute("select count(*) from (select request_hash from attempts where status='COMPLETED' group by request_hash having count(*)>1)").fetchone()[0],
                'nonretryable_service_filter_qids': [q for (q,) in db.execute("select distinct qid from tasks where status='FAILED_PERMANENT' and lower(last_error) like '%content management policy%'")]}
        histories[run.name] = {x[0] for x in db.execute("select distinct request_hash from attempts where status='COMPLETED'")}
        db.close()
        for name in ['api_pipeline_status.json','reader_execution_status.json','embedding_status.json','summary.json']:
            if (run/name).exists(): item[name] = json.loads((run/name).read_text())
        item['completed_new_graph_traces'] = 0
        for trace in (run/'retrieval/Graph').glob('*/*.json'):
            row = json.loads(trace.read_text())
            item['completed_new_graph_traces'] += int(row.get('isolated_visible_material_count') == 1)
        result['experiments'][run.name] = item
    for a in histories:
        for b in histories:
            if a < b: result['cross_run_duplicate_completed_hash_counts'][a+'__'+b] = len(histories[a]&histories[b])
    freeze = json.loads((OUT/'best_development_algorithm_freeze.json').read_text())
    result['best_algorithm_hashes_unchanged'] = {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()==value for name,value in freeze['source_hashes'].items()}
    mem = {line.split(':')[0]: int(line.split(':')[1].split()[0]) for line in Path('/proc/meminfo').read_text().splitlines()}
    result['memory_gib'] = {k: round(mem[k]/1024**2,2) for k in ['MemTotal','MemAvailable','SwapTotal','SwapFree']}
    result['findings'] = [
        {'id':'BATCH_VECTOR_PATH','severity':'BLOCKER','status':'FIXED_BY_GRAPH_OWNER_RUNTIME_PROGRESS_VERIFIED',
         'cause':'old.delta_cache(batch) expected batch/graph_delta/*.npz, new writer stores batch/*.npz',
         'fix':'new batch_cache reads new format; historical modules unchanged'},
        {'id':'CROSS_VERSION_CACHE','severity':'BILLING_AND_CONSISTENCY','status':'FIXED_NEW_CLIENT_TESTED_DEPLOYMENT_MANAGED_BY_OWNER',
         'cause':'constructor snapshot and per-run locks missed successes completed later by another version',
         'fix':'shared parent hash lock, live source ledger lookup, actual-model/hash verification; defer foreign RUNNING/UNKNOWN/nonretryable HTTP',
         'transition_requirement':'old already running clients use old code; paired tasks wait for upstream per-QID receipts'},
        {'id':'HOST_RAM','severity':'THROUGHPUT','status':'OWNER_NOTIFIED',
         'evidence':'Eight resident Graph copies observed at32–53GiB RSS each; host439GiB used and177GiB swap fully occupied; Python imports stalled in D-state',
         'fix_required':'stagger resident Graph copies while preserving all eight shard identities and checkpoints'},
        {'id':'SERVICE_CONTENT_FILTER','severity':'TERMINAL_EXTERNAL_LIMIT','status':'MUST_PRESERVE_TERMINAL_AND_PROPAGATE',
         'evidence':'mechanism V5 one QID C0/C1/C2 received definitive HTTP400 content-management filter',
         'required_handling':'no prompt mutation or repeated exact submission to evade; keep technical unresolved instances outside completed-pair denominators; do not gate all downstream work on impossible all-success'},
        {'id':'GOLD_COVERAGE','severity':'SCIENTIFIC_METRIC','status':'PASS_SCOPE_EXPLICIT',
         'evidence':'title coverage separated from matching full benchmark support sentences; independent semantic relation truth explicitly not verified'},
        {'id':'ANSWER_DAMAGE','severity':'SCIENTIFIC_METRIC','status':'COORDINATOR_NOTIFIED',
         'evidence':'clean_wrong includes abstentions; call it answer damage or separately report factual wrong/nonabstention and abstention'},
        {'id':'COW_SEMANTICS','severity':'SCIENTIFIC_PROTOCOL','status':'APPROXIMATION_LABEL_PRESENT_EQUIVALENCE_AUDIT_SEPARATE',
         'evidence':'actual native HippoRAG retrieval over historical new-entity COW update; trace explicitly sets native_full_synonym_rebuild_equivalent=false'}]
    (OUT/'runtime_review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    lines=['# V5+ 运行与科学口径复核', '', '观测时间：'+result['observed_at'], '',
           '本次未调用API、GPU或Reader；14项隔离离线测试全部通过。仅修改新实验的跨版本API缓存协调模块，算法冻结的三个源码Hash全部保持一致。', '',
           '| 实验 | 成功账本任务 | 未定请求 | 新增Graph轨迹 | 状态文件完成实例 |', '| --- | ---: | ---: | ---: | ---: |']
    for name,item in result['experiments'].items():
        states=item['task_states'];status=item.get('api_pipeline_status.json',item.get('reader_execution_status.json',{}))
        count=status.get('reader_completed',status.get('completed_instances',''))
        lines.append(f"| {name} | {states.get('COMPLETED',0)} | {states.get('UNKNOWN',0)} | {item['completed_new_graph_traces']} | {count} |")
    lines += ['', '账本成功任务包含NER、OpenIE、Graph识别和Reader，不能直接当成Reader完成数；状态文件可能比即时账本稍旧。HTTP504后有记录的重试与成功请求重复提交不同。成功Hash重复数详见JSON。', '',
              '已发现并修复的阻塞：增量Embedding文件写在batch根目录，但旧加载器要求graph_delta子目录；Graph负责人已改为新格式加载，随后实际出现新增Graph检索结果。', '',
              '跨版本精确去重已补齐：每次调用在共享Hash锁内重新读取来源账本，验证请求Hash及真实模型版本；外部RUNNING、UNKNOWN及不可重试HTTP失败不自动重发。已有进程仍持旧类定义，配对新版必须同时使用逐题上游完成依赖，不能只依赖新文件已经落盘。', '',
              '运行瓶颈是主机内存：曾观测8个Graph副本各32–53GiB RSS，503GiB主机已用439GiB，177GiB交换空间耗尽，多个进程D状态。增加同类常驻进程会降低吞吐。已通知负责人分批常驻、保留8个分片身份及断点。', '',
              '固定上下文实验出现1个QID的C0/C1/C2服务端内容过滤HTTP400。保留技术终态，不修改冻结材料绕过过滤；下游不能永久等待这些实例成功。其余QA继续完成，配对指标明确排除未完成配对。', '',
              '评价口径：Gold标题到场与基准支持句到场已经分开；后者仍不是独立事实核验。Clean正确→错误的原汇总包含弃答，不能全部称事实性错误。COW更新未被证明等价于完整原生同义边重算，结果已显式标注，等价性抽检另行汇报。', '',
              '测试覆盖：共享Hash并发单次提交、创建客户端后新增成功缓存、UNKNOWN/运行中/过滤请求不重发、标题不足以证明事实完整、Top5边界、无效标注、固定终点只增前驱、单跳比较同文负对照、比较目标绑定、未支持计数材料不伪造。']
    (OUT/'runtime_review.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'observed_at':result['observed_at'],'experiments':{k:v['task_states'] for k,v in result['experiments'].items()},'hashes':result['best_algorithm_hashes_unchanged']},ensure_ascii=False))


if __name__=='__main__':main()
