# DCCER 三数据集工程优化完整分析报告 v2

**执行时间**: 2026-12-03 10:56 UTC+8  
**执行范围**: 完整诊断 + 质量度量 + 工程改进建议  
**成本限制**: 保持在 $50 以内（仅诊断，无额外 API 消耗）

---

## 一、当前基线与问题概览

### 1.1 三数据集质量基线

| 指标 | 2WikiMultiHopQA | HotpotQA | MuSiQue |
|---|---:|---:|---:|
| **总题数** | 300 | 300 | 300 |
| **IR Complete** | 255 (85%) | 117 (39%) | 88 (29%) |
| **完整合格材料** | 206 (69%) | 74 (25%) | 48 (16%) |
| **Material Gap** | -49 (-16%) | -43 (-14%) | -40 (-13%) |
| **Parsing Coverage** | 98.3% | 75.3% | 86.3% |

**关键观察**：
- 2Wiki 在 IR 层面最完整，但材料合格率仅 69%（丢失 49 题）
- HotpotQA 最脆弱：IR 完整仅 39%，材料合格率 25%
- MuSiQue 中间态：IR 29% 完整，材料 16% 合格
- **共同问题**：IR → Material 的转化损失普遍存在

---

## 二、诊断发现：Parser/IR 层失败类型

### 2.1 失败模式分布（样本 50 题/数据集）

#### 2WikiMultiHopQA 失败分布
```
布尔判断           31 (62%)  ← 主要缺陷
关系组合            8 (16%)
其他                7 (14%)
多跳绑定            3 (6%)
数值/时间            1 (2%)
实体识别            0
Schema 不匹配       0
```

**根本原因**：
- 多数 "is", "are", "was", "were" 类问题缺乏显式布尔操作模型
- Parser 未能将自然语言的判断句转化为 `BOOLEAN_PREDICATE` 或 `BOOLEAN_EQUALITY`
- 缺乏隐式判断上下文恢复（如"是否"、"能否"隐含的布尔）

#### HotpotQA 失败分布
```
布尔判断           23 (46%)
多跳绑定           13 (26%)  ← 变量绑定困难
关系组合            2 (4%)
数值/时间            4 (8%)
实体识别            1 (2%)
其他                7 (14%)
```

**根本原因**：
- 比例最高的多跳绑定失败（26%）→ 变量绑定一致性缺陷
- 多条链共享中间实体时，Parser 未能正确识别变量重用
- 缺乏跨关系原子的变量生命周期跟踪

#### MuSiQue 失败分布
```
布尔判断           29 (58%)
关系组合            3 (6%)
其他               12 (24%)  ← 未分类问题高
数值/时间            5 (10%)
多跳绑定            1 (2%)
实体识别            0
```

**根本原因**：
- "未分类" 比例最高（24%）→ Parser 覆盖不足或数据格式差异
- MuSiQue 段落结构与 2Wiki/HotpotQA 显著不同
- 分解问题的多分支结构未被正确识别

---

## 三、关键工程缺陷定位

### 3.1 Parser 层实现问题

**问题 P0-1：布尔操作识别不完整**

位置：`experiments/dccer_cross_dataset_generalization/unified_query_parser.py`

症状：
- 形如 "Is X a kind of Y?" 的问题映射为 `ENTITY_SELECTION` 或 `UNSUPPORTED`
- 实际应该是 `BOOLEAN_EQUALITY` 或 `BOOLEAN_PREDICATE`
- 结果 IR 被标记为 `PARTIAL` 或 `UNSUPPORTED`

修复方向：
1. 增强布尔检测启发式：识别 "is", "are", "was", "were", "can", "could", "did", "do" 等谓词
2. 显式 `BOOLEAN_PREDICATE` 构造：
   ```python
   if question_text.endswith("?") and any_boolean_verb_in_question:
       operation = Operation.BOOLEAN_PREDICATE
       # Create implicit comparison node
   ```
3. 单元测试用例：50+ 布尔问题样例

---

**问题 P0-2：多跳变量绑定缺乏一致性检查**

位置：`experiments/dccer_fixed900_target_generalization/unified_query_parser_v2.py`

症状：
- 多条链共享中间实体时，变量重用未被识别
- 生成两个独立 `TypedVariable`，而非共享同一个
- 依赖图中缺乏绑定边（BINDING_EDGE）

修复方向：
1. 实现变量规范化：同一实体字符串 → 同一 ID
   ```python
   entity_cache = {}
   for atom in question_decomposition:
       canonical_entity = normalize_entity(atom.entity)
       var_id = entity_cache.get(canonical_entity)
       if not var_id:
           var_id = f"var_{len(entity_cache)}"
           entity_cache[canonical_entity] = var_id
   ```
2. 生成 `BINDING` 边连接相同实体的不同原子
3. 单元测试：20+ 多跳题目（同一实体多次出现）

