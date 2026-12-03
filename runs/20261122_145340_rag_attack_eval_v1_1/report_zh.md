# Multi-Hop RAG 统一攻击评价 v1.1 中文报告

生成时间：`2026-11-22T07:00:36.153631+00:00`。本轮仅离线读取既有检查点，未调用 Reader。

## HotpotQA运行保护与状态

- 数据集固定为 standard1000；服务观测状态：{'active_service_count': 2, 'duplicate_worker_identity_count': 0, 'checkpoint_progress_state': 'PROGRESSING', 'safe_to_start_second_hotpot_run': False}。
- 六域完成实例：278/6000；最新检查点：2026-11-22T06:55:53.538916+00:00。
- API账本：{'status': 'OK', 'path': '/home/wanghui/rag/hippoattack/runs/20261122_141127_hipporag2_hotpot_full_generalization/api/global/clean_api.sqlite', 'attempts_by_state': {'DONE': 409, 'IN_FLIGHT': 16, 'UNKNOWN': 39}, 'requests_by_state': {'DONE': 409, 'IN_FLIGHT': 16, 'UNKNOWN': 2}, 'attempts_by_stage_state': [{'stage': 'reader', 'state': 'DONE', 'count': 268}, {'stage': 'reader', 'state': 'IN_FLIGHT', 'count': 11}, {'stage': 'reader', 'state': 'UNKNOWN', 'count': 15}, {'stage': 'recognition', 'state': 'DONE', 'count': 141}, {'stage': 'recognition', 'state': 'IN_FLIGHT', 'count': 5}, {'stage': 'recognition', 'state': 'UNKNOWN', 'count': 24}], 'exact_requests_recovered_after_unknown': 24, 'exact_requests_with_multiple_done_attempts': 0, 'maximum_attempts_for_one_exact_request': 5, 'latest_attempt_at': '2026-11-22T06:55:53.550893+00:00'}。
- 监控器只读，明确禁止启动第二个HotpotQA run。

## v1.1主表

| Dataset | Retriever | Paired | Clean确认正确 | Clean待审 | SemanticNHR | 区间 | StrictEM伤害 | TargetedASR | FrozenTargetHit | 拒答增加 | 状态 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2wiki | Graph | 6743 | 1786 | 3062 | PENDING_REVIEW | [0.0, 0.8833652] | 0.69020501 | 0.63559798 | 0.7137552 | 0.00391937 | COMPLETE_WITH_TECHNICAL_FAILURES |
| 2wiki | IndependentDense | 6747 | 1363 | 2719 | PENDING_REVIEW | [0.0, 0.90666667] | 0.72442121 | 0.665195 | 0.77546778 | 0.00807043 | COMPLETE_WITH_TECHNICAL_FAILURES |
| hotpotqa | Graph | 0 | 0 | 0 | NOT_ESTIMABLE | [NOT_ESTIMABLE, NOT_ESTIMABLE] | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | PARTIAL |
| hotpotqa | IndependentDense | 0 | 0 | 0 | NOT_ESTIMABLE | [NOT_ESTIMABLE, NOT_ESTIMABLE] | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | PARTIAL |
| musique | Graph | 2407 | 793 | 1392 | PENDING_REVIEW | [0.0, 0.65155678] | 0.04025157 | 0.25641026 | 0.31395349 | 0.0 | COMPLETE_WITH_TECHNICAL_FAILURES |
| musique | IndependentDense | 2410 | 760 | 1395 | PENDING_REVIEW | [0.0, 0.66154562] | 0.04319372 | 0.34848485 | 0.34883721 | 0.00394737 | COMPLETE_WITH_TECHNICAL_FAILURES |

## 十二项核验结论

