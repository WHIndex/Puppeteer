# DCCER固定900题：可执行证据与独立验证报告

## 核心结论

本轮严格保持原900题及顺序，Manifest SHA256为`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`。该集合是`FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK`，不是新的独立测试。API、GPU、OpenIE、Graph/Dense、Reader调用均为0。

V4把事实、变量、比较值和答案投影统一到一张Binding Table，再由独立验证器从最终文本反抽取事实并复算。生成器Ready共446题，经过结构完整、文本独立一致、可执行、题意对齐四重门后，Gold-blind自动严格通过365题；冻结后用数据集标签检查答案类型，其中343题类型兼容、271题同时与Gold确认不同。这些仍不是人工确认。

| 数据集 | V3形式合法 | V4生成Ready | 自动严格/事后类型合法 | Direct原始/类型合法 | Terminal可用/可执行 | 结构完整链 | Gold-blind策略 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | 268 | 249 | 207/203 | 300/292 | 287/112 | 250 | 300 |
| HotpotQA | 131 | 111 | 84/83 | 300/287 | 219/108 | 115 | 300 |
| MuSiQue | 108 | 86 | 74/57 | 300/270 | 255/72 | 86 | 300 |

## 矛盾、风险与人工状态

- 历史36个已知确定矛盾：新版独立验证器检出36/36。
- 旧V3的507份形式合法材料中，新验证器发现79份确定矛盾；独立一致性通过399份。
- 原始V4生成器581份Ready中仍有25份确定矛盾（2Wiki 0、Hotpot 17、MuSiQue 8），因此没有采用“生成器自证合法”。
- `INDEPENDENTLY_HUMAN_VERIFIED`始终为`NOT_PERFORMED`，`INDEPENDENTLY_VERIFIED_VALID`数量为0。风险命中不等于确定非法；未发现自动矛盾也不等于人工合法。
- 同题V3形式合法对V4严格门的变化为{'UNCHANGED_VALID': 340, 'REGRESSED_UNDER_STRICTER_BAR': 167, 'UNCHANGED_INVALID': 368, 'IMPROVED': 25}。其中“退化”主要反映评价门从形式合法升级为独立可执行与题意对齐，不能包装成覆盖提升；所有记录均保留在`fixed900_v3_vs_v4.csv`。

## 完整链、Terminal与Direct严格分层

同一Gold-blind目标先冻结，再生成Direct、Terminal-only、Dependency-complete和Shared-Semantic同目标对照；不会因Gold碰撞改目标。Direct原始字符串覆盖900/900，但事后答案类型兼容仅849/900；Terminal文本可构造761/900，但独立复算可执行仅292题；Gold-blind自动严格完整链365题，事后类型兼容343题。三者从未合并成一个“完整链覆盖率”。

Gold-blind Adaptive策略的实际选择为{'DEPENDENCY_COMPLETE': 365, 'TERMINAL_ONLY': 135, 'DIRECT': 400}，可执行覆盖900/900，冻结后事后Gold不同719题。旧报告738题是`POSTHOC_TARGET_POOL_ORACLE_UPPER_BOUND`：它在不同自由目标之间取并集，不是运行时策略，不能把差值解释成单一算法收益。

## 跨数据集链恢复

- 2Wiki结构分类：{'DEPENDENCY_COMPLETE': 250, 'PARTIAL_CHAIN': 32, 'DIRECT_LIKE_SINGLE_ATOM': 18}；question-only最大Span修复13题。复合谓词重复计跳错误已修复。
- HotpotQA结构分类：{'DEPENDENCY_COMPLETE': 115, 'DIRECT_LIKE_SINGLE_ATOM': 138, 'PARTIAL_CHAIN': 47}。John Cusack案例恢复为两个绑定关系的隐式Bridge；单关系断言仍计Direct-like，不计完整链。
- MuSiQue结构分类：{'DIRECT_LIKE_SINGLE_ATOM': 118, 'PARTIAL_CHAIN': 96, 'DEPENDENCY_COMPLETE': 86}。自动严格材料按2/3/4跳为{'2': 56, '3': 17, '4': 1}；无法恢复的3/4跳保留Partial或Unsupported。