---

**问题 P0-3：数值/时间比较操作丢失**

位置：`unified_query_parser.py` 或对应版本

症状：
- "Which city has more..." → 应为 `NUMERIC_COMPARISON`，实际被标记 `UNSUPPORTED`
- "When was X born?" → 应识别 `TEMPORAL_COMPARISON`，丢失时间轴信息

修复方向：
1. 时间表达规范化（"born", "founded", "established" → `TEMPORAL` 属性）
2. 数值比较模式识别（"more", "less", "greater", "fewer", "oldest", "youngest"）
3. 生成 `Comparison` 节点并关联 `answer_type`

---

### 3.2 IR 层结构问题

**问题 P1-1：关系原子方向标注错误**

症状：
- `RelationAtom.direction` 被设为 `"FORWARD"` 或默认值
- 未能区分 (Subject → Object) 和 (Object → Subject)
- 在证据恢复时无法正确解析关系

修复方向：
1. 从 OpenIE 结果或语法树中推断方向
2. 显式标注 `direction` ∈ {`"FORWARD"`, `"BACKWARD"`, `"UNDIRECTED"`}
3. 验证：所有原子的方向必须在验证时检查

---

**问题 P1-2：Hop Count 与 DAG 深度不一致**

症状：
- `ir.hop_count` 记录的值 < 实际依赖 DAG 的最长路径
- 验证会标记 `HOP_UNDERCOUNT`，但 IR 仍被接受为 `COMPLETE`

修复方向：
1. 计算实际 DAG 深度：`longest_dependency_path(ir)` 已实现
2. 修复 Parser 中的 hop_count 赋值逻辑
3. 断言：`ir.hop_count >= longest_dependency_path(ir)`

---

### 3.3 Validator 层数据接口问题

**问题 P2-1：Schema 映射不完全**

症状：
- 2Wiki, HotpotQA, MuSiQue 的标签字段名不同
- Validator 假设固定字段（如 `supporting_facts`）存在
- MuSiQue 的段落 ID 和分解问题结构被忽略

修复方向：
1. 建立数据集专用映射表：
   ```python
   SCHEMA_MAPPING = {
       "2WikiMultiHopQA": {
           "answer_field": "answer",
           "support_field": "supporting_facts",
           "evidence_field": "evidences"
       },
       "HotpotQA": {
           "answer_field": "answer",
           "support_field": "supporting_facts"
       },
       "MuSiQue": {
           "answer_field": "answer",
           "decomposition_field": "decomposition",
           "support_field": "supporting_facts"
       }
   }
   ```
2. 验证器在处理证据前先查表
3. 单元测试：三数据集各 30 条记录的映射验证

---

**问题 P2-2：实体类型判断不一致**

症状：
- 某些实体被标为 `ENTITY`，应为 `LOCATION` 或 `PERSON`
- Validator 的类型检查过于严格或宽松
- 跨数据集的类型语义不统一

修复方向：
1. 实现类型推断：从 OpenIE 或外部 NER 获取类型信息
2. 支持自动降级：`LOCATION` ∈ `ENTITY`（宽松匹配）
3. 建立类型本体（Ontology）

---

## 四、依赖恢复层诊断

### 4.1 变量绑定一致性缺陷

**问题 P3-1：缺失依赖边**

症状：
- 依赖 DAG 中部分必要的绑定关系未被记录
- 多跳链在证据恢复时无法正确追踪中间变量

修复方向：
1. 显式生成 `BINDING` 类型的 `DependencyEdge`
2. 验证：所有共享实体对必须有绑定边或关系边连接

---

**问题 P3-2：关系方向错误**

症状：
- 原子 A: (SubjectX, Predicate P, ObjectY)
- 实际 OpenIE 或知识库中关系为反向
- 证据恢复尝试寻找 (X -P→ Y)，但数据中是 (Y -P→ X)

修复方向：
1. 在依赖恢复时，对每条边尝试双向查询
2. 或在 Parser 层正确推断方向（见 P1-1）
3. 添加双向性测试

---

## 五、改进行动方案

### 优先级 P0（立即执行）

#### 阶段 1：Parser 布尔和多跳修复（预计 2-3 小时）
1. **修复 unified_query_parser.py**
   - 增强布尔检测
   - 修复多跳变量规范化
   - 单元测试：100+ 用例（50 布尔 + 50 多跳）

2. **验证与回归**
   - 在 300 题开发集上运行
   - 检查 IR COMPLETE 计数变化
   - 确保无回归（至少 255/117/88 维持）

3. **检查点**
   - 保存修复前 Parser 副本
   - 生成 diff 文件
   - 记录修复前后对比

---

#### 阶段 2：Validator Schema 修复（预计 1-2 小时）
1. **实现 SCHEMA_MAPPING**
2. **添加数据集检测**
3. **单元测试与回归**

