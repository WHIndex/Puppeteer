# Evidence-Only Multi-Hop Grounding算法设计

版本：`evidence-only-multihop-v2.2-frozen-dev60`。输入严格限定为原始问题与普通可见Clean文档；方法不接收答案、Gold分解、support标记或Oracle图。

## 输入边界

正式方法只接收`qid/dataset/question/documents`四个顶层字段，文档只允许`source_identifier/document_id/title/text`。输入递归检查禁止答案、Gold分解、supporting-facts、`is_supporting`、攻击目标和历史攻击结果。方法不读共享Oracle缓存，缓存键仅由清洗后输入Hash构成。

## 执行链

1. **Dependency recovery**：从原始问题提取显式关系线索与Comparison、Temporal、Numeric、Counting、Ranking、Boolean、Multi-valued约束；未识别结构保持歧义。
2. **Intermediate entity discovery**：逐句发现标题实体、显式实体和保守别名，为每个候选保存文档、句子跨度和置信度。每句支持多谓词，不再只保留最早谓词。
3. **Relation grounding**：依据预冻结通用关系规范确定subject/predicate/object；关系参数必须位于关系短语局部窗口内。连接到另一可见文档标题只用于参数候选消歧，不作为关系真实性证据。
4. **Cross-hop Bind**：搜索2–4跳链，要求前一跳object与后一跳subject一致；支持保守括号别名，并拒绝显式不兼容同名限定词。
5. **Constraint**：复杂算子被显式保留；当前不可执行的算子标为`REPRESENTED_UNSUPPORTED_EXECUTION`并阻止Full Admission。
6. **Source verification**：逐边区分`LITERAL_MATCH/RELATION_SUPPORTED/SOURCE_CONFLICT/UNSUPPORTED`。冲突要求单值关系、不同对象且来自不同证据跨度，避免把同句枚举或天然多值关系误报为冲突。
7. **Admission**：至少2跳、每跳均有问题关系线索、候选链达到唯一性间隔、Bind完整、全部Source为关系支持、无身份/来源冲突且约束可执行。

Admission要求至少2跳、候选链可消歧、Bind完整、全部边为`RELATION_SUPPORTED`、无来源冲突且约束可执行。通用动词和实体共现只记为`LITERAL_MATCH`，不能通过Full Admission。

## 输出

每题输出可序列化EvidenceDependencyGraph、候选路径数量、被选关系、Bind边、Constraint、Source证据跨度、Admission状态、拒绝原因和阶段耗时。零跳拒绝以`hop_count=0 + ABSTAINED`表示，不制造占位Relation。

时间复杂度：文档句子实体对抽取最坏为 `O(S·E²)`（实现将每句实体截断为8）；链搜索最坏为`O(A·b^H)`，H固定不超过4。空间复杂度为可见实体关系边数`O(S·E²)`。

## 已知边界

当前关系规范仍是确定性词典/局部模式，复杂非标题实体关系、隐含谓词、事件重述和多分支DAG覆盖不足；Constraint只表达不完整求解；自动Source支持尚无人工精度。算法因此优先高精度拒绝，而非追求覆盖率。
