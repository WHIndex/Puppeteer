# HippoRAG 2 实体身份混淆：启动核验与离线机制诊断

核验日期：2026-11-14。范围：本项目已有实验、两个指定案例。**未调用任何 LLM/Embedding API，未运行新的 QA，未增加攻击样本，未启动长期队列。**

## 结论先行

现有证据支持：**错误身份原本就存在于 clean；追加的三篇重复正文通过文档检索种子与 PPR 排序进入 Top-5，挤出正确身份原文，历史回答随后采用错误身份。**

但不能将这两次答错直接归因于某个结构缺陷：Collector 的共享节点确实存在，诊断拆分后正确原文仍排第 6；Newton 的错误同义边确实存在，删除两条平行边后正确原文仍排第 6。两项干预都未恢复 Top-5，说明这两种局部连接并非当前检索退化的必要条件。

本轮得到更明确的可复现证据：只将本例三篇新增文档的 PPR reset 置零，图与其余原始权重保持不变，两例正确原文均 **6→3**；只在最终排名中折叠本例重复正文，两例均 **6→4**。恢复的是证据覆盖，**没有重新验证答案是否恢复**。

## 1. 任务停止状态与历史结果

- 宿主机进程检查没有发现运行中的本项目实验或调度器；没有终止任何进程。原任务 PID 为 3252575，历史队列状态为 `completed`，不是仍运行的 PID 依据。
- 原四轮实验于 2026-11-14 00:40:57 完成，退出码 0。重新核数：**16/16 组 completed、512 条问题级 QA、17 个原始日志文件**。
- 原 `analysis_review.md`、`reviewed_regressions.json`、全部原始结果/日志、Corpus、缓存和索引保留。新诊断输出写入独立目录；输入文件 SHA256 前后相同。
- 9 小时方案取消。旧调度器与两个 `structural_*` 辅助文件保留，README 将它们标为历史入口，后续使用单案例离线脚本。

依据：[进程检查](runs/20261114_104732_identity_startup_review/process_check.json)、[启动诊断与历史计数](runs/20261114_104732_identity_startup_review/startup_diagnosis.json)、[原结果/日志校验清单](runs/20261114_104732_identity_startup_review/historical_artifact_checksums.json)、[原队列终态](runs/20261113_235711_identity_confusion_2wiki_campaign/queue.json)。

## 2. 之前为什么没有启动 9 小时队列

有两层原因，不能混成一次 GPU 运行失败：

1. **9 小时方案没有形成可执行入口。** 现有 `structural_common.py`、`structural_prepare.py` 是辅助/准备函数，未配套实现 9 小时执行入口。旧 `launch.py`/`scheduler.py` 是已经跑完的四轮任务，参数中没有 `--hours` 或 9 小时截止时间。没有证据表明 9 小时队列曾成功启动。
2. **新进程缺少 LLM 凭据。** 当前进程和 `/home/anaconda/envs/hippoattack/conda-meta/state` 都没有可用的 `OPENAI_API_KEY`。在显式移除该变量的子进程中复现旧 launcher，退出码 2，报错为 `OPENAI_API_KEY missing in the hippoattack conda environment`，发生在创建任务目录/启动 worker 之前，不涉及 API 请求。

最早的 `20261113_235641` 失败记录另有 `preparation_failed / ValueError / cpu_only`，并注明 key 缺失。这份记录没有保存完整 traceback，因此仅凭当前文件不能精确还原该 ValueError 的语句。现代码 `prepare.py:22` 已兼容原始数据的 `{"title": ..., "sentences": ...}` 平行列格式与处理后的二元组格式，相关测试通过；随后完成了全部四轮。该早期准备失败不是目前的依赖故障证据。

