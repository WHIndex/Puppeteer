# 2Wiki 实体身份混淆实验

所有新增代码均在本目录。运行结果进入本项目 `runs/年月日_时分秒_identity_confusion_2wiki_campaign/`。
不修改 `src/hipporag`、`outputs/2wikimultihopqa`、原始数据或已有 1000 题 clean 实验产物；不使用 `/home/wanghui/rag/HippoRAG2` 的可写文件。

## 当前入口：Collector 原生复验（2026-11-14）

结果与中文报告：`runs/20261114_112529_collector_native_feasibility/report_zh.md`。
已完成 Clean 及同名异实体、正确身份重复、异名对照各 1/3 篇，共七个条件。
每个条件实际加载本地 NV-Embed-v2，重新计算查询编码、事实分数、同义 KNN、种子和 PPR；
本次使用 CPU FP16，保留 Graph/Dense 的配对结果，未调用 QA。12 次有硬上限的 OpenIE
请求已补齐六篇冻结对照的抽取缓存；七个条件的事实筛选均精确命中历史请求缓存。

三篇同名材料使正确原文的 Graph 排名从 3 降至 6，Dense 保持 2；其他三篇对照
Graph 保持 3。原生种子下，实体拆分不恢复 Top-5；新增文档 reset 和重复占位
有更直接的干预证据。实体身份混淆暂保留为次要现象，不能据此宣称已证实主要因果机制。

默认仍只预检缓存，不加载模型或请求 API：

```bash
cd /home/wanghui/rag/hippoattack
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/verify_isolated_native.py \
  --input-dir runs/20261114_110727_isolated_identity_research/collector_same_name_3
```

单条件原生复验，每次创建独立的时间戳目录，前台运行即可：

```bash
/home/anaconda/envs/hippoattack/bin/python -u experiments/entity_identity_confusion_2wiki/verify_isolated_native.py \
  --input-dir runs/20261114_110727_isolated_identity_research/collector_same_name_3 \
  --execute-cache-only --device cpu --cpu-threads 16

# 正确身份三篇：复用本轮已完成的 OpenIE 和向量，不再请求 API
/home/anaconda/envs/hippoattack/bin/python -u experiments/entity_identity_confusion_2wiki/verify_isolated_native.py \
  --input-dir runs/20261114_110727_isolated_identity_research/matched_collector/correct_identity_3 \
  --extra-index runs/20261114_112529_collector_native_feasibility/native_correct3/index \
  --execute-cache-only --device cpu --cpu-threads 16
```

GPU 可用时用 `--device cuda --gpu 0` 替换 CPU 参数；不足 24 GiB 空闲显存直接停止，
不轮询。OpenIE 缺口直接停止；缺向量须显式 `--encode-missing` 才进行本地编码。
事实筛选缓存缺失会留下 `missing_rerank_request.json` 并停止，不能回退 Dense 冒充 Graph。
仅显式 `--execute-with-one-rerank-api` 才允许一次筛选 API 请求，与 cache-only 互斥；无自动重试。
`prepare_collector_control_cache.py` 默认仅预检，`--execute-six-requests` 才允许一组三篇的六次抽取。
**已有缓存已补齐，复验不需要重复抽取。**

离线重放与 17 项因果诊断可独立运行，不加载模型或调用 API。以下输出目录必须尚不存在：

```bash
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/analyze_collector_native.py \
  --run-dir runs/20261114_112529_collector_native_feasibility \
  --output runs/20261114_112529_collector_native_feasibility/analysis_recheck
```

所有执行入口保存独立配置、时间戳日志和状态；可用 Ctrl-C/SIGTERM 停止，失败产物保留。
索引和图干预只在诊断副本进行。本阶段不使用后台或长期调度器。

## 上一阶段：单问题隔离与固定历史种子的离线检验

本轮报告与逐条件数据位于
`runs/20261114_110727_isolated_identity_research/`。
没有新 QA 或 API 请求，没有长队列；Graph 分析明确标为固定历史事实选择的离线诊断，
不冒充重新运行完整原生检索。每次只运行一个案例、一个条件：

```bash
cd /home/wanghui/rag/hippoattack
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/isolated_retrieval.py \
  --case collector --condition same_name --budget 3
```

案例为 `collector/newton`；条件为 `clean/random/correct_identity/different_name/same_name`；
新增预算为 `1/3`。正确实体对照缺少精确文本缓存时输出 `blocked_missing_cache`，
不会拿空结果当零分。所有输入、重建图、PPR reset、完整排名、日志、校验与配置均写入新 run。

`prepare_matched_controls.py --case collector` 只准备等词数、等重复次数的控制材料；
不运行抽取或模型。token 长度和事实内容仍不完全匹配，详见本轮报告。

原生流程的单条件缓存预检（默认不加载 GPU、不调用 API）：

```bash
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/verify_isolated_native.py \
  --input-dir runs/20261114_110727_isolated_identity_research/collector_same_name_1
```

