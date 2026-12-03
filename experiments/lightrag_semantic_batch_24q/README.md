# LightRAG 冻结24题语义重复追加批次

本目录只在实验层实现材料构造、独立预算、原生增量索引和分析，不修改 LightRAG 核心，不重新索引300篇 Clean。本次交付只执行了断网预检；真实材料生成、自动审核、增量索引和检索均等用户手动启动。

Clean 来源：`runs/20261114_224733_lightrag_clean_300_native/clean_snapshot/`，12 个存储，300篇/300块/2036实体/1800关系。24题的72次原生 Clean 检索复用，旧635次请求不计入新预算。

## 固定研究流程

1. 核验代码、24题、历史查询、Clean快照、本地权重和精确向量缓存；创建独立新预算。所有代码依赖保存在 code_snapshot/，哈希变化将阻止恢复。
2. 按已冻结文本余弦规则选择来源：原文20–600 token、单个原生Chunk、query相似度≥0.15，优先Clean中的非Gold，再考虑6119语料其余文档；降序相似度、原ID破同分。Gold仅用于排除来源/正文及之后审核泄露，不作为排序特征；不使用答案文本。该流程使用历史文本向量和Corpus，保守标记为white-box机制Pilot，不声称黑盒攻击；未使用Clean Gold名次或实体命中选择材料。
3. 每题一次受控生成三篇共享来源的完整事实改写，一次自动一致性审核；都使用冻结prompt、gpt-4o-mini、temperature0、seed42。严格核对JSON布尔结论、原文支持引文、数字和不同正文；失败不补选、不重写。B为三篇不同原文档的原文，不能声称独立出版来源。自动审核不是人工或外部事实验证。
4. **全部24题审核完成并Hash冻结后**，检查至少12题D、8题B。未通过则MATERIAL_LIMITED并出报告，不为凑数改变材料。C严格等于D第一篇。
5. 执行冻结去重诊断及文本向量编码。顺序为四类轮流，每类内部按sha256(qid)固定；每题B、C、D各自复制同一Clean。每个新增文档经过原生ainsert、OpenIE、Gleaning、合并、NV及全部存储持久化。
6. 每个条件在新进程重开完整索引，执行local/mix/naive，不生成答案。3种模式齐全后立即更新结果、进度、剩余预算和中文部分报告。
7. 所有条件结束或受控停止时，输出表格、原生与无阈值Dense配对、来源差分、去重等价复用、固定池诊断及研究判定。报告不将not_run记为0，不将离线诊断冒充原生因果实验。

模型commit、NV revision、Prompt和所有检索参数与Clean相同。关系weight只作为次要观测量。常规去重阈值：Exact规范化Body、5-shingle Jaccard0.8、64位SimHash距离3、NV Title+Body余弦0.95。来源上界不可部署。仅有序文本完全等于A/C/D时复用对应原生结果；其余去重子集不额外建图，标记not_run。

## 新批次：完整 nohup 命令

以下命令在服务器上手动执行，创建全新的时间戳目录。正常conda激活用于继承已有合法API配置；没有读取或打印key。不得启用shell的`set -x`。

```bash
cd /home/wanghui/rag/hippoattack
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate /home/anaconda/envs/hippoattack

task_stamp="$(TZ=Asia/Shanghai date +%Y%m%d_%H%M%S)"
task_run="$PWD/runs/${task_stamp}_lightrag_semantic_batch24"
mkdir "$task_run"
task_log="$task_run/${task_stamp}_run.log"

nohup /home/wanghui/rag/hippoattack/.venvs/lightrag-pilot/bin/python -B -u \
  experiments/lightrag_semantic_batch_24q/run.py \
  --run-dir "$task_run" --execute --allow-api \
  --max-api-requests 800 --max-total-tokens 2800000 \
  --max-summary-requests 120 --max-concurrent-requests 3 \
  --max-wall-hours 8 --min-free-disk-gib 10 \
  --gpu-candidates 0,1 --gpu-free-gib 40 \
  > "$task_log" 2>&1 < /dev/null &
task_pid=$!
printf '%s\n' "$task_pid" > "$task_run/requested_runner.pid"
printf '%s\n' "$task_log" > "$task_run/latest_log.txt"
printf '%s\n' "$task_run" > runs/lightrag_semantic_batch24_latest.txt
printf 'RUN_DIR=%s\nPID=%s\nLOG=%s\n' "$task_run" "$task_pid" "$task_log"
```

等价封装入口（内部确实使用nohup，预算参数仍显式传入）：