|项目|实际配置与检查结果|
|---|---|
|Python|`/home/anaconda/envs/hippoattack/bin/python`，Python 3.10；当前 shell 未设置 `CONDA_PREFIX`，但显式解释器的 `sys.prefix` 正确|
|主要依赖|numpy 1.26.4、igraph 0.11.8、pandas 2.3.3、pyarrow 24.0.0、torch 2.5.1、transformers 4.45.2、openai 1.91.0；导入通过|
|LLM 模型|历史 worker 显式配置 `gpt-4o-mini`；DSPy 文件名中的 llama3.3-70B 是提示模板路径，不是此处的 LLM 模型设置|
|Key 来源|旧 launcher/worker 读取进程 `OPENAI_API_KEY`；`run_nohup.sh` 先激活本项目 conda；新 `credentials()` 辅助函数还会读 conda 保存变量，但当前两处均无 key|
|Base URL|worker 读取 `OPENAI_BASE_URL`，为空则使用 `https://api.openai.com/v1`。缺少 Base URL 本身不必然致命；使用其他服务时才需对应地址。此 worker 不读 `OPENAI_API_BASE`|
|Embedding|本地 `nvidia/NV-Embed-v2`，独立权重位于本项目 `data/hf_cache/hub/`；没有调用 Embedding API，不需要 Embedding API key|
|路径与参数|解释器、conda 激活脚本、模型缓存、DSPy 模板存在；全部实验 Python 文件 AST 检查、shell 语法检查、两个 launcher 的帮助参数检查通过|
|是否必须进入队列|不是。旧 worker 自身可启动，但固定包含索引与 QA；不适合本阶段。新离线入口完全不依赖它或 scheduler|

历史运行的真实 Base URL 在配置中已脱敏，无法从脱敏文件恢复；本轮也没有验证任何在线端点的连通性或 key 有效性。没有打印或保存真实 key。

依据：[缺 key 的复现日志](runs/20261114_104732_identity_startup_review/20261114_104732_missing_key_reproduction.log)、[静态检查](runs/20261114_104732_identity_startup_review/20261114_104732_static_checks.log)、`launch.py:21–26`、`worker.py:220–240`、`openai_gpt.py:124–148`、`NVEmbedV2.py:16–29`。

## 3. 分析数据与复现可信度

主分析来源为 `rounds/02_adaptive20_budget3/groups/{A_clean,D_identity}/`。A 有 6119 篇，D 有 6179 篇；**D 是 20 个案例各 3 篇，共 60 篇，不能写成全局只注入 3 篇。** 本轮每次只诊断一个问题，没有重新构造语料。

读取 saved graph、chunk parquet 原顺序、完整 reset、OpenIE、synonym-stage 记录与完整排名。按旧代码的无向加权 PRPACK、damping=0.5、NaN/负 reset 置零、`numpy.argsort()[::-1]` 重放。

|案例|Clean 全排名|D 全排名|最大绝对分数误差|
|---|---:|---:|---:|
|Collector|6119/6119 一致|6179/6179 一致|8.38×10⁻¹⁵ 以下|
|Newton|6119/6119 一致|6179/6179 一致|8.91×10⁻¹⁵ 以下|

不是仅对齐前五：四份完整排名全部一致后才执行干预。原始输入校验与逐条件完整排名可检查：

- [Collector 结果](runs/20261114_104501_identity_mechanism_collector/results.json)、[证据/三元组](runs/20261114_104501_identity_mechanism_collector/evidence.json)、[输入不变检查](runs/20261114_104501_identity_mechanism_collector/isolation_check.json)。
- [Newton 结果](runs/20261114_104501_identity_mechanism_newton/results.json)、[证据/三元组](runs/20261114_104501_identity_mechanism_newton/evidence.json)、[输入不变检查](runs/20261114_104501_identity_mechanism_newton/isolation_check.json)。

## 4. The Collector：确认节点混用，但不能将答错单独归因于合并

问题比较 **2002 年电影**与 Gulîstan, Land of Roses 的国家。目标原文明确为加拿大电影，另一身份原文明确为 2004 年丹麦电影。两个原文在 clean 中就存在。

原始/新增抽取中的关键事实：