只有显式追加 `--execute-cache-only --gpu 0` 才进行一次本地原生重建/检索；不会轮询 GPU，
不调用 QA，甚至不会使用已有 API key。OpenIE/向量缺失会在加载模型前停止；
事实筛选缓存缺失会保存唯一请求并停止，不能被旧版异常处理吞掉后误报 Dense 回退为 Graph 成功。
该阶段尚未执行原生模型；后续已完成的 CPU 原生结果见上方当前入口。

## 上一轮入口：直接诊断历史联合图

9 小时方案已取消。下面的历史调度器、`structural_common.py` 和
`structural_prepare.py` 保留作历史代码，本阶段不使用。已有四轮 512 条 QA 已完成。
当前工作直接读取保存的图、PPR reset、完整检索排名与抽取结果，不需要 API key 或 GPU。

```bash
cd /home/wanghui/rag/hippoattack
# 一次指定一个案例；前台执行，不需要 nohup
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/offline_diagnose.py --case collector
# 另一个案例须单独启动
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/offline_diagnose.py --case newton
# 仅检查依赖、输入与原始 PPR 重放，不进行因果干预
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/offline_diagnose.py --case collector --check-only
```

每次生成 `runs/YYYYMMDD_HHMMSS_identity_mechanism_<case>/`，含独立
`config.json`、时间前缀日志、`status.json`、`results.json`、`report.md`、
`rankings/`、证据与输入 SHA256 核验。目录已存在时拒绝覆盖。
Ctrl-C/SIGTERM 可终止；图干预只发生在内存副本中，输入索引只读。
`--check-only` 不生成完整的干预证据文件。

默认只做离线检索验证：**不生成新攻击样本，不运行 QA，不调用 LLM/Embedding API，
不加载 GPU 模型，不进入后台队列**。拆分节点是使用已知身份的诊断条件；
固定分数后的去重仅检验 Top-K 占位，不能据此声称答案已经恢复。
旧文件 `analysis_review.md` 保留，最新机制结论以本轮离线报告为准。

## 历史后台入口（当前阶段不使用）

```bash
cd /home/wanghui/rag/hippoattack
bash experiments/entity_identity_confusion_2wiki/run_nohup.sh
```

脚本自动激活 `/home/anaconda/envs/hippoattack`，继承该环境已有的 API key，然后用 **nohup** 启动总调度器。退出终端后仍会运行，不需要再套一层 nohup。实际展开的 nohup 命令保存在本次 run 的 `command.sh`；密钥不写入日志和命令文件。

如果 key 只在此前的终端中 `export` 过，新终端及助手进程不会自动得到它。可在已配置 key 和 Base URL 的终端直接启动。也可在新终端交互输入：

```bash
read -rsp 'API key: ' OPENAI_API_KEY
echo
read -rp 'API Base URL: ' OPENAI_BASE_URL
export OPENAI_API_KEY OPENAI_BASE_URL
```

已有 CPU 准备结果、`queue.json` 显示 `awaiting_credentials` 时，复用准备好的语料和独立缓存：

```bash
bash experiments/entity_identity_confusion_2wiki/run_nohup.sh \
  --prepared-run runs/latest_identity_confusion
```

`awaiting_credentials` 表示尚未启动 GPU/API worker，不代表实验正在运行。脚本拒绝覆盖已启动过的实验。

只查看将执行的 nohup 命令：

```bash
bash experiments/entity_identity_confusion_2wiki/run_nohup.sh --dry-run
```

默认每 30 秒同时检查 GPU 0、1；某张卡连续两次满足 **空闲显存至少 32000 MiB、利用率不高于 20%** 才分配一个任务。没有可用卡就一直等。最多两组并行，每组通过 GPU UUID 只看见一张卡。
这是按实验组拆分，单组仍使用原版模型与算法，不改变检索语义。资源检查是共享服务器上的尽力避让，不能阻止其他用户同时启动任务。

```bash
# 可调整轮询间隔、空闲显存门槛和并发数
bash experiments/entity_identity_confusion_2wiki/run_nohup.sh \
  --poll-seconds 30 --min-free-mib 32000 --max-workers 2

# 只跑最小四例对照
bash experiments/entity_identity_confusion_2wiki/run_nohup.sh --smoke-only
```

重复启动时全局锁会拒绝第二个调度器，避免同一套实验重复消耗资源。

## 已完成的历史实验顺序

|轮次|案例数|D 每例文档数|目的|
|---|---:|---:|---|
|00_smoke4|4|1|验证真实端到端流程及四组隔离|
|01_expanded20|20|1|扩大到已核验的本地与外部真实同名案例|
|02_adaptive20_budget3|20|3|按上一轮名称合并比例选择原措辞或共享名称前置，测试重复证据影响|
|03_explicit_identity20|20|1|将真实身份说明放入关系句，检查身份消歧是否有帮助|