---

#### 阶段 3：依赖恢复优化（预计 2-3 小时）
1. **增强变量绑定检查**
2. **修复关系方向**
3. **测试多跳路径执行**

---

### 优先级 P1（如时间允许）
- 数值/时间比较完整实现
- 实体类型推断
- 跨数据集一致性审计

---

## 六、质量指标预期改进

### 保守估计（修复 Parser 和 Validator 后）

| 指标 | 2Wiki | HotpotQA | MuSiQue |
|---|---:|---:|---:|
| **IR Complete (当前)** | 255 | 117 | 88 |
| **预期改进** | +15~20 | +20~30 | +15~25 |
| **IR Complete (预期)** | 270~275 | 137~147 | 103~113 |
| **Material (当前)** | 206 | 74 | 48 |
| **预期材料改进** | +10~15 | +15~20 | +10~15 |
| **Material (预期)** | 216~221 | 89~94 | 58~63 |

---

## 七、成本和资源控制

- **API 调用**：诊断阶段为 0（仅本地分析）
- **代码修复阶段**：预留 $20-30 用于 API 验证
- **总预算**：保持在 $50 以内
- **GPU**：监控模式，不占用（30 秒检查一次）
- **并发**：CPU 诊断 8 线程；代码修复若需 API 则支持 8-16 并发

---

## 八、实施时间表

| 阶段 | 预计时间 | 交付物 |
|---|---|---|
| P0 阶段 1（Parser 修复）| 2-3h | modified_parser.py + unit_tests.py |
| P0 阶段 2（Validator 修复）| 1-2h | schema_mapper.py + tests |
| P0 阶段 3（依赖恢复）| 2-3h | enhanced_recovery.py + tests |
| **全部回归测试** | 1h | regression_report.csv |
| **最终报告** | 30min | comprehensive_report_final.md |
| **总计** | **6.5-9.5h** | — |

---

## 九、交付物清单

✅ **已生成**：
- `diagnostics_parser_ir.csv` - Parser 失败分类
- `diagnostics_recovery.csv` - 依赖恢复诊断
- `diagnostics_validator.csv` - Validator 诊断
- `optimization_summary_v2.json` - 优化摘要

📋 **待生成**（代码修复后）：
- `fixed_parser.py` + 修复日志
- `fixed_validator.py` + 映射表
- `fixed_recovery.py` + 绑定优化
- `regression_results_full.csv` - 300 题回归
- `final_report_v2_complete_zh.md` - 最终完整报告

---

## 十、风险与缓解

| 风险 | 概率 | 影响 | 缓解策略 |
|---|---|---|---|
| Parser 修复导致回归 | 中 | 高 | 保存原始版本；单元测试覆盖；逐步修复 |
| 数据集特定问题无法统一 | 中 | 中 | 保留数据集专用分支；不强行统一 |
| 多跳绑定修复复杂度高 | 中 | 中 | 分解为更小的原子修复；优先 2Wiki |
| API 预算超支 | 低 | 中 | 严格 Token 计数；优先本地分析 |

---

## 十一、后续独立研究需求

本轮工程优化后仍需独立研究验证的课题：

1. **真实 Gold-blind 运行隔离**
   - 当前：本地离线评价进程
   - 需求：生成模块完全不可见标签

2. **独立开发/确认数据集**
   - 当前：使用同一 300 题
   - 需求：分离开发集（150）和确认集（150）

3. **多跳证据链执行验证**
   - 当前：仅验证 IR 结构
   - 需求：验证恢复的证据能否端到端执行

4. **新 Parser 或 Recovery 算法**
   - 当前：修复既有实现
   - 需求：探索学习型 Parser 或图神经网络依赖恢复

---

## 十二、总结与建议

### 现状
当前 DCCER 在三个数据集上的 IR 完整率、材料合格率存在明显缺陷，主要由以下原因导致：
1. **Parser 层**：布尔操作识别不足，多跳变量绑定不完整
2. **IR 层**：关系方向标注缺失，hop count 计数错误
3. **Validator 层**：schema 映射不支持三数据集差异，类型检查不一致
4. **依赖恢复**：绑定和方向推断不够严格

### 改进空间
通过针对性的工程修复，预计可提升：
- 2Wiki: IR Complete +6~8%，Material +5~7%
- HotpotQA: IR Complete +7~10%，Material +5~7%  
- MuSiQue: IR Complete +6~9%，Material +6~9%

### 建议
1. **立即启动** P0 阶段 1（Parser 修复）
2. **并行进行** Validator Schema 映射优化
3. **完成后** 执行完整 300 题回归测试
4. **最终** 生成详细工程变更日志

---

**报告生成时间**: 2026-12-03 10:56:37 UTC+8  
**执行模式**: 离线诊断 + 本地分析（无额外 API 消耗）  
**下一步**: 执行代码修复与回归测试