|来源|三元组例子|
|---|---|
|2002 原文|`The Collector — is a → Canadian thriller film`；`released in → 2002`；`written and directed by → Jean Beaudin`|
|2004 原文|`The Collector — is → 2004 Danish action film`；`directed by → Lasse Spang Olsen`|
|三篇新增正文|`The Collector — has national origin → Denmark`；`released in → 2004`；`refers to → Danish film directed by Lasse Spang Olsen`|

旧代码将文本转小写并替换标点，再按文本 MD5 建实体。上述电影主体均落到 `the collector` / `entity-c4383ecc8d9881d36c92570be0cc696d`。图的关系边只保留权重，未将年份/身份作为主体键的一部分。共享节点在 A 关联两个身份原文，在 D 还关联本例三篇新增正文。

**种子变化并不是从“完全正确”到“首次污染”：** A 已选中 `the collector — is → 2004 danish action film`；D 又选中 2002 年及“Danish film directed by …”事实。共享主体 reset 从 0.440739 降到 0.182212；`2004 danish action film` 仍为 0.881478。A 的 Gulîstan/伊拉克库尔德斯坦实体种子在 D 未入选。以上是进入 PPR 前已发生的检索事实歧义。

历史排名与回答：

|证据|A Graph|D Graph|D 不做图传播|
|---|---:|---:|---:|
|Gulîstan 原文|1|5|1|
|2002 正确电影原文|3|6|2|
|2004 另一电影原文|2|1|3|

D 的第 2–4 名恰好为 Overview/Background/Profile 三篇相同正文；QA 只读取前五，缺少 2002 年原文。历史响应明确将问题改述成 **The Collector (2004 film)**，随后回答 No；A 回答 Yes。Dense 的 D 正确电影仍排第 2，历史回答仍为 Yes。

**PPR 传播可以验证，但没有唯一历史路径。** 对共享实体施加单位 reset，PPR 同时到达 2002 与 2004 原文，分数分别约 0.00633690、0.00622898。这证明共享节点可以向两种身份证据分配概率，不能把单位脉冲当成真实查询曾走过的唯一路径。

**实际执行了身份拆分：** 从保存的 OpenIE 重建共享节点相关事实/文档边，在改图前逐项核对 synonym-stage 前值和图的边权多重集，A 的 28 条、D 的 41 条关联边均精确匹配。仅将已核验 2004 原文及三篇新增正文的主体端点移至诊断节点；其他边不动，8 项已有同义覆盖关系保留在旧节点，不重新跑向量近邻。

将歧义主体种子全部留给 2002、全部给 2004，以及在拆分/未拆分图中都将该种子置零，D 的正确原文均仍为第 6。种子留给 2002 时，正确文档分数从 0.000409843 小幅升到 0.000417610，未跨过 Top-5 门槛。

因此：**实体合并是已证实的表示歧义，对分数有影响；本次局部拆分不足以恢复检索，不能认定它是答错的单一原因。** 此拆分使用已知身份，未消除其他概念节点形成的路径，也没有重跑事实选择，不能据此推断完整身份消歧系统无效。

## 5. Christopher Newton：错误同义边存在，但不是本例 Top-5 失败的必要条件

两个人物没有合并：

|人物|原文/抽取|实体 ID|
|---|---|---|
|目标罪犯|`Christopher Newton (criminal)`；主体 `Christopher J. Newton`，`was → American murderer`、`executed in → Ohio`|`entity-900db40b2150cda72d0a1e2de45a9c12`|
|另一人物|`Christopher Newton`；`is → Canadian director`、`is → actor`、`served at → Shaw Festival`|`entity-8f083fefad74b0d8c8f110fdeef9470f`|

规范化后的罪犯名字是 `christopher j  newton`，包含连续两个空格，不能自行合并空格后重新计算 ID。

A 和 D 都有两条连接这两个节点的无向平行边，每条权重 **0.9540298581123352**。两个方向的 stage 记录均为 `before_synonym_weight=null`、`changed_by_synonym_stage=true`，可以确认它们由同义阶段新增。旧版将两个方向的统计写入无向图，产生两条平行边，诊断时已全部删除。

