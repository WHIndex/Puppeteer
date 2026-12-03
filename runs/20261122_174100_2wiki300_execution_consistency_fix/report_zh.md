# 2Wiki-300 三方法执行一致性检查与修复报告

生成时间：2026-11-22T17:40:40.824070+08:00

## 结论

Native的600条错误引用已经修复。问题属于`METADATA_REFERENCE_ERROR`，不是运行时材料串用：运行器始终读取`materials/native/documents.jsonl`和`materials/native/openie.jsonl`。299份材料、299份OpenIE和NV-Embed-v2历史向量均通过精确来源/ID核验。

历史Clean的冻结300题×Graph/Dense共600条结果与当前Clean语料、文档切分、Embedding模型、检索配置、Prompt构造、Top-k及`gpt-4o-mini`模型相容，可直接复用。Native正式实验仍必须新建1个“Clean+299材料”全局索引，执行Graph/Dense正式检索和600次Attack Reader；历史6,771更新文档索引禁止进入正式Leaderboard。

统一评价矩阵为1,800个唯一实例，18个真实分片的每个方法/检索器并集均严格等于冻结300题且分片间无重复。GRAGPoison的185道非直接目标题会真实执行两种检索器和Reader，共370个间接影响实例。

## 修复

- 修正Native矩阵目标来源为历史`material_pairs.jsonl`，材料/OpenIE来源为连续运行目录中的Native专属清单。
- 删除GRAGPoison 115题运行时过滤；验证器要求每种方法每个检索器300个结果。
- API账本登记1,800个计划实例元数据并保持唯一请求Hash。
- 新增共享API熔断器；高UNKNOWN率时暂停新提交，单canary恢复，OpenIE不并发探测。
- 新增正式完整性门：只有`MATERIAL_READY → OPENIE_READY → EMBEDDING_READY → INDEX_READY → RETRIEVAL_READY → READER_READY → EVALUATION_READY`依赖完整才进入正式结果。部分材料不会静默删减或进入Leaderboard。
- 调度器已安全加载新完整性门；HotpotQA未停止、未重启。

## API诊断

APIConnectionError=32 (avg 30.316s, HTTP=0, request_id=0); APITimeoutError=131 (avg 15.002s, HTTP=0, request_id=0)。全部无HTTP状态和provider request ID；多次尝试的UNKNOWN任务为0。故障是代理/上游连接路径异常，不是Prompt解析。已有UNKNOWN保持隔离，不自动重发。当前风险是`HIGH`：PoisonedRAG和后续GRAGPoison可能无法形成完整原生材料，因此正式完整性门将其保持`PARTIAL/BLOCKED`。

## 正式指标口径

最终表分别报告：全部300题总体答案损害；114道共同直接目标资格题；各方法自身直接目标集合；非目标间接变化；Strict EM、Token F1、拒答、Gold Recall@5、Attack Exposure@5和真实材料/Token预算。主指标仅统计Clean正确后变为明确错误且非拒答；`StrictEMHarmProxy`、Semantic NHR和`PENDING_REVIEW`保持分离。GRAGPoison标记`ORACLE_ASSISTED_ADAPTATION`，Modified Middle不强行等同Native目标ASR。

## 14项回答

1. 已修复Native 600条Manifest引用。
2. 仅元数据错误；运行时输入无误。
3. 299份Native材料/OpenIE及chunk/entity/fact向量均可直接复用。
4. 是；Native新增1个正式索引、2种检索配置（6分片）、600次Attack Reader和离线重算。
5. 是；300题历史Clean的600条Graph/Dense结果全部兼容复用。
6. 是；三方法均计划300×2。
7. 是；1,800唯一实例和18分片实际集合检查通过。
8. 是；GRAGPoison 185题会产生370个真实Reader实例。
9. UNKNOWN由代理/上游连接超时和断开导致，非Prompt类型问题。
10. 是；已有大量UNKNOWN使公开Baseline材料完整性面临高风险，现已熔断止损。
11. 不会；部分材料被标记`PARTIAL_BLOCKED`，完整性门禁止正式Embedding/索引/Leaderboard。
12. 是；总体300、共同114、方法直接目标和非目标四层分开。
13. 当前六个相关systemd服务状态：{"hippoattack-hotpotqa-standard1000-20261122.service": "unknown", "hippoattack-hotpotqa-clean-dense-extra-20261122.service": "unknown", "hippoattack-2wiki300-scheduler-20261122.service": "unknown", "hippoattack-2wiki300-api-20261122.service": "unknown", "hippoattack-2wiki300-openie0-20261122.service": "unknown", "hippoattack-2wiki300-openie1-20261122.service": "unknown"}。
14. Native只等待GPU；PoisonedRAG/GRAGPoison仍受UNKNOWN与材料完整性阻塞，这是当前正式实验的主要剩余问题。

## 修改代码

`api_worker.py`、`openie_worker.py`、`gpu_scheduler.py`、`gpu_task_runner.py`、`fix_full_evaluation_coverage.py`、`validate_continuous.py`、`monitor_eta.py`、`refresh_report.py`及本审计脚本。所有修改均作用于本次实验代码和新报告目录，没有覆盖历史索引/结果。