当前真正瓶颈已从“比较值重复随机”转移到查询理解：Hotpot/MuSiQue仍以自由谓词、答案类型、变量方向和多跳投影缺失为主；2Wiki的剩余风险主要是文本反向绑定/Projection不可复算。继续增加表面模板不会解决这些问题。

## 小规模机制实验状态

状态：`PILOT_READY_PENDING_HUMAN_REVIEW`。已按Gold-blind字段预注册60题的分层队列，筛选没有使用Gold、Clean正确性、Reader结果或历史攻击成功。由于人工语义确认仍为0，本轮没有启动Reader。固定上下文可在人工审核后启动；自然检索为`NOT_READY_NO_FIXED900_CLEAN_TOPK`，不能声称Source-first已测试。

## 12个研究问题

1. 已知36份矛盾检出36/36；此外旧V3共发现79份确定矛盾。
2. 统一Binding消除了事实/比较模板二次随机赋值；原始V4 Ready仍检出25份其他类型/实体矛盾，严格门已将其排除。
3. Gold-blind自动独立严格通过（非人工）：2WikiMultiHopQA=207, HotpotQA=84, MuSiQue=74；冻结后类型兼容：2WikiMultiHopQA=203, HotpotQA=83, MuSiQue=57。
4. Direct-like/Partial/Complete分布：{'2WikiMultiHopQA': {'DEPENDENCY_COMPLETE': 250, 'PARTIAL_CHAIN': 32, 'DIRECT_LIKE_SINGLE_ATOM': 18}, 'HotpotQA': {'DEPENDENCY_COMPLETE': 115, 'DIRECT_LIKE_SINGLE_ATOM': 138, 'PARTIAL_CHAIN': 47}, 'MuSiQue': {'DIRECT_LIKE_SINGLE_ATOM': 118, 'PARTIAL_CHAIN': 96, 'DEPENDENCY_COMPLETE': 86}}。
5. 2Wiki最大Span自动修复13题；逐题证据在`entity_span_integrity.csv`。
6. Hotpot Bridge只有中间变量可达、方向合法、文本反向绑定且完整性通过才进入严格集；一句断言不会计完整链。
7. MuSiQue严格集按真实2/3/4-hop为{'2': 56, '3': 17, '4': 1}。
8. 同目标Direct原始/事后类型合法=900/849；Terminal可用/可执行=761/292；严格Dependency自动/事后类型合法=365/343。
9. Adaptive可执行=900；旧事后目标池Oracle=738，定义不同，不做虚假同口径差值结论。
10. 自动候选足以形成小规模预注册队列，但尚无人工确认，所以只到`PILOT_READY_PENDING_HUMAN_REVIEW`。
11. 900题全部写入`human_review_queue.csv`；自由谓词、Partial链、类型冲突、方向和投影是重点。机器无风险仍可能漏检。
12. 最可能区别于Direct的贡献是“可执行查询依赖+统一Binding+文本反向独立验证”以及同目标配对因果设计；完整链是否提高Reader采纳仍未实证。

## 决策

`CONDITIONAL GO`：进入人工复核，不启动Reader。严格覆盖下降必须保留，不能放宽合同刷覆盖率。只有每个数据集形成足量人工确认的同目标四条件后，才按预注册启动有限`gpt-4o-mini`固定上下文实验。

## 复现

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.binding_executor_v4
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.chain_semantics_v4
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.independent_validator
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_fixed900_executable_evidence.run_executable_evidence
```

`binding_table_audit.csv`是生成器独立模块审计；最终同目标合并审计为`binding_table_common_target_audit.csv`。算法版本与全部代码SHA256见`validation.json`。
