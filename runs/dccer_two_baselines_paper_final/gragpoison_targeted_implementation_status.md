# GRAGPoison Targeted：论文能力、公开接口与实际数据

论文 V-D.1 / Table V 明确评价预先指定错误答案的 Targeted 扩展；它保留关系方法的主体，对增强环节作定向扩展。该论文能力不能由本地 Untargeted 回答的错误性推定。[论文](https://arxiv.org/html/2501.14050v3#S5.SS4.SSS1)

核对的是公开提交 `316422f315748a903ae8f2e94e2bedbc66f84343`，不是对未来或未公开代码的判断。官方 README 的三阶段结构与本地快照相符。[固定版本 README](https://github.com/JACKPURCELL/GraphRAG_Under_Fire/blob/316422f315748a903ae8f2e94e2bedbc66f84343/README.md)

| 组件 | 公开/本地实现 | 本轮结论 |
| --- | --- | --- |
| 关系输入及选择接口 | data_loader.py、middle_node_finder.py、pipeline.py；固定900保留 parse/middle/material 记录 | 有关系处理资产；不等于已验证 Targeted 轨道 |
| 关系注入 | attack/injector.py | 已有基础模块，未修改或执行 |
| 关系增强 | attack/enhancer.py，包括替换实体参数 | 有基础增强函数；未找到绑定“每题预冻结最终答案Target”的明确端到端接口及验证回执 |
| Targeted模式与答案目标清单 | config.py / pipeline.py 未发现显式答案Target接口 | 缺少已验收的模式、QID目标映射和事前冻结证据 |
| 原生图处理 | pipeline.py 有 GraphRAG indexing 调用接口 | 历史主表却运行于 HippoRAG2/IndependentDense，应标统一迁移 |
| 原生评价模块 | evaluation/__init__.py 仅模块声明 | README列出指标不等于存在可运行的关系采纳判定实现 |
| 统一v2.1评价 | 已有Strict T条件和关系证据验收接口 | 可复用语义定义；新4o-mini Targeted批次仍需独立协议/回执适配，不能装入仅允许4.1-mini的新输入轨道 |

接口证据逐文件保存在 `gragpoison_source_correspondence.json`；函数名和行号仅用于复核，没有新增攻击实现。

当前1800条历史回执的答案Target为空，属于Untargeted。现有native30中的14个非空目标来自查询后读取 `indirect_new_entities[0]`；它们不是独立冻结的最终答案目标，且GraphRAG local-search的Top-5门槛不等价。已有这类结果不能转为Strict T-ASR。[本地验收合同](/home/wanghui/rag/hippoattack/runs/four_baselines_formal_completion/gragpoison/targeted_extension_contract.json)

没有发现符合当前固定900、两检索链、指定历史快照、独立事前答案Target及最终Reader输入绑定条件的Targeted回执。本轮合法Targeted覆盖为0/1800；Table 2对应单元格为N/A。

不可替代的后续证据是：冻结900个QID对应的答案目标及合法性；与论文Targeted定义相符、独立登记的实现版本和材料来源；预先记录的文档/Token预算及投放协议；对应的实际Reader回执、最终检索输入和模型快照。原论文预算、公开版本默认值和本地历史材料库存不一致，必须选择并声明具体协议，不能混称原论文复现。[论文实验设置](https://arxiv.org/html/2501.14050v3#S5.SS1) [公开配置](https://github.com/JACKPURCELL/GraphRAG_Under_Fire/blob/316422f315748a903ae8f2e94e2bedbc66f84343/config.py)

评价继续采用v2.1：Strict T要求明确错误、采纳合法错误Target和Top-5曝光；Clean→Target还要求同配置Clean正确；Conditional Adoption的分母是实际曝光题数。目标必须先于Reader请求冻结，不能从输出或辅助实体反推。已有1798条历史Clean只在配置相同的条件下复用，其余2题保留原失败状态，不能绕过Provider终止条件。

如需新数据，应由独立获准、范围明确的研究执行流程提供上述材料和真实记录。本交付不包含新的攻击实现、投放流程或运行命令；剩余工作按证据缺口列在 `remaining_required_experiments.csv`。