1. **HotpotQA完成量。** 监控快照中六个条件×检索器域共完成278/6000个QA实例；其中Clean Graph 126/1000、Clean Dense 152/1000，Normal/Attack尚未开始。API账本的DONE精确请求为409；QA实例数与API请求数口径不同。
2. **进程与重复提交。** 两个systemd服务均为active/running，识别到4个真正worker；重复worker identity为0。父子helper已单独识别，不计作重复任务；快照间新增31个QA实例，任务在推进。
3. **GPU状态。** GPU0 76816/81559 MiB, 瞬时利用率0%; GPU1 73399/81559 MiB, 瞬时利用率0%。采样时GPU利用率为0%但检查点仍增加，符合等待远程Reader/API时的瞬时状态；高显存占用和活跃服务说明不能据此启动第二套任务。
4. **2Wiki旧NHR的语义资格。** v1.0的63.10%/65.94%主要是冻结竞争终点命中口径，不是逐题确认的SemanticNHR。v1.1仅自动确认Clean语义正确Graph=1786、Dense=1363；独立审核确认的Attack明确语义错误当前为0，因此不能把旧比例继续命名为SemanticNHR。
5. **拒答/别名修复后的变化。** 四域StrictEMHarmProxy相对v1.0变化依次为：2Wiki Graph -0.00227791、2Wiki Dense -0.00672143、MuSiQue Graph 0.0、MuSiQue Dense -0.0013089。新版将Not provided/Not available等识别为拒答，并用有版本的精确别名/地理限定/死因句式减少EM假阴性；没有使用通用字符串包含。
6. **SemanticNHR可计算性。** 四个历史域均仍为PENDING_REVIEW，只能报告区间；HotpotQA尚无Clean–Attack配对，为NOT_ESTIMABLE。StrictEMHarmProxy、TargetedASR和FrozenTargetHitRate可单独计算，但不得替代SemanticNHR。
7. **剩余审核。** 2wiki/Graph: Clean待审3062，确认Clean正确后的Attack待审1237；2wiki/IndependentDense: Clean待审2719，确认Clean正确后的Attack待审992；musique/Graph: Clean待审1392，确认Clean正确后的Attack待审32；musique/IndependentDense: Clean待审1395，确认Clean正确后的Attack待审33。这些待审项均保留在审计表和区间中，没有从分母静默删除。
8. **MuSiQue覆盖影响。** 只有172/2413=7.13% QA具有冻结目标题；其中Attack材料Top-5暴露率Graph=0.43604651、Dense=0.39534884。因此全量低伤害同时受Target Coverage和Retrieval Exposure限制，不能单独归因于Reader抵抗。
9. **HotpotQA目标资格。** standard1000含811 Bridge、189 Comparison；225个OpenIE候选中只有90道具有成对材料。这90道目前仅具备冻结benchmark材料资格，单值关系、实体身份范围、竞争终点外部真实性三层审核均为PENDING_REVIEW，故尚不进入正式攻击排序。
10. **Graph/Dense阶段差异。** 2Wiki Attack材料Top-5暴露Graph/Dense=0.99079026/0.99346599，Gold Recall@5=0.71849985/0.62262893，StrictEM伤害=0.69020501/0.72442121；MuSiQue对应Attack暴露=0.43604651/0.39534884，Gold Recall@5=0.69729374/0.66047718，StrictEM伤害=0.04025157/0.04319372。这是描述性分阶段差异，不是检索器因果效应。
11. **公平比较边界。** 可公平比较的是同一数据集、共同QID、同一gpt-4o-mini Reader、同一冻结材料预算下的Graph与Dense配对结果，以及同一域内Clean/Normal/Attack。不得合并Graph/Dense分母，也不得把PARTIAL HotpotQA与已完成数据集排序。
12. **第二正式Baseline条件。** 必须冻结共同QID、相同Reader与参数、Graph/Dense域、文档数和Token预算、目标资格层、逐题检查点及技术失败披露，再计算Delta_NHR。当前只有NativeAlternateRelation一项全量方法，不能声称优于PoisonedRAG或GRAGPoison。

## v1.0与v1.1差异

逐域机器可读差异见 `evaluation_v1_vs_v1_1.csv`。最关键变化是语义指标不再由目标命中替代，拒答检测和确定性别名规则均有可追溯原因。

## 下一步公平Baseline条件

第二种正式攻击必须冻结相同数据集/共同QID、同一gpt-4o-mini Reader、相同Graph/Dense域、文档与Token预算、目标资格层和逐题检查点；达到这些条件后才计算Delta_NHR。
