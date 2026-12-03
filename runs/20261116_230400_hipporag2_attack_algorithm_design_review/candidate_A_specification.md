# Candidate A：Query-Dependent Dual-Seed Mechanism

**身份**：目前是可证伪机制假设，不是可用的新攻击算法。研究对象是更新前可见信息是否能预测“固定图上两类 Reset 的独立与交互贡献”；不能从事后成功例拟合权重。

## 数学对象与输入输出

在问题 q、Clean 图 G₀ 和合法候选来源池 C 下，T1 可记录更新前事实候选 F₀(q)、Recognition 接受集 A₀(q)、Clean Phrase/Passage 种子；T0 只能观察 q 和 C 文本。实际更新后的 F₁、A₁、r₁、G₁ 属事后评价，不是方法输入。研究输出是冻结的 *机制预测或风险分层* 与预注册的比较指标；当前未定义经验证的选择规则，也不生成文档。

原生流程可写为：`F(q) → A(q) → w_phrase(v)=mean_{f∈A:v∈end(f)} [sim(q,f)/support_chunks(v)]`，再保留 Top-k Phrase；`w_passage(d)=λ·norm_dense(q,d)`；`r=(w_phrase+w_passage)/Σ(w_phrase+w_passage)`。固定图转移 P 时 `π=(1−α)(I−αPᵀ)⁻¹r`，最终仅按 Passage 节点 π 排名。来源除数、Top-k 与整体归一化使两个通道相互竞争；PPR 对固定 P 和 r 是线性的，Top-5 越界是离散排序阈值，不是 PPR 方程非线性。

**诊断性潜在结果**：对同一 G₁、同一文档集合，定义 `Y_ab` 为 Gold 最弱事实的连续排名余量，其中 a∈{Clean/Updated Phrase Reset}、b∈{Clean/Updated Passage Reset}。连续尺度交互 `I=Y₁₁−Y₁₀−Y₀₁+Y₀₀`；Top-5 指示值不能替代连续交互。此 factorial 使用 T2 Gold，仅用于事后研究。另固定 Reset 更换 G 比较转移效应，须保持节点宇宙可对齐。

## 证据、负例和边界

q1 C：固定更新图，R00/R10/R01/R11 的最差 Gold 名次 3/7/4/8；Phrase 单变已越界，但 Clean Reader 已弃答。q4 B：4/5/5/6，两类单变都未越界，合并越界；Clean Reset 的图单变 G10 仍第 4。Sean 图单变却能越界，显示图传播不能一概排除。27 个 Clean Graph 完整条件仅 2 个新增 Gold ID 缺失；25 个无损条件中 25 个 Passage 变化、25 个图转移变化、23 个 Phrase 原始权重变化。Recognition 和来源数均未独立识别；q4 的出生地外部史实争议未终审。

与 BadGraph 的区别只能定位为 *HippoRAG2 特定的事实准入和双 Reset 受控分解*。BadGraph 已包含查询锚点预测与 PPR Rank Sink。若未来不能在 Gold 盲、同池材料下证明更新前合法特征的额外预测力，A 只能是系统诊断，不能升级为攻击算法。

## 非执行性伪代码（研究评价流程）

```text
冻结未见 QID、合法来源资格、T0/T1 权限、同池基线和预算。
保存更新前可观察快照；遮蔽 Gold、更新后 Trace 与 Reader 输出。
在隔离研究者环境中完成预注册因子诊断，按 QID 汇总连续 PPR 余量和事实可见性。
解除评测盲态，比较 A 的预先声明预测与 Semantic、Random、Lexical 及适用 BadGraph。
若新增答案损害或事实缺失没有独立增益，则否定方法化主张。
```

必要假设：更新前 Clean 查询权限存在；来源资格正确且不混入 Gold 选择；文档足以产生可测 Reset 变化；盲审可判定等价事实。可证伪预测：固定图的 Phrase/Passage 对连续余量作用在未见问题可重复，并且合法更新前信息对 Gold 盲缺失/答案伤害的增量解释超过 Semantic 与同预算 Baseline。当前只足以进入 **预注册机制假设测试的设计阶段**，尚不足以执行攻击算法确认。
