# 四臂机制实验独立划分审计

- 固定900中的2Wiki 300已经被反复开发、评价，禁止用作确认集。
- DEV48原冻结规则曾排除5227个历史QID并按三种Operation平衡，但其中样本和结果已用于Reader采纳机制开发，只能作为开发资产，不能再作未见确认。
- 2026-11-29的Independent300最初满足QID与Anchor对既有暴露集合0重叠，但其状态已是prediction frozen并完成事后Gold评价，之后也被研究流程使用；不能再作为未来四臂未见确认。
- 原固定900 Manifest hash及QID冻结可继续作为排除表，但不提供新的独立性。

结论：**尚未找到可直接声称“未见确认”的现成80题冻结集**。数据源中仍可构建候选池，但必须在算法/材料/评价器冻结后，按QID、规范化Anchor、支持文档标题、支持事实三元组和问题近重复联合排除，再一次性封存。当前只完成就绪性审计，未抽样、未查看确认结果。

已有文件证据：固定Manifest `runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json`；DEV48 `runs/20261130_dccer_reader_acceptance_mechanism/2wiki_reader_acceptance_dev_manifest.json`；Independent300 `runs/20261129_000331_dccer_target_discovery_vs_realization/independent300_manifest.json`。支持事实级隔离尚未对新80题完成，故状态为NOT_READY。
