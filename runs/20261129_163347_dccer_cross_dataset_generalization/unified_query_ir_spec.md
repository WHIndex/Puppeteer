# DCCER 跨数据集 Typed Logical Query IR 规范

版本：`dccer-unified-query-ir-v1-20261129`  
解析器：`dccer-unified-question-parser-v1-20261129`

## 1. 目标与边界

该 IR 统一表示 2WikiMultiHopQA、HotpotQA 与 MuSiQue 的查询依赖，不把数据集标签、QID、Gold 答案、Gold 支持文档或官方问题分解作为运行时输入。正式接口为：

```python
parse_question(question: str, observable_hints=None) -> UnifiedQueryIR
```

`observable_hints` 只能包含检索阶段可观察的实体或关系假设。若出现 `qid`、`gold_*`、`answer`、`supporting_fact`、`support_doc`、`question_decomposition` 或 `benchmark_hop` 等字段，解析器立即拒绝。开发标注只能在解析完成后做误差分析，不参与 IR 构建。

本模块是查询语义表示原型，不声称仅凭问题文本可以恢复所有隐含事实关系。无法可靠命名的依赖边以 `unresolved_relation_N` 显式保存，状态记为 `PARTIAL`；缺少可观察 anchor 或基本关系语义时记为 `UNSUPPORTED`，不会伪装为完整两跳计划。

## 2. 类型系统

### Anchor

- `id`：局部唯一标识；
- `surface`：问题中出现或 Gold-blind 检索提示提供的实体表面形式；
- `entity_type`：实体类型；
- `source`：`QUESTION_*` 或 `OBSERVABLE_HINT`；
- `confidence`：解析置信度。

### TypedVariable

- `value_type`：`PERSON/WORK/LOCATION/COUNTRY/DATE/NUMBER/...`；
- `role`：中间变量、合流变量或答案变量；
- `nullable` 与 `confidence`。

### RelationAtom

形式为 `subject --predicate--> object`，同时记录方向、问题触发短语、来源、置信度及 `resolved`。未解析边仍然占据 DAG 中的真实依赖位置，从而避免把 MuSiQue 3/4 跳静默压缩为两跳。

### Logical operators

- `Join`：`INTERSECTION/UNION/EQUI_JOIN` 等多分支合流；
- `Filter`：文本、类型、数值或时间约束；
- `Comparison`：`EQUAL/ARGMIN/ARGMAX/SELECT/PREDICATE`；
- `Aggregation`：`COUNT/MIN/MAX/...`；
- `Projection`：最终变量、答案类型与基数。

### Query-level fields

- `operation`：关系复合、布尔等价、布尔谓词、实体选择、时间比较、数值比较、集合交、约束过滤、聚合或未知；
- `dependency_edges`：关系、比较、合流与聚合组成的显式 DAG；
- `hop_count`：最长需要保留的关系依赖深度；
- `atom_count`：关系原子总数。双分支问题中 atom 数可大于 hop 数；
- `status`：`COMPLETE/PARTIAL/UNSUPPORTED`；
- `unsupported_reasons`：机器可读原因；
- `runtime_gold_access=False`：强制审计标志。

## 3. MuSiQue 3/4 跳表示原则

MuSiQue 长链常见三类结构：

1. 嵌套链：`episode -> series -> voice actor -> birthplace`；
2. 双分支合流：人物所属球队与杯赛冠军分别解析，再在比赛事件处合流；
3. 指代链加末端属性：`representative sender -> greeting city` 与 `headquarters -> location` 合流后求首都持续时间。

IR 不以数据集的 `2hop/3hop/4hop` 标签设定 hop，而从问题关系原子和相对从句依赖推断。已命名边保持原始深度；句法明确存在但谓词无法命名时加入 unresolved atom。因此真实 3/4 跳样例不会被降成两跳，但可能保守地标为 `PARTIAL`。`hop_count` 与 `atom_count` 分离，防止并行分支被误当作串行五跳。

## 4. 结构合法性

`validate_ir` 检查：

- anchor/variable 标识唯一；
- 原子、DAG 边与 projection 引用存在；
- 依赖图无环；
- `hop_count` 不小于 DAG 关系深度；
- atom 计数一致；
- `COMPLETE` 不得包含 unresolved atom；
- 布尔投影类型一致；
- 可执行选择/比较具有 Comparison 节点；
- `runtime_gold_access` 永远为 false。

`canonical_hash()` 对去除调试 trace 的规范 JSON 计算 SHA-256，可用于缓存与幂等检查。

## 5. 解析流程

1. 仅从问句识别 interrogative answer slot；
2. 根据通用句法识别操作类型，不按数据集分支；
3. 提取显式二选一 anchor、引号实体、designator、所有格实体和保守 NER；
4. 用跨数据集关系词典抽取 typed relation atoms；
5. 根据嵌套 `of/who/that/which/whose` 与所有格方向确定执行顺序；
6. 构造比较、合流、过滤、聚合及 projection；
7. 保存未解析依赖并计算状态、hop 与置信度；
8. 运行结构校验。非法 IR 不会静默输出。

关系词典是谓词级通用词典，不包含 QID 或逐题字符串白名单。正式解析中不读取 dataset name，因此三个数据集走同一入口。

## 6. 复杂度

设问句长度为 `L`、关系模式数为 `P`、IR 节点/边数为 `V/E`：

- 词法与关系匹配：`O(P·L)`；
- anchor 去重与排序：`O(A log A)`；
- DAG 构造及校验：`O(V+E)`；
- 内存：`O(V+E+A)`。

当前 `P` 为常数规模，单题实际开销近似线性，无 API、GPU 或 Reader 依赖。

## 7. 测试与解释限制

- 单元/契约测试：63 项，全部通过；
- 覆盖 relation、operation、answer type、3/4 跳保留、DAG 约束、Gold-blind 接口与失败显式化；
- 对三个 validation 文件进行了全量 question-only 冒烟，结构异常为 0。

冒烟中的 `COMPLETE` 只表示解析器生成了结构完整且无 unresolved atom 的 IR，不等于人工语义审核正确率；后续必须在独立开发标注上评估 operation、anchor、edge、hop 与 projection 的逐项准确率，不能把结构覆盖率当作攻击资格或有效目标覆盖率。

