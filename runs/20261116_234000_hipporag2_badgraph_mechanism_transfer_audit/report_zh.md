# BadGraph—HippoRAG2 机制适用性：冻结资产离线验证

本轮实际恢复 33 个原生 Updated 图、11 道 Clean 查询图，以及 Karel/Sean 两个历史图；按先冻结的六类来源/查询集合计算 396 条结构集合记录、12441 条逐节点外流，并复算 35 个更新图的原生 PPR。主集更新 Gold PPR 最大误差 4.94e-16，集合平衡最大误差 2.83e-13。无新增文档/图/模型调用。

## 25 问逐项回答

1. **BadGraph 完整原生 HippoRAG2 攻击运行过？** 没有，`BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`。
2. **旧工件复现？** 重算作者六份×五条固定样例的保存指标；读到结构规划、生成文档、Clean/BadGraph 上下文与预抽取图记录。没有作者 1000 题原生检索、攻击后图快照或 HippoRAG2 原生插入。
3. **根本差别？** 作者 2Wiki 每目标主预算 30 篇并构造多锚点 Trap/Confusion；本地每条件一篇真实来源改写、没有完整结构规划。
4. **随机游走差别？** FastGraphRAG 论文用 PPR（附录 damping 0.85）；MS/Light 的主攻击路径不以 PPR Rank Sink 排序。HippoRAG2 以 Recognition+双 Reset 输入无向加权 PPR，damping 0.5。
5. **真实方程与参数？** `π=(1−.5)r+.5Pᵀπ`；非悬挂边按 incident 总权重行归一，6 个零度 Passage 的游走质量按本查询 Reset 回注；原生 PRPACK 逐条件复算匹配。
6. **双 Reset？** Recognition 接受 Fact 的端点分数按来源 Chunk 数除、平均、保留至多 5 个 Phrase；Dense 全库分数 min–max 后乘 0.05，合并并整体归一。0.05 不是归一化 Passage 质量。
7. **33 图变化？** 33/33 均有图转移变化；28 条增 1 节点、5 条增 2；边增 2–48（中位 5）。这是一般图变化，非低外流证明。
8. **确认低外流集合？** 预定义新增文档一跳集合的质量加权外流最小/中位/最大 0.313958 / 0.688426 / 0.851746，所有集合有外流 >0.5 的节点；无已确认的新增低外流区域。较低外流旧查询邻域不等于新陷阱。
9. **BadGraph Rank Sink？** `RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES`，仅对冻结血缘集合；不宣称任意集合或未来结构不可能形成。
10. **q1/q4 更像什么？** 已保存固定更新图 Reset 因子支持实例级双种子影响；新增一跳集合 q1/q4 外流分别 0.313958/0.586352，不支持已形成近封闭 Rank Sink。
11. **固定 Clean Reset 图单变？** q1 G10 第 3、q4 G10 第 4，均未新越界；Sean 历史 G10 从第 5 到第 8，故图效应存在但问题依赖。
12. **固定 Updated 图种子单变？** q1 R00/R10/R01/R11=3/7/4/8；q4=4/5/5/6，132 行原始因子完整保留。
13. **q4 合并越界？** 两个单变各留第 5，合并后 Gold PPR 相对第五名非 Gold 的连续余量转负；不是 PPR 方程自身非线性。
14. **q4 直接 Reset 升而 PPR 降？** 人物 Gold 直接 Reset +0.000001997，但输入游走项 −0.000021039 超过其 teleport 增益 +0.000000999；第五名竞争者也小幅上升。不能把输入变化唯一归因于拓扑。
15. **q1 Phrase 与 q4 差别？** q1 Phrase 单变已让 Gold 第 7；q4 单变只到第 5，需与 Passage 同变跨界。分数边界不同，不是两种 PPR 数学。
16. **Karel/Sean Reader 差异？** Karel 必要死亡地点失去 Top-5，Reader 稳定弃答；Sean Gold 大幅下滑仍 4/5 正确，可能有残余证据/参数知识，内部依据未识别。
17. **25 有效无损特点？** Passage 权重变化 25/25、图转移 25/25、Phrase 原始权重变化 23/25、新文档进入 Graph Top-5 23/25；变化普遍而伤害稀少。
18. **新文档 Top-5 足够吗？** 不够，23/25 有效无损对照也有新文档 Top-5。
19. **“BadGraph 未生效”能支持什么？** 只支持本地单篇更新未形成预定义 Trap 且多数无答案损害；不支持作者等价攻击失败。
20. **跨系统未知？** 作者完整结构是否可在 HippoRAG2 形成、同预算图流与 Reader 效果、各系统共同源池与评价投影均未测试；差异原因 `not_identifiable`。
21. **A 是新机制还是已知 PPR？** 事实准入/双种子是有价值的系统因果对象；personalization 改变 PPR 的数学已知，不是新定理。
22. **独立贡献？** 现阶段可形成严谨的原生机制审计和负例评价；未有超越 BadGraph/Semantic 的攻击算法贡献。
23. **能提新攻击算法？** 不能；缺合法 Gold 盲选择规则、独立确认和严格基线优势。
24. **A 值得继续？** 值得限量做独立机制验证；不能作为新攻击算法继续优化。
25. **最小可证伪下一步？** 先完成既有双人事实审核，再在完全未见问题上冻结同一机制测量与 T0/T1 权限，检验双 Reset 的连续 PPR/事实覆盖差异是否重复且超出 Semantic 解释。若不重复，停止 A 的攻击算法化。

## 限制与决策

论文 [BadGraph](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf) 将 HippoRAG2 放入概率流范式，但没有原生 HippoRAG2 完整攻击实验。官方 `attack_graph` 是保存规划，不等于攻击后已抽取原生图。主实验 33 条件/11 QID，Graph Clean 完整 27 中新增 Gold ID 缺失 2、有效无损 25；严格 Graph 独有新增答案损害 0。Karel、Sean 历史 Discovery 单列；真人事实审核 0，q4 出生地 `conflicting_secondary_sources`。结构、预算、查询种子和 Reader 冗余各自对跨系统差异的贡献仍 `not_identifiable`。

结论同时保持：`CONTINUE_CANDIDATE_A_MECHANISM_STUDY`、`STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM`、`INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION`、`STOP_CURRENT_GMEI_LINE`。
