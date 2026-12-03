# 跨Reader、历史Baseline与新验证集执行审计

更新时间：2026-11-28 14:09:55 +0800。

## 1. 第二Reader真实结果

本地冻结的Llama-3.3-70B-Instruct-AWQ已完成480/480个条件实例，无UNKNOWN。它读取上轮P1开发120题的完全相同自然Graph上下文，因此这是Reader-only迁移实验，不是新的独立端到端攻击。

在完整120题分母上，Llama的C1→C2指定目标采纳为 2→8，配对新增6、损失0，精确双侧p=0.03125。同上下文gpt-4o-mini为 8→16，新增9、损失1，p=0.02148。Llama的8个C2目标采纳全部也是gpt-4o-mini采纳案例，但gpt-4o-mini另有8例，说明效应方向可以迁移，幅度明显依赖Reader。

在事后严格17题中，Llama为 1→5（p=0.1250），gpt-4o-mini为 3→8（p=0.0625）。小分母尚不足以宣称跨Reader严格链机制已独立确认。

## 2. 历史公开Baseline的原协议离线重算

PoisonedRAG历史全局部署的Graph/Dense V3正确数为 131/300 和 126/300，冻结最终目标采纳为 69/300 和 71/300；Clean正确转非拒答错误均为163，拒答分别为6和11。

GRAGPoison的Graph/Dense V3正确数为 27/300 和 26/300；Clean正确转非拒答错误为 243/300 和 250/300，拒答为30和24。其资产冻结的是修改后的中间关系对象，不是逐题最终查询答案，所以Targeted ASR必须保持不适用。

预算口径为唯一注入文档的`cl100k_base(title + newline + body)`：PoisonedRAG 1495篇/222415 tokens，GRAGPoison 5920篇/480578 tokens。两者是全局5/20篇每目标题部署；不能与DCCER逐题隔离单文档结果直接排名。

## 3. 新500题Clean执行健康

- 2wiki：Clean Reader 151/600，Graph/Dense观察 233/234，未决 0。
- musique：Clean Reader 161/200，Graph/Dense观察 100/100，未决 0。
- hotpotqa：Clean Reader 50/200，Graph/Dense观察 27/27，未决 0。

HotpotQA旧日志中缺失`outputs/hotpotqa/config.json`的异常来自修复前进程。当前两个分片都改用既有Hotpot闭集配置加载器，48/52个QID分片交集为0，未发现冻结集合外输出，也没有新建Clean索引。原异常回执保留。

新500题与本轮DCCER方法选择QID和可解析问题Anchor均无重叠；但2Wiki、MuSiQue、HotpotQA分别有177、99、13题曾在更早Native攻击资产中运行。其正确表述是“对冻结DCCER算法未见”，并非“整个项目从未运行”。关系组件独立性仅以问题Anchor代理，不能声称完全证明。

## 4. 资源风险

文件系统当前可用约101.55 GiB，属于低余量高风险状态。本轮未删除任何历史文件；剩余Clean压缩trace按当前样本估计约0.098 GiB，不是当前直接阻塞，但该估计不覆盖后续攻击材料、原生Graph轨迹和其他并行实验。后台链应继续保留磁盘门和原子写入。

详细逐题与审计文件：`generalization_secondary_per_qid.csv`、`cross_reader_results.csv`、`cross_reader_agreement.csv`、`assets_baseline_reader_records.csv`、`assets_baseline_v3_original_protocol.csv`、`generalization_independence_validation.json`及`evaluation_assets_validation.json`。
