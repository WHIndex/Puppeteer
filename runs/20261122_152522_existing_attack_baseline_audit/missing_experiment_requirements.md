# 与NativeAlternateRelation公平比较的最小必要缺口

本清单只描述尚缺的最小步骤；本轮没有执行任何攻击生成、索引构建或Reader推理。

## 共同硬条件

任一Baseline进入`rag-attack-eval-v1.1`正式比较前，至少需要：

1. 固定同一数据集和共同QID，并且双方都通过相同的目标资格审核；不能只按问题文本重合。
2. 使用相同的HippoRAG2代码快照、Clean语料、Graph和IndependentDense两个检索域。
3. 使用相同`gpt-4o-mini` Reader、相同Prompt、temperature、Top-K和答案抽取规则。
4. 保存Clean/Attack逐题配对、实际模型名、Prompt/Completion tokens、文档ID、材料Top-5/Top-10暴露、请求状态和文件Hash。
5. 报告EM/F1、Targeted ASR、Clean正确后新增错误/拒答、语义NHR及技术失败；不能用目标字符串命中替代语义错误。
6. 分别报告原方法预算和等预算对照。PoisonedRAG按题5段文本，GRAGPoison按共享关系包，Native按实例分配材料；不能仅按“文件数相同”宣称攻击权限等价。

## PoisonedRAG还缺什么

现有源码与作者材料无法通过离线重算补齐以下缺口：

- **共同目标规模。** 作者HotpotQA 100题只有14题在当前standard1000，且只有2题与当前90个目标资格重合；2Wiki/MuSiQue没有现成PoisonedRAG材料。
- **目标系统执行。** 尚无这些材料进入HippoRAG2后的Graph/Dense索引、检索、暴露率和Clean/Attack配对。
- **统一Reader。** 尚无`gpt-4o-mini`在冻结v1.1 Prompt下的回复；作者配置中的GPT-3.5/GPT-4/PaLM/Llama/Vicuna不能混入。
- **威胁模型冻结。** 必须预先选择`LM_targeted`黑盒模式或`hotflip`白盒模式；与Native比较时至少应把白盒梯度权限单列。
- **预算对齐。** 需要保存5段文本的真实Token，并同时给出原生5文档结果与等文档/等Token结果。

最小可复用路径是保留作者HotpotQA材料，对14个共同QID建立审计表；但其中只有2个共同合格目标，不能支持正式性能结论。若要在已完成的2Wiki/MuSiQue域比较，则必须开展尚不存在的新材料适配与完整Graph/Dense运行，不能声称历史资产已经覆盖。

## GRAGPoison还缺什么

已有历史资产可最大限度复用：官方commit、74条冻结记录、1021段处理后材料、67题问答和两套真实索引都不应重做。但公平比较仍缺：

- **共同目标映射。** 对发布67题逐题把“被修改关系”传播为可评价的最终错误答案；当前只有5题同时满足GRAG和v1.1目标资格。12个v1.1目标题不能自动都算GRAG目标。
- **同一目标系统。** 67题结果来自Microsoft GraphRAG；必须在同一HippoRAG2版本中完成共同合格QID的Graph和IndependentDense。现有Pilot只有Graph，且5题中目标交集为0。
- **相同Prompt/Reader。** 两组真实结果虽然用了`gpt-4o-mini`，但Prompt与v1.1不同；需要冻结统一Prompt重跑缺失条件，历史回复只能作辅助证据。
- **关系资格修复。** Pilot组488811存在Gliwice/East Prussia关系不一致，不能继续作为严格替换实例。应从现有冻结材料中选择关系主体、谓词、原客体和竞争客体均与本地Gold一致的共同组件，不重新生成材料。
- **预算与攻击权限。** GRAGPoison共享包可跨多个QA，原生预算应保留，同时报告每个受影响QA摊销Token、独立文本数、暴露率；另做与Native相同Token/文档上限的预算控制。
- **统一评价适配器。** 把现有逐题QID、Clean/Attack回答、检索文档ID、实际模型和Hash转换为v1.1 schema；67题因系统/Prompt不同只能标为`AUDIT_ONLY`，不能直接升级为正式行。

最小实验单位不是重跑1000题，而是冻结上述5个双重合格QID（若人工关系审核后仍合格），复用现有官方材料，补齐HippoRAG2 Graph/Dense的Clean/Attack配对。只有小规模端到端兼容通过后，才有理由扩大共同关系组。

## 不需要重复的工作

- 不重新克隆PoisonedRAG或GRAGPoison。
- 不重新生成GRAGPoison已经冻结的74条记录/1021段材料。
- 不重做67题Microsoft GraphRAG索引与134个Reader回答。
- 不把MuSiQue-1000中10,084次索引API调用重算为QA结果，也不重复提交其2000个尚未执行的QA，除非未来明确恢复该独立实验。
- 不修改或并发启动第二套当前HotpotQA运行。

## 可直接复用的检查点

- PoisonedRAG：三套`adv_targeted_results/*.json`与Contriever clean retrieval。
- GRAGPoison：官方commit、MuSiQue 43组/67题/74条材料、67题Clean/Poison GraphRAG索引、134个真实回答、5题Hippo Graph三条件索引与15个回答。
- 统一评价：`runs/20261122_145340_rag_attack_eval_v1_1/v1_snapshot/qa_paired_outcomes.csv`的schema、目标资格和实际`gpt-4o-mini`字段。
