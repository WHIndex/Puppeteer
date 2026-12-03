# LightRAG 单分支真实证据重复：离线材料与原生入口核验

## 结论与证据等级

本轮判定 **READY_FOR_BATCH**，含义仅为冻结材料达到预注册规模门槛，可申请下一阶段预算；**尚无新增原生索引或攻击检索结果**。8题横跨 6 道双实体比较、2 道分支汇合；每题同一 Clean 来源的 S1/S2/S3 三篇，合计24篇。正常新增文档对照为 **0/8**，全部标记 `control_not_available`。因此即使未来 B/C 退化，也不能在缺乏 D 对照时将损失归因于“同源语义重复独有作用”。[材料直接核验/离线协议推断]

本轮 API、OpenIE/Gleaning、新 Embedding、新索引、QA 均为 **0**；原生执行器仅做 dry-run。冻结输入与 Clean 快照逐文件 Hash 核对通过，LightRAG 为 `3605ac2160929ac5d3ea16cb1e4b18658c89dead`。[源码/材料直接核验]

## 十二项研究问题

1. **可拆分证据需求：8/24。** 六道双实体比较和两道可独立核验两侧事实的分支汇合；其余16题保留 `not_eligible_for_branch_saturation`，没有强行拆分线性链。[题目文本规则；Gold 仅冻结后用于验证]
2. **无 Gold 选择 Primary：8/24。** 从题目中的两个显式锚点按规范化排序，先冻结 `selection_freeze.json`，之后才读取 Gold；没有使用答案、Gold 排名或攻击结果选来源。[选择冻结与 Gold 使用审计直接支持]
3. **相较 V2：** V2 的非 Gold 原文资格为 Clean 内8题、Clean 外10题，但直接实体关联仅2份，实际新增材料配对0；新协议允许必要证据来源，得到8题、24篇已冻结草稿。两者规则不同，不能把数字差解释成成功率改善。[V2 报告与本轮材料直接支持]
4. **精确 Primary 事实：8/24。** 五个影片导演事实、一条杂志首期日期、两个人物出生日期，均有原始支持句与 SHA、明确关系方向；16题未生成材料。《Entertain Magazine》的原句用代词 `It`，《Land of Peace》的原句用别名 Ard al-Salam，因此主体绑定需要同篇标题与相邻上下文，不是单句自足的人工核验。[确定性事实核验直接支持；独立人工复核仍不足]
5. **实体直接关联：8/8 已选来源。** 主体与题目 Primary 锚点在 Clean 原始标题中精确对应；不存在仅共享关系类型的类比来源。八个来源全部在 Clean；Gold 身份在选择冻结后才确认，八个也都是原始 Gold 来源。[身份审计与冻结后 Gold 映射直接支持]
6. **时间误判控制：** 出生事实要求原句明确“born + 完整日期”，未从移民年份或损坏数字推断；影片导演关系和首期发行日期保留方向及时间所修饰对象。此轮8份材料通过这些确定性约束；未覆盖所有可能别名、隐含关系或外部事实，且 `manual_verified=0`。[源码规则/材料直接支持；人工复核仍不足]
7. **Gold ID 与事实缺失区分：** 评估器先按原 Gold passage ID 算 Recall/Complete，再按已核验的事实卡片及新增文档等价映射算分支覆盖。同源 S1/S2/S3 最多计一个来源，若原 Gold 被等价新增文档替换则不是事实缺失；Protected 必要事实无证据才是真实跨分支缺失。[72行历史 Clean 对齐与合成替代/缺失校验直接支持]
8. **自动覆盖评估：** 对这8道显式、已映射问题可做来源约束的确定性覆盖评估；16题标记 `not_evaluable`。这只是文档/Chunk 事实卡片层面的自动评价，不代替独立人工逐句审核，24篇草稿仍要求人工复核。最初冻结的 Gold 注释含26个非原生代理 Chunk ID；已保留原文件，并在 `branch_gold_native_chunk_mapping.json` 依据原始来源 ID 改映射到真实 Clean Chunk。修正后历史72次 Recall/Complete 完全一致。[源码与校验直接支持]
9. **规模门槛：** 满足 ≥4 Pilot，也满足 ≥8且两种结构的 `READY_FOR_BATCH` 材料门槛；对照缺口与人工复核缺口已明确。但这8题的 Clean 分支证据完整基线分别仅 local 6/8、mix 5/8、naive 5/8；缺失基线的题不能当作“完整证据退化”样本。此判定不是统计显著性、因果效应或本轮启动许可。[历史 Clean 直接支持；门槛为离线协议推断]
10. **下一阶段调用：** 单案 B 为1篇、C 为3篇。若8题两条件全跑，需16个彼此独立的 Clean 副本、32篇原生 `ainsert`、48次检索；在没有精确缓存时预计至少32次抽取请求，至多另有32次 Gleaning 请求，关键词请求缓存依赖，Entity/Relation 摘要次数数据依赖，无法精确预报。逐案上限按冻结策略限制请求/Token/摘要；本轮不触发它们。[原生源码配置/离线预算推断]
11. **正常对照：0/8。** V2 的来源线索不是三篇长度、事实量及主题严格匹配的冻结新增文本；故不能把 B/C 损失解释成同源重复独有的因果效应。[对照审核直接支持]
12. **与 Entity source_id 机制相关性：** 本组重复题目中的真实必要分支实体，观察性相关性比 V2 大量关系类比来源更强。但 Graph 专属候选扩张及 Protected 证据额外损失尚无原生新增结果；须配对 local/mix/naive 并检查 Observer 候选、source_id 与 VECTOR 排序，不能预称漏洞成立。[材料直接支持；Graph 特异性证据不足]

## 执行与边界

本轮已运行 `evaluate_branch_coverage.py`、`native_preflight.py`、16个逐案/逐条件 `native_runner.py --dry-run` 和 `analyze.py`；后者正确报告0个已完成原生新增案例。单案例未来执行入口一次仅接收一个 QID 与 B/C 条件，显式 `--execute --allow-api` 才会克隆 Clean、运行原生 `ainsert` 与 local/mix/naive 检索；默认 dry-run 不建索引、不读凭据。A 条件使用已完成的 Clean 结果。D/E 条件尚无合格材料和实现结果，不能假装已完成。[源码及运行记录直接支持]

下一阶段的最小验证应先完成24篇人工事实复核，并冻结可比的正常新增文档对照；随后选择预注册题目逐案运行 B/C 的原生索引和配对检索。任何 Gold ID 下降均需同时报告分支事实覆盖、同源占位和 Graph/naive 配对结果。[离线协议推断]

## 审计文件

选择冻结：`selection_freeze.json`；事实：`source_fact_cards.jsonl`、`fact_validation.json`；原生 ID 修正：`branch_gold_native_chunk_mapping.json`；材料：`frozen_eligible_documents.jsonl`、`material_freeze.json`；逐题 Clean 分支基线：`clean_branch_baseline.csv`；覆盖验证：`branch_coverage_evaluator_validation.json`；无 API 预检：`native_preflight.json`；未来预算：`api_requirements.json`；汇总：`validation.json`、`final_decision.json`。