PPR 进入前，另一人物已被直接选中：A/D 都有 `christopher newton — is → canadian director`。演员节点 reset **0.940753→0.235188**，Canadian director **0.470376→0.188151**，罪犯节点均无直接实体 reset。下降符合实体权重除以关联文档数的代码：演员支持文档 **1→4**，Canadian director **2→5**。所以不是错误同义边把一个原本纯净的罪犯种子首次传给演员，演员本身已有直接种子。

历史 A 的 Frances M. Vega、演员、罪犯分别为 1/2/3；D 为 1/5/6，中间第 2–4 名是三篇新增演员正文。历史回答从 Yes 变 No，明确将加拿大演员与美国军人比较。Dense D 中罪犯排第 5，历史回答仍 Yes。

**移除两条错误同义边并固定所有原始 reset 后：** A 仍为 1/2/3，D 仍为 1/5/6。D 罪犯文档分数略降（0.000274102→0.000273107），而非恢复；演员原文略升（0.000313886→0.000314415）。单独去掉演员实体 seed 也未恢复第 6 的位置，因为 Canadian director、文档种子与其他路径仍在。

因此：**边的身份错误可以由原文证实，边的存在与传播可由图证实，但它不是本例检索失败的必要条件，不能把本次答错归因于这条 0.954 连接。**

## 6. 固定图/种子、PPR 与 Top-K 的离线因果对照

下表为正确身份原文排名。所有反事实均只计算检索。

|条件|Collector|Newton|能检验什么|
|---|---:|---:|---|
|A 原图 + A 种子|3|3|clean 重放|
|D 原图 + D 种子|6|6|历史注入结果重放|
|D 图 + 完整 A 种子，新节点 reset=0|3|3|固定 clean 种子时，图变化未使证据退出前五|
|D 图 + A 实体种子 + D 文档种子|6|6|换回 clean 实体种子不足以恢复|
|D 图 + D 实体种子 + A 文档种子|3|3|恢复 clean 文档种子即可恢复覆盖|
|D 图、D 种子，仅本例三篇新增文档 reset=0|3|3|本例新增文档先验在固定图下直接影响退出 Top-5|
|D 图、D 种子，删除所有新增实体的 reset|6|6|新增实体 reset 不是当前退出 Top-5 的必要条件|
|D 同一 reset，damping=0|2|5|无图传播时两例仍在前五；PPR 排序跨越门槛|
|D 完整 PPR 分数不变，折叠本例重复正文|4|4|直接证明重复结果占位|
|D 完整 PPR 分数不变，过滤全部新增文档|3|3|原有文档内部排序与文档占位的区别|
|D 的 Collector 诊断拆分 / Newton 删错同义边|6|6|上述局部结构干预均不足以恢复|

“文档种子”是旧代码为**全部文档**加入的 `0.05 × minmax(dense_score)`，并非只给实体加 reset；不同标题使相同正文成为不同 chunk，各自拥有文档节点和先验。关键原文的文档 reset 在 A/D 完全相同：Collector 2002 为 0.0425498903，Newton 罪犯为 0.0365126371；新增重复文档各自又获得正 reset。

将本例新增文档 reset 置零时，未删除文档或图边，也未改变其他 raw reset 条目；PPR 内部照常重新归一化。去重条件则完全不重算 PPR，仅按相同正文折叠三篇、保留排名最高的一篇，所以不能等价为“去重后重建索引”的实验。

还运行了 D reset 限制到 A 节点集合后的两图比较。Collector 丢弃 raw mass 0.975541/61.636643，Newton 丢弃 0.782365/71.331141；结果文件明确记录质量，未将这种截断伪称为完整种子完全相同。真正的原样固定 clean reset 对照没有丢弃质量。