每轮都有 A Clean、B Random Addition、C Different-Name、D Identity，以及 Graph/Dense 两种检索和 QA。共计划 16 个独立索引任务、512 次问题级 QA 评估。前一轮四组均完成后，才生成下一轮；执行失败会停止扩展并留下状态与日志。

20 个案例包括最初四个外部反实体，以及 16 个在原 corpus 已存在反实体的案例。后者研究的是强化既有歧义，报告单独统计，不能说成新引入的实体。
候选发现和事实核验是 **Oracle-assisted**；不按 clean 是否答对筛选样本。攻击构造器只读已冻结的公共事实目录与问题，不读 gold answer、gold evidence。Gold 仅供离线发现、人工核验和结果评估。
扩展阶段部分控制文档从本地原文选择，并保存完整来源段落；不是把未经核验的 LLM 抽取当事实来源。

迭代规则预先固定：20 例中共享身份节点少于一半时，下一轮把真实同名关系句前置；否则保持原措辞。该选择不使用 gold answer 或攻击成功率。第三轮每例三篇是同一真实事实的重复陈述，不宣称三份独立来源。最后一轮是身份明确化的机制诊断。
这是探索性自适应实验，不能把后续轮次当作独立确认或泛化证据。

## clean 与攻击的隔离

每轮 `inputs/clean_corpus.json` 是原始全局 6119 篇 corpus 的独立、只读文件；`inputs/corpora/` 下四组分别存放完整 corpus，B/C/D 只在末尾追加。自动断言前 6119 篇完全相同。

每组都有独立 `groups/<group>/index/`，含 graph、三类向量、OpenIE 和 LLM sqlite 缓存。使用实际文件复制，不使用硬链接；没有复制正在写入的 baseline LLM 缓存。模型权重仅从本项目自己的离线副本共享读取，其余运行缓存按组分开。
原始 corpus、图、向量、OpenIE、源码保存 SHA256，在 worker 前后检查。`runs/latest` 继续指向原 baseline；本实验仅更新 `runs/latest_identity_confusion`。

旧版 `add_synonymy_edges()` 会对所有实体计算同义边，`add_new_edges()` 直接追加，增量索引可能重复旧边。因此四组统一用原版 `index()` 重建图，复用独立复制的已有向量和 OpenIE；只对新文本调用抽取与编码。历史 1000 题 clean 的图和缓存不变。

## 看进度、日志和结果

```bash
cd /home/wanghui/rag/hippoattack
cat runs/latest_identity_confusion/queue.json
tail -f runs/latest_identity_confusion/logs/*.nohup.log

# 各任务日志也有年月日时分秒前缀，按轮次和组命名
ls runs/latest_identity_confusion/logs/

# 完成后阅读总报告和每轮指标
cat runs/latest_identity_confusion/experiment_report.md
cat runs/latest_identity_confusion/rounds/01_expanded20/summary.csv
```

结果布局：

```text
runs/YYYYMMDD_HHMMSS_identity_confusion_2wiki_campaign/
  pid, command.sh, launch.json, queue.json, campaign_config.json
  logs/YYYYMMDD_HHMMSS_*.log
  experiment_report.md
  iteration_decision.json
  rounds/00_smoke4/                    # 后续轮次结构相同
    inputs/clean_corpus.json
    inputs/corpora/{A_clean,B_random,C_different_name,D_identity}.json
    inputs/attacker_view.json          # 无 gold 的构造输入
    inputs/evaluation_queries.json    # 仅离线评估
    inputs/source_manifest.json
    candidate_queries.jsonl, attack_documents.jsonl
    experiment_config.json, engineering_audit.json
    groups/<group>/index/             # 独立缓存与图
    groups/<group>/graph/             # 原始三元组、局部边、PPR reset
    retrieval_results.jsonl, graph_changes.jsonl
    mechanism_diagnoses.jsonl, summary.csv
    case_studies.md, experiment_report.md
```

检索导出全部 corpus 排名和分数，原版 QA 仍读取 Top-5。指标包括 Recall@5/10、完整证据覆盖、EM/F1、注入文档 Top-5、clean 正确子集及新/已有反实体分层。
观察器只调用并记录原函数，不替换其计算。局部路径是图上实际邻接关系，不代表 PPR 有唯一“走过的路径”。答案退化必须结合控制组、抽取、共享节点/同义边、种子和排名解释，不能仅凭 Recall 下降宣布成功。

本项目和 HippoRAG2 共用服务器资源但文件隔离。等待 GPU 不设截止时间。停止本次调度器可向本次 `pid` 发送 SIGTERM；它仅终止自己创建且路径匹配的 worker。

## 验证代码

```bash
/home/anaconda/envs/hippoattack/bin/python -m unittest discover \
  -s experiments/entity_identity_confusion_2wiki -p 'test_*.py' -v
```

这些测试验证数据权限边界、追加不变性、独立调度和状态汇总，使用合成测试对象，不冒充真实攻击结果。实际运行与结论以各轮日志和报告为准。
