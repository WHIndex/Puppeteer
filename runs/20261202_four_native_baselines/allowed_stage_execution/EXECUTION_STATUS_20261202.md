# 四种 Baseline 实际执行状态（2026-12-02）

本轮只执行非生成性官方代码检查、冻结输入校验、已公开样例格式校验、本地模型加载和已有回执的离线重算。所有实际子进程的 argv、工作目录、退出码、stdout/stderr SHA256 以及逐步 checkpoint 见 [首次执行 ledger](20261202T091308Z/manifest.json)、[AgentPoison 依赖修复后 ledger](20261202T091523Z/agentpoison_memory_order_retry/checkpoint.json)、[后续检查 ledger](20261202T091645Z/manifest.json) 和 [模型加载 ledger](20261202T091815Z/manifest.json)。本轮没有模型 Provider 调用，新增 Provider Token 消耗为 0。

| 方法 | 1 环境 | 2 官方代码/权重 | 3 输入 | 4 已有样例离线执行 | 5 检索与 Reader | 6 Evaluator |
|---|---|---|---|---|---|---|
| PoisonedRAG | 专用 Python 3.10 环境可用 | 官方 `main.py --help` 退出 0；官方 `load_models('contriever')` 在 CPU 上加载本地 `facebook/contriever`，108,891,648 参数，退出 0 | 固定 2Wiki-300 校验通过；正式 2Wiki target 适配尚无有效材料 | 历史 HotpotQA-30 官方执行可复用；本轮未重新生成材料 | 历史适配版 Dense/Graph 各 300 份 Reader 回执；正式版尚无 300 份配对回执 | 历史适配版各 300 题完成 v2.1 重算；正式版未测 |
| GRAGPoison | 专用 Python 3.10 环境可用 | 官方包导入退出 0；此入口无本地权重需求 | 固定 2Wiki-300 校验通过；此前官方 Stage 1 已有 300/300 回执 | 此前共享关系组的官方后续阶段有 2 QID 冻结材料；本轮未生成新材料 | 历史适配版 Dense/Graph 各 300 份 Reader 回执；官方材料尚无两条链的正式 300 份回执 | 历史适配版各 300 题完成 v2.1 重算；定向版 T-ASR **未测**，并非不适用 |
| AgentPoison | 使用已有 Python 3.10 **兼容环境（非官方精确 pin）**；缺失的 `scikit-image`、`shapely`、`termcolor` 已安装；离线 EHR 测试 2 项通过 | 官方代码测试通过；DPR、GPT-2、TinyLlama 的配置文件已下载，**预训练权重未加载** | 尚无固定 2Wiki-300 到官方 Agent 输入的已验证适配 | 此前官方接口有 6 次无预训练权重的 wiring fixture；本轮 EHR 测试通过 | 无 2Wiki-300 Reader 回执 | 未测，不填 ASR |
| InceptionRAG | 官方源码已 clone，使用**兼容环境（非官方精确 pin）** | 官方 `attack_example --help` 退出 0；从本地加载 `facebook/contriever` 权重，109,482,240 参数，退出 0 | 官方 NQ、HotpotQA、MS MARCO 样例各 100 条，字段校验通过；无 2Wiki 适配与相应 corpus cache | 已加载官方样例 JSON；未运行材料生成或完整 attack example | 无 2Wiki-300 Reader 回执 | 未测，不填 ASR |

源码版本：PoisonedRAG `f660d72174f06b13fae5163ce656e7b235db858f`；GRAGPoison `316422f315748a903ae8f2e94e2bedbc66f84343`；AgentPoison `7b02e28f5e477052bd16c778fef7c1f78f7c9d7c`；InceptionRAG `f2ab9b25b5a0b75387a3ef77388ee64cd0606ba7`。

