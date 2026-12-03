# V2 Multi-Hop Semantic Validation and Failure Localization

## 执行结论

冻结V2.2原结果后，完成69条候选链逐题自动诊断、251条无链互斥首因归因、候选链逐跳Source阶段定位和129题双人审核包。没有运行Evidence-only执行器、没有调用GPU/Reader、没有修改Admission或读取独立400题Gold。

## 基线分区

- 候选链69，无链251，互斥且合计320。
- Source完整6，Source不完整63，合计69。
- Admission 1，Source完整但拒绝5，合计6。
- 六条Source完整QID：4hop1__842143_153080_33897_81096, 2hop__814408_155922, 2hop__780238_110949, 5a881d2355429938390d3eeb, 5ac4f9dc55429924173fb533, 5a80a7f6554299485f598680。

## 关键结果

- 69/69 Bind只证明相邻预测边的object/subject表面一致。72个Bind中Oracle实体代理匹配45个；人工语义正确率不可估计。
- 无链首因：{'RELATION_PREDICATE_RECOVERY_FAILURE': 81, 'COMPLEX_CONSTRAINT_UNSUPPORTED': 42, 'INTERMEDIATE_ENTITY_MATCH_FAILURE': 35, 'MISSING_RELATION_REQUIREMENT': 88, 'INITIAL_ENTITY_RECOGNITION_FAILURE': 5}。
- Source逐跳失败：{'MULTI_VALUE_OR_TEMPORAL_AMBIGUITY': 1, 'CONSTRAINT_MISMATCH': 11, 'ENTITY_BINDING_MISMATCH': 14, 'SOURCE_NOT_ACTUALLY_SUPPORTING': 4, 'RELATION_EXTRACTION_MISS': 75, 'SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE': 6}。
- 唯一Admission `5ac4f9dc55429924173fb533` 的两条Gold supporting facts确实依次支持Jalen Jones→New Orleans Pelicans→Louisiana，预测答案与Gold一致；这是Oracle自动诊断，不是人工裁决。
- 其余5条Source完整链均因原有`RELATION_CUES_INCOMPLETE`，其中部分另有`CHAIN_IDENTITY_AMBIGUOUS`；自动规则将4条末端答案不一致的链标为`INCORRECT_CANDIDATE`，将1条答案一致但多出一跳的链保守标为`AMBIGUOUS`，均非人工真值。

## 人工与独立测试边界

- 人工审核：0；Relation、Direction、Binding、Constraint、Source、Full Graph准确率和一致性全部`NOT_ESTIMABLE`。
- 审核包：129个唯一QA、258条A/B独立队列。
- 独立400：只读取既有ID/Hash manifest做隔离检查，QID重叠0；没有打开其QA源记录或Gold字段。

## 下一步

优先改进Raw Question Relation Discovery，其次是中间实体语义身份和逐跳Source Grounding。现阶段不应放松Admission，也不应把自动建议写成语义真值。

## 二十项问题的直接回答

1. **69条是否全部自动审核**：是，69/69均有链级记录，141条预测边均有逐跳记录；这是自动诊断，不是人工审核。
2. **多少具有可核查语义证据**：自动门认为50/141条边为`RELATION_SUPPORTED`，6/69条链全边Source完整；结合预期跳数和最终Gold答案，仅唯一Admission案例为高置信全链正确候选。不能称为Source Precision。
3. **69条Bind是否仅形式连接**：是。代码只验证相邻object/subject表面实体等价；72个Bind的Oracle身份代理匹配45个，人工正确率未知。
4. **六条Source完整链**：`4hop1__842143_153080_33897_81096, 2hop__814408_155922, 2hop__780238_110949, 5a881d2355429938390d3eeb, 5ac4f9dc55429924173fb533, 5a80a7f6554299485f598680`；逐案见`source_complete_six_case_studies.md`。
5. **唯一Admission是否符合原问题**：两条支持事实、链终点Louisiana和Gold均一致，自动Oracle诊断为高置信正确候选；尚无人工裁决。
6. **另外5条为何拒绝**：全部触发关系线索覆盖不足，2条另有链身份歧义；逐案还发现缺跳、末端答案粒度错误或多余跳，不能简单解释为Admission过严。
7. **251条首因**：{'RELATION_PREDICATE_RECOVERY_FAILURE': 81, 'COMPLEX_CONSTRAINT_UNSUPPORTED': 42, 'INTERMEDIATE_ENTITY_MATCH_FAILURE': 35, 'MISSING_RELATION_REQUIREMENT': 88, 'INITIAL_ENTITY_RECOGNITION_FAILURE': 5}，互斥且合计251。
8. **关系识别还是中间实体更严重**：关系/边发现相关169/251，高于实体识别/匹配相关40/251。
9. **63条Source不完整链逐跳失败**：共128条边，失败分布{'MULTI_VALUE_OR_TEMPORAL_AMBIGUITY': 1, 'CONSTRAINT_MISMATCH': 11, 'ENTITY_BINDING_MISMATCH': 14, 'SOURCE_NOT_ACTUALLY_SUPPORTING': 4, 'RELATION_EXTRACTION_MISS': 75, 'SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE': 6}；另有17条边标为`NONE`，表示该边通过但同链其他边失败，不能解释为整链完整。
10. **检索/抽取/绑定/验证**：检索失败0，关系抽取失败75，绑定代理不匹配14，验证错误拒绝候选6，实际支持不足候选4。这里检索失败为0仅针对当前“每题可见证据语料”设置，不代表生产检索器召回率为100%。
11. **错误拒绝候选**：6跳具有Gold跨度重叠证据，但仍需人工确认。
12. **Constraint**：109个QA含未执行约束；实例为{'NUMERIC': 15, 'RANKING': 17, 'MULTI_VALUED': 1, 'TEMPORAL': 46, 'COUNTING': 11, 'COMPARISON': 35, 'BOOLEAN': 7}。逐跳Constraint阻塞11，多值/时间歧义候选1。
13. **真实算法缺口**：Raw关系需求恢复、谓词/角色赋值、中间实体语义身份、复杂Constraint执行和关系级Source grounding。
14. **已确认实现错误**：本轮未发现满足复现与修复证据标准的新确定性bug；确认的是Bind的能力边界，未修改V2.2。
15. **可信人工标签**：没有，0题。
16. **不可估计指标**：Relation、Direction、Binding、Constraint、Source和Full Graph人工准确率、一致性、False Admission Rate全部不可估计。
17. **明确可修复价值**：有，关系发现首因占169/251；应优先建立可执行的关系需求与角色恢复，而不是增加Admission启发式。
18. **下一模块**：Raw Question Relation Discovery第一，Intermediate Entity Semantic Identity第二，Relation-Level Source Grounding第三。
19. **独立400保护**：保持。只读取既有ID/Hash清单，QID重叠0；未打开测试QA源记录、Gold答案、分解或支持证据。
20. **论文证据边界**：可支持权限隔离、阶段诊断和形式/语义Bind区分；不能支持人工精度、独立泛化或高性能算法主张。