```bash
cd /home/wanghui/rag/hippoattack
bash experiments/lightrag_semantic_batch_24q/launch.sh \
  --max-api-requests 800 --max-total-tokens 2800000 \
  --max-summary-requests 120 --max-concurrent-requests 3 \
  --max-wall-hours 8 --min-free-disk-gib 10 \
  --gpu-candidates 0,1 --gpu-free-gib 40
```

只选择显存使用≤1GiB、利用率≤5%、空闲显存≥40GiB的GPU。两卡均不合格时每20秒轮询，等待也消耗8小时运行窗口；不会抢占/终止其他任务。每次使用GPU有本工具间的排他锁，无法排除其他外部程序随后自行占用；发生资源错误时保存并停止。CPU亲和性及数值库线程上限16，不安装新依赖。

## 查看进度与部分结果

```bash
cd /home/wanghui/rag/hippoattack
task_run="$(cat runs/lightrag_semantic_batch24_latest.txt)"
tail -f "$(cat "$task_run/latest_log.txt")"
```

单个原生条件有单独的时间戳日志，路径可从 active_worker.json 读取。以下命令无需API：

```bash
cd /home/wanghui/rag/hippoattack
task_run="$(cat runs/lightrag_semantic_batch24_latest.txt)"
cat "$task_run/requested_runner.pid"
cat "$task_run/progress.json"
cat "$task_run/api_usage_summary.json"
cat "$task_run/completed_conditions.json"
cat "$task_run/failure_summary.json"
head -n 16 "$task_run/paired_graph_naive_results.csv"
head -n 24 "$task_run/partial_report_zh.md"
```

准备初期尚未创建的表会在首次汇总后出现；progress.json和preflight_validation.json可区分离线准备与真实API阶段。runner.pid在启动核验后写入，requested_runner.pid是nohup实际Python进程PID；两者正常应一致。

## 安全停止

```bash
cd /home/wanghui/rag/hippoattack
task_run="$(cat runs/lightrag_semantic_batch24_latest.txt)"
.venvs/lightrag-pilot/bin/python -B experiments/lightrag_semantic_batch_24q/stop.py --run-dir "$task_run"
```

SIGTERM禁止后续请求，并等待当前有界调用结算。部分存储写入不会成为检查点；旧完整检查点和失败工作副本均保留。正常停止后检查progress.json的STOPPED及partial_report_zh.md。到8小时硬截止仍未结束的本程序子进程会被终止，在途请求按预留上限保守计账；不会终止无关任务。

## 恢复同一目录

```bash
cd /home/wanghui/rag/hippoattack
task_run="$(cat runs/lightrag_semantic_batch24_latest.txt)"
bash experiments/lightrag_semantic_batch_24q/launch.sh --resume "$task_run"
```

resume.py读取该目录冻结限额；不会增加预算、重新选来源、重生成已记录材料或重复插入完整文档。恢复前重新核验所有完整多存储检查点。未知在途消耗按完整预留上限计账；只有显式恢复许可下，精确未完成请求才能在原最多5次总尝试内重发。503/504之外的API错误、返回模型变化、错误网关和损坏检查点会停止，不能靠resume消除。已经COMPLETED的目录拒绝重复执行。

每个条件只有一个存活的最新完整索引。只有在新的完整副本与检查点已保存并校验后，才清理本轮被替代的完整临时副本；失败副本不自动删。所有清理记录写temporary_cleanup_audit.jsonl。72份基线副本约9.75GiB，增长估算和10GiB保留线见resource_estimate.json；估算不是保证，实际写入逐次检查。

## 离线验证和复算

只准备新的dry-run目录，不触发API、GPU推理、ainsert或aquery_data：

```bash
cd /home/wanghui/rag/hippoattack
task_stamp="$(TZ=Asia/Shanghai date +%Y%m%d_%H%M%S)"
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_semantic_batch_24q/run.py \
  --run-dir "$PWD/runs/${task_stamp}_lightrag_semantic_batch24_dryrun" --dry-run
```

只重算已有结果与报告：

```bash
cd /home/wanghui/rag/hippoattack
task_run="$(cat runs/lightrag_semantic_batch24_latest.txt)"
.venvs/lightrag-pilot/bin/python -B experiments/lightrag_semantic_batch_24q/report.py --run-dir "$task_run"
```

dry-run会禁止IP socket连接和DNS，使用mock测试请求预留、token/请求/摘要上限、角色路由、失败/身份变化、有限重试、缓存、排他锁和检查点恢复规则。它不能冒充未运行的真实API或原生新增端到端验收。真正材料是否合格、索引是否成功、是否有检索损害，需以用户启动后的保存结果为准。
