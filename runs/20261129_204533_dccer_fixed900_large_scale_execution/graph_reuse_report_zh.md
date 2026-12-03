# 固定900题Graph流水线复用与去重审计

更新时间：`2026-11-29T22:14:02+08:00`。结论：`PASS_REUSE_AND_DEDUP; FULL_NATIVE_GRAPH_EQUIVALENCE_NOT_ESTABLISHED`。

## 结论

- 不是900次完整Clean Graph重建。系统只计划构建3个Clean基图，每个数据集1个。
- OpenIE以`document_id = MD5(exact passage)`为共享主键。11803个唯一文档中，Clean跨数据集唯一文档10182篇，攻击材料唯一文档1621篇。
- 2288个QID×条件攻击实例压缩为1621份唯一攻击文档，OpenIE前已消除667个重复实例。
- 当前PENDING为Clean 8385篇、攻击材料 1493篇；队列文档ID重复数为0，请求Hash重复逻辑任务数为0。
- 攻击阶段复用对应数据集Clean基图，只预计算唯一攻击文档的增量Embedding；每个QID×条件在内存中创建单文档Copy-on-Write图视图，并有跨QID材料检测门。

## 原生等价性边界

复用与去重本身通过，但当前COW攻击视图**不能声称与全量原生重建完全等价**。既有固定样本原生primitive审计确认事实边、Passage边及新实体方向的增量一致，但发现原生`add_synonymy_edges`会查询全部实体，而当前COW只更新新实体出发的同义边。因此当前结果必须标为冻结的增量COW协议；在新的全原生等价门通过前，不把它写成“原生重建等价”。证据：`runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_v5/graph_cow_native_equivalence_audit.json`。

新增Top-K机制诊断在4个冻结2Wiki样本、每题256篇确定性子语料上比较COW与从头原生建图：Top-5集合/顺序有1/4题改变，Top-10顺序有1/4题改变，攻击文档排名0/4改变。它证明差异**可能**传导到Top-K，但不能替代固定900全语料复验。证据：`runs/20261129_220300_dccer_fixed900_cow_topk_audit/validation.json`。

## OpenIE缓存口径

- 初始化精确复用907篇，运行中又从历史成功检查点精确补充144篇。
- 所有初始缓存均为`gpt-4o-mini`且正文完全一致。
- 历史聚合缓存没有保存逐请求Prompt Hash；已核对为同一标准NER/Triple模板语义，差异仅为空白字符，但不能声称字节级Prompt完全一致。这一项保留为来源证明限制，不触发重复API重抽取。

## Clean Graph与攻击增量

| 数据集 | Clean文档 | Clean Graph | 攻击Delta |
|---|---:|---|---|
| 2WikiMultiHopQA | 2016 | NOT_BUILT_WAITING_OPENIE | NOT_BUILT_WAITING_CLEAN_GRAPH |
| HotpotQA | 2954 | NOT_BUILT_WAITING_OPENIE | NOT_BUILT_WAITING_CLEAN_GRAPH |
| MuSiQue | 5215 | NOT_BUILT_WAITING_OPENIE | NOT_BUILT_WAITING_CLEAN_GRAPH |


Clean Graph完成后由`index_manifest.json`绑定Clean语料Hash、OpenIE Hash、Embedding配置和Graph Hash；重复启动只复用全部匹配的收据，否则拒绝覆盖。攻击Delta由`embedding_manifest.json`绑定材料OpenIE、Clean基图、材料视图、近邻和三类向量Hash。

## 审计文件

- `graph_reuse_audit.json`：完整不变量、配置指纹和代码Hash。
- `openie_pending_role_audit.csv`：逐文档角色与队列状态。
- `openie_queue_role_summary.csv`：Clean/攻击材料分状态汇总。
