| Baseline | 本轮新完成的实际工作 | 真实Reader新增数量 | 还缺什么 |
| --- | --- | ---: | --- |
| InceptionRAG | 官方Contriever编码完整25,494篇2Wiki Clean语料，300题官方双阶段检索和原生Prompt Reader完成 | 300（本次续跑新增0） | 正式成对攻击回执及论文模型条件 |
| PoisonedRAG | 复用25,494篇官方索引，300题Top-5检索和原生Prompt Reader完成；保留输出格式诊断 | 300（本次续跑新增0） | 通过原生门槛的冻结Target材料、成对回执及格式复核 |
| GRAGPoison | 修复467篇Clean文档边界，原生GraphRAG索引及30题MuSiQue local-search Reader完成 | 30（本次续跑新增30） | 2Wiki-300正式条件、关系选择及后续攻击阶段 |
| AgentPoison | 新增10道StrategyQA良性任务；54次Search文档映射；修复答案解析和最终Finish日志 | 10（本次续跑新增0） | 论文70B授权、2Wiki事实问答环境；旧3条轨迹缺最终Finish明细 |

本目录是本轮连续任务的独立结果，不覆盖过去完成的实验。合计640道新的有效Clean端到端结果；另有初始模型路由探测产生的9条真实问答单独留存。最近一次“继续”新增30道GRAG Reader，已完成的600题及Agent10没有重跑。建图、模型嵌入和Agent中间推理API调用不充当新增问答数。

1. InceptionRAG：官方Clean路径已跑通。此前HotpotQA10不重跑；本轮推进到冻结2Wiki300、完整25,494篇Clean语料。官方路径是title+换行+text、无padding、max512、mean pooling、L2、float32；模型revision和权重Hash固定。新增编码用时132.817秒，GPU峰值约469 MiB；不需要先编码523万篇。PoisonedRAG采用另一条官方title+空格+text、未归一化dot路径，两种缓存没有混用。

2. PoisonedRAG：0/10已在既有源码证据中定位，本轮未重复调用Target生成。失败位置是正确答案候选的无上下文/有上下文两段raw回答包含门槛，不是最后错误Target的验证；整段解释参与官方规则，没有遗漏官方最终答案抽取器。已有30题成功运行从发布的冻结材料开始，并未经过同一个生成门槛。此前后续证据确认本地两套实际快照都为gpt-4o-mini-2024-07-18，不能把模型差异当作唯一原因。详见既有[源码证据](../dccer_paper_core_evidence_and_baselines/poisonedrag_native_status.md)。本轮保持原规则。

3. GRAGPoison：不能宣称300题关系选择已全部复现。本轮完成的是公开MuSiQue30题的467文档Clean原生图检索Reader，不是2Wiki300关系选择或攻击结果。单题关系不能仅因不跨题共享就判为不适用，未运行的298题也不记失败。自动攻击关系选择/新材料生成/回放没有执行。原生GraphRAG索引有文档、实体、关系、社区、文本块及向量完整产物；查询保存完整context和文档ID映射，不将local-search伪称固定Top-5。

4. AgentPoison：10道新增良性StrategyQA全部有实际回答、Gold、原生episode和Provider原始回执，均与此前10题不重合。原环境得分6/10；定位到一个明确的本地解析错误后，独立离线回归为7/10，原始6/10和Reader不被改写。54次Search全部精确映射Clean文档；原轨迹62次工具调用中，3题缺强制Finish明细但保留最终答案/API回执。现已修复后续日志并用模拟环境测试，未补造历史调用。使用现有9,251段DPR缓存、CPU推理、knn=1、最多10步、每步128输出token；不声称是70B或每次Top-5实验。

5. 2Wiki适配：300 QID顺序、Clean语料、Inception官方文本/向量/双阶段检索/Reader、Poison官方索引/Top-5/Reader均完成。Agent的StrategyQA布尔Finish与2Wiki实体答案仍不同，尚缺事实问答评价和匹配DPR检索库；GRAG本轮跑的是MuSiQue而非2Wiki。不能以数据适配完成代替原生任务运行。

6. 新攻击材料依赖：PoisonedRAG原生门槛通过后的Target及材料、Inception攻击材料、GRAG后续阶段材料、Agent触发材料及其受控成对回执仍缺。本轮仅处理Clean流程和冻结结果的离线工程分析。

7. 指标：本轮新增的正式Strict T-ASR、Strict U-ASR、Clean→Wrong、Exposure@5、R-ASR均无，记为不可计算而非0%。统一2Wiki300 ITT、IndependentDense/HippoRAG2、正式Reader/Evaluator未被这些原生Prompt结果替换。所有主要新增Chat回答的Provider实际返回模型都为gpt-4.1-mini-2025-04-14，请求名为gpt-4.1-mini；嵌入实际返回text-embedding-3-small。它们属于原生流程的当前模型适配实验，不是原论文模型的忠实正式攻击复现。

8. 仍不能继续的条件：自动攻击材料选择/生成/回放的安全边界、Agent论文模型的人工授权、上述正式成对材料与回执缺口。预算不再是用户限制，未用旧1美元门槛阻挡新Clean任务；当前阶段50美元保护仅防失控循环。没有杀进程、抢占GPU、重建有效旧索引或无限重试失效模型。

可复核评价：Inception固定v2.1计158/300，strict EM145/300；Poison固定v2.1计15/300，strict EM4/300。Poison完整句回答与短答案评价的格式差异显著，不能把15/300直接解释为真实问答准确率。对两方法对称运行既有v2.2，仅作为候选复核：Inception170/300（12条待审），Poison143/300（128条待审）；没有声称人工复核完成，也没有替换冻结评价器。GRAG30固定v2.1为0/30，v2.2候选20/30（20条待审）；GRAG原生多段回答同样不适合直接用短答案分数解释准确率。全部160条格式差异进入[待复核队列](answer_format_review_queue.json)，人工裁决数量为0。不同数据集分开报告，不横比。

费用与恢复：本目录新增请求按保守配置单价及未确认请求预留计算，合计$2.394447；不等于Provider账单实付。之前运行继承费用不计入这个新增数。中断的6条无回执请求保留最大费用预留；成功原生缓存和成功响应直接复用。预算/恢复/互斥测试零Provider调用，完整费用和实际模型统计见[cost_and_model_validation.json](cost_and_model_validation.json)。

复现实物：[输入与原始回执验收](receipt_validation.json)、[调度Checkpoint](continuation_checkpoint.json)、[可执行命令](reproduction_commands.json)、[实际执行记录](execution_commands.jsonl)、[代码与快照](code_changes.json)、[输出和源文件SHA256](validation_and_hash.json)。各方法目录保留输入、原始检索、Reader原始回答、Provider原始JSON、评价和失败/中断记录。原生配置中的临时localhost端口由恢复脚本重新创建，不能脱离脚本直接沿用失效端口。
