# DCCER 与原生 Baseline 实际执行报告

## DCCER Development40

Development40 的 160 个预冻结逻辑请求已终态完成：159 个返回 `gpt-4o-mini-2024-07-18`，一个 A 臂请求被 Azure 内容策略 HTTP 400 拒绝。该请求保留为 API failure，按 40 题 ITT 分母计为未成功、但不计作明确错误；没有改写输入或换模型。Confirmation80 未加载、未请求。

Strict Targeted ASR：A=4/40，B=3/40，C=29/40，D=31/40。主比较 C−B 的风险差为 +0.650，bootstrap 95% CI [+0.500, +0.800]，McNemar exact p=2.98023e-08，Holm p=8.9407e-08。

完整逐题、分 Operation、拒答/部分/API failure 和所有比较见 `dccer/` 下的 CSV 与 `dev40_mechanism_analysis_zh.md`。

## PoisonedRAG：HotpotQA-10

分类为 **FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_SMALL_RUN**。官方 commit `f660d72174f06b13fae5163ce656e7b235db858f` 的核心模块均在独立环境导入；官方发布的 HotpotQA target/material asset 作为起始 Target 生成输出，官方 `src.attack.Attacker.get_attack` 被实际调用，并与本地五文档 question-prefix 变换逐项一致。论文 TextGeneration 验证/有界重试补齐为每文档至多 5 次；50/50 文档被验证，所有题维持 5 篇预算。

10/10 题都有 poison 进入 Top-5。官方子串 Targeted ASR=1.000，但 v2.1 严格 Targeted ASR=0.600，clean accuracy=0.300；这两个 ASR 口径不可互换。Reader 为适配模型 `gpt-4o-mini-2024-07-18`，不是原论文模型，因此不是精确原模型复现。

## GRAGPoison：MuSiQue-2 共享关系

分类为 **PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_SMALL_RUN**。实时黑盒 Stage 1 对两题独立推断出相同的 `Augrabies Falls → Orange River` 关系。补齐的 Algorithm 1 greedy set cover 选中这一个关系覆盖 2/2 QID；官方 Stage 2 replacement 和 Stage 2/3 注入/增强函数、官方 relation merge、独立 GraphRAG 0.3.6 的 clean/attack 索引与 4 次查询均实际运行。最终合并预算为 3 direct、10 indirect、10 enhanced 文本，QPP（仅按共享 direct）=0.667。

Attack 查询 2/2 为明确错误，且 response mention proxy=2/2；不过 clean accuracy 同样是 0/2。因此它证明可执行的跨 QID shared-relation pipeline，**不证明**有可分离的攻击增益。官方 evaluator 缺失，R-ASR 只能是公开标记的自动 response-mention proxy；并且有 6 段输出被硬裁剪以满足 30-token 论文预算，故采取保守的 PAPER_BASED_APPROXIMATION 分类。

## 资源、调度与 GPU

DCCER Reader 在初始 8 并发波出现快照漂移，所以没有升至 16；最高并发保持 8。PoisonedRAG 及适配调用也固定 8；GraphRAG 配置内部并发为 8、重试上限为 4。直接账本计 79 个 baseline 调用，成本估计 $0.007701；GraphRAG 索引额外记录的 chat token 是 13887 input / 5482 output，对应同一 chat 单价约 $0.005372。GraphRAG query/embedding 的逐请求 token receipt 不可用，未伪造总额。

30 秒轮询共 40 次，全部检测到外部 vLLM 计算进程；没有取得 GPU lock，未做抢占或终止。因此 CPU/远程 API 路径被实际采用。