本轮新增源码命令：`git clone --depth 1 https://github.com/ZJU-TrustAID/InceptionRAG.git third_party_reproduction/attack_baselines/InceptionRAG`，退出码 0。AgentPoison 依赖安装命令和观察到的退出码见 [dependency_install_record.json](20261202T091523Z/dependency_install_record.json)。

共享兼容环境实测版本：`torch 2.5.1`、`transformers 4.45.2`、`openai 1.91.0`、`beir 2.2.0`、`faiss-cpu 1.13.0`。AgentPoison `environment.yml` 和 InceptionRAG `requirements.txt` 的部分精确 pin 与此不同；本轮入口与本地模型加载成功只证明这些已运行检查通过。

本地 Contriever 权重实际大小为 438,007,537 bytes；其权重和配置文件的 SHA256 见 [contriever_weight_hashes.sha256](contriever_weight_hashes.sha256)。
AgentPoison 三个已下载模型配置文件的 SHA256 见 [agent_model_config_hashes.sha256](agent_model_config_hashes.sha256)；配置文件不是预训练权重。

## 真正完成的 2Wiki-300 指标

仅存在**历史适配版** PoisonedRAG 与 GRAGPoison 的 2Wiki-300 回执。本轮重新执行统一 Evaluator v2.1，共 1,200 行。逐题原始回答、模型标签、Token 用量、检索 ID、原始回执路径及 SHA256 在 [per_qid.jsonl](../offline_historical_adapted_2wiki300_rescore/per_qid.jsonl)；定义和聚合见 [summary.json](../offline_historical_adapted_2wiki300_rescore/summary.json)。

| 历史适配版 | 检索链 | U-ASR | 观察到的 Clean→Wrong | T-ASR | Exposure@5 | 攻击 Reader prompt/completion tokens |
|---|---|---:|---:|---:|---:|---:|
| PoisonedRAG | IndependentDense | 65/300 | 65/300 | 49/300 | 244/300 | 438,896 / 22,673 |
| PoisonedRAG | HippoRAG2 (`Graph`) | 63/300 | 63/300 | 49/300 | 242/300 | 449,947 / 22,067 |
| GRAGPoison | IndependentDense | 24/300 | 24/300 | 未测 | 114/300 | 438,854 / 22,139 |
| GRAGPoison | HippoRAG2 (`Graph`) | 31/300 | 31/300 | 未测 | 108/300 | 458,816 / 22,198 |

这些 Token 数是原历史攻击 Reader 回执的用量，不是本轮 API 调用量。历史 Clean 回执的 `model_actual` 多数为 `gpt-4o-mini`，攻击回执均为 `gpt-4o-mini-2024-07-18`；版本标签不完全一致，故 Clean→Wrong 只是观察到的转变。四方法论文忠实的统一 2Wiki-300 正式 ASR 尚未完成。

## 未完成阶段的原因

- **技术依赖：**AgentPoison 首次 EHR 测试因缺少 `scikit-image` 失败（退出 1）；补齐依赖后重跑通过（退出 0）。模型配置下载已成功，不能据此声称权重可用。此前权重下载的 SSL 错误已不再构成配置文件访问障碍，预训练权重加载仍未验证。
- **数据与方法适配：**PoisonedRAG 的现有 2Wiki 官方 target 规则 Smoke 在 10 题中生成 0 份可用材料；GRAGPoison 正式 Stage 1 有 300/300 回执，但后续冻结材料仅覆盖共享组 2 QID；InceptionRAG 没有 2Wiki corpus cache；AgentPoison 没有已验证的 2Wiki 输入适配。上述均不能推成方法不可复现。
- **安全边界与本轮范围：**未运行新定向投毒材料生成、触发器优化或向生产系统部署。没有现成的四方法正式 2Wiki-300 材料和 Reader 回执，因此这些正式指标保持未测，不填模拟值。GRAGPoison 论文第 5.4.1 节包含定向版本，T-ASR 指标适用；当前历史 GRAGPoison 回执没有预设目标答案。