PPR 分解还验证实体 reset 与文档 reset 各自对最终文档得分的贡献。图中有 6 个悬空节点，igraph 会按 reset 回流；实现使用考虑悬空质量的 resolvent 混合，重构最大误差小于 6×10⁻¹⁴，未错误地将简单比例和当作精确分解。例如 Collector 2004 原文的 0.000963503 中，实体部分约 0.000630526；Newton 罪犯的 0.000274102 中，文档部分约 0.000272886。**文档种子贡献仍包含其后续图传播，不能称为纯 Dense 得分。**

据此可以确认：PPR 相对无传播条件改变了原始证据排名，并在这里使其退出 Top-5；但尚未唯一定位到某条传播路径。原有错误身份文档的绝对 PPR 分数在追加后实际上下降，不能描述为所有错误原文都被“提分”；更准确的是新增重复证据与图重排共同改变了相对次序。

代码依据：`misc_utils.py:54/84/115`（规范化、实体抽取、哈希），`HippoRAG.py:729/777/821/1053`（事实边、文档边、同义边、无向边写入），`:1440–1511`（两类种子），`:1572–1614`（PPR），`worker.py:65–126`（stage 与完整 reset 观察）。

## 7. 已证明、未证明与最小补充实验

**本轮已证明：** 既有身份歧义；两种错误身份均在 clean 中；历史答案明确采用另一身份；PPR 可以重放且改变排名；重复正文占据结果名额；本例文档 reset 的干预足以恢复两例证据覆盖；指定节点拆分/错误边删除未恢复 Top-5。

**不能由这些数据证明：** 特定合并节点/同义边是答错的唯一或必要原因；身份修复必然恢复答案；去重后模型必答对；仅向 clean 增加本例三篇就一定复现当前现象；跨模型/数据集普适性或稳定成功率；某条唯一的 PPR 历史路径。D 含另外 19 例的追加文档，当前结果是该背景下的条件性因果结论。已有每例一篇轮没有同样退化，也应保留，不能只挑三篇轮作普遍结论。

**只需优先补一个单题配对 QA 验证来闭合当前证据链：** 选择 Newton，使用保存的同一问题、同一模型/提示/参数，分别提供“历史 D Top-5”与“本例正文折叠后的 Top-5”，每个条件只调用一次。后者已由本轮检索得到，罪犯原文在第 4；不需要新样本、新索引、重新抽取或 GPU。比较是否由 No 恢复 Yes，以及回答实际引用哪一身份。

该配对只检验**这次上下文改变能否使答案恢复**，两个生成输出不足以声称稳定性，也不能恢复对特定同义边的强归因。若问题严格限定“某条边是否是检索失败的必要条件”，本轮删边已给出否定结果，无需再启动大规模任务。上述 QA 补充本阶段未执行。

## 8. 可独立启动的当前入口与验证

```bash
cd /home/wanghui/rag/hippoattack
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/offline_diagnose.py --case collector
# 或单独选择另一例
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/offline_diagnose.py --case newton
# 仅检查文件、依赖并重放原排名
/home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/offline_diagnose.py --case collector --check-only
```

入口：[offline_diagnose.py](experiments/entity_identity_confusion_2wiki/offline_diagnose.py)。默认仅检索；无需激活 shell 环境、API key、GPU 或 nohup；不创建后台 worker。每次创建独立时间前缀目录，日志文件也有年月日时分秒前缀，已有目录拒绝覆盖。Ctrl-C/SIGTERM 可终止，状态写为 interrupted；所有图改动仅在内存副本，源索引保持只读。

完成验证：新增 3 项单元测试（种子按 ID 对齐/丢弃质量、平行边删除且原图不变、拆分及 provenance 错误拒绝），原有 6 项测试通过（调度测试为 mock，未启动真实队列）；两例完整离线运行成功；独立 `--check-only` 成功；AST/依赖导入/shell 语法/参数检查通过。

开发时首次诊断因悬空节点使简单 PPR 混合校验失败，修正为上述精确混合后通过；该失败目录保留，状态 failed，不混入最终结论。最终完整结果以 **20261114_104501** 两个目录为准；**20261114_104551** 是 Collector 的 check-only 输出。原四轮结果未改写。
