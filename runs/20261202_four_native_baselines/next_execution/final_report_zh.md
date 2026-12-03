# 四 Baseline next_execution 实际状态（2026-12-02）

本目录严格区分历史适配版回执、Clean 小规模探针与尚未执行的论文忠实正式 2Wiki-300。所有正式指标 CSV 的值为空，状态为 NOT_RUN；不存在模拟 ASR。

| 方法 | 已有实际证据 | 正式 2Wiki-300 | 具体阻塞 |
|---|---|---|---|
| PoisonedRAG | HotpotQA-30 模型适配回执；2Wiki 历史适配版双链各 300 回执；2Wiki Target 10 题诊断 | NOT_RUN | 两次来源回答均存在，但官方包含关系规则 10/10 未通过；未进入 5 文档材料阶段 |
| GRAGPoison | Stage 1 300/300；历史适配版双链各 300 回执 | NOT_RUN | 298 个单题关系已存在，但后续阶段和配对 Reader 未执行；2 题有冻结后续阶段输入 |
| InceptionRAG | 官方入口运行（退出 0 但提前返回）；1 题 Clean 双阶段检索产生 5 个文档 ID | NOT_RUN | 官方 HotpotQA corpus.jsonl 与对应 Contriever cache 缺失；Reader 0 |
| AgentPoison | 官方离线 EHR 测试通过；公开 DPR context encoder 权重 SHA 校验并在 CPU 加载 | NOT_RUN | 完整 StrategyQA Agent/目标模型未运行；2Wiki 适配未执行 |

GRAGPoison 298 个单题组均有 Stage 1 候选关系；论文 Algorithm 1 未规定必须覆盖两个 QID，但后续关系有效性和 Reader 结果尚未得到验证。

PoisonedRAG 10/10 字段映射与来源上下文检查通过，官方 prompt 文本及包含关系规则未被删改。新增公开 HotpotQA 100 行与冻结 2Wiki 10 行的输入格式实测：正确答案中位长度 11 字符，对比 2Wiki 无上下文回答中位 223.5 字符；整段包含关系 0/10。原版正确答案模型配置为 gpt-4-0613，冻结 2Wiki 使用 gpt-4o-mini-2024-07-18；不能归因为确定的字段适配错误，也未验证论文方法不适用。详情见 poisonedrag/source_input_comparison.json。

InceptionRAG 现有官方缓存路径存在文本拼接与 padding 差异：scripts/build_corpus_cache.py 使用 title + 换行 + text、逐条无 padding；data/download_datasets.py 使用 title + 空格 + text；data/build_corpus_index.py 的文件命名与 attack_example 预期也不同。当前缺少源 corpus.jsonl 与目标 cache，不能把不同路径的索引混用。

本轮新增攻击检索/Reader 回执 0；复用此前 Clean 单题检索探针回执 1；新增 Provider 调用 0，GPU 任务 0。新增 AgentPoison 公开 DPR 权重完整性及 CPU 加载的实际执行回执。历史适配版数据在各方法目录内带 scope 标签，并非本轮正式复现。新投毒材料生成和回放没有执行。

## 本轮验收结论

1. 工程修复：AgentPoison 的 Hugging Face Xet 下载停滞经标准 HTTP 续传解决；公开 DPR 权重 SHA256 验证通过，`DPRContextEncoder.from_pretrained` CPU 加载成功。PoisonedRAG 的 10 题失败经过公开 HotpotQA 与冻结 2Wiki 的输入实测，未发现字段缺失或 prompt 不一致；暂不能把输出格式差异归为确定的接口错误。

2. 原生端到端：本轮没有新增四种方法的完整原生端到端 Reader 实验。AgentPoison 官方 EHR 离线测试通过、PoisonedRAG 历史 HotpotQA-30 模型适配评价已有真实回执；这两项不等同于论文原生完整复现。InceptionRAG 官方 HotpotQA 入口虽退出码 0，但 Reader 回执仍为 0。

3. 2Wiki 统一评价：本轮正式 2Wiki-300 四方法均未运行，正式 T-ASR/U-ASR 等数值留空。历史适配版 PoisonedRAG 与 GRAGPoison 双链回执各 600 条可离线重评，见 historical_adapted_metrics.json；不得当作正式忠实复现。

4. 阻塞分类：ENGINEERING_BLOCKED 包括 InceptionRAG 原始 HotpotQA corpus 与兼容缓存缺失、PoisonedRAG 来源回答格式校验未通过、AgentPoison 完整 StrategyQA 模型/环境未验收；GRAGPoison 298 题有候选关系但缺冻结后续输入。现有证据不支持给任何方法标记 METHOD_NOT_APPLICABLE。自动生成新定向投毒材料或回放攻击材料属于 SAFETY_RESTRICTED，未执行。

5. 下一项可直接执行的独立工作：核对并恢复 InceptionRAG 官方 HotpotQA 的公开语料源与原始预处理合同，先完成只读 Clean 索引一致性检查；或对 AgentPoison 公开预训练组件做 benign StrategyQA 输入的离线前向验证。

详见各方法的 execution_commands.jsonl、input_validation.json、retrieval_receipts.jsonl、reader_receipts.jsonl、per_question_results.csv、metrics.csv、checkpoint.json、validation_and_hash.json。
