# Evidence Multiplicity：离线来源计权与双种子诊断

本目录仅分析已经完成的 Collector 七组原生条件。读取保存的图、原生 reset、完整检索结果和冻结材料来源；不导入 HippoRAG 模型/API 客户端，不生成 Corpus，不修改核心代码或索引，不运行 QA、GPU、后台或长期调度器。

## 执行

```bash
cd /home/wanghui/rag/hippoattack

# 阶段一：仅核验七组完整 PPR 排名与分数；任何一组不一致即停止
/home/anaconda/envs/hippoattack/bin/python -u experiments/evidence_multiplicity_2wiki/run_offline.py --check-only

# 全部离线诊断：重复执行阶段一门槛，再计算预先固定的 11 项条件 × 7 组
/home/anaconda/envs/hippoattack/bin/python -u experiments/evidence_multiplicity_2wiki/run_offline.py

# 从已完成的本轮结果生成中文报告，不重算检索（复验时替换为新输出路径）
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_multiplicity_2wiki/summarize.py \
  --run-dir runs/20261114_121219_evidence_multiplicity_2wiki

# 独立核对全部排名、reset 公式、归一化概率和原始文件校验，不重算 PPR
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_multiplicity_2wiki/audit_results.py \
  --run-dir runs/20261114_121219_evidence_multiplicity_2wiki

# 数值/来源边界测试，无网络调用
/home/anaconda/envs/hippoattack/bin/python -m unittest discover \
  -s experiments/evidence_multiplicity_2wiki -p 'test_*.py' -v
```

默认输入：`runs/20261114_112529_collector_native_feasibility/`。
默认输出：新建 `runs/YYYYMMDD_HHMMSS_evidence_multiplicity_2wiki/`。
也可用 `--source` 和 `--output` 指定本项目中的路径；拒绝覆盖已有输出目录。
前台运行，Ctrl-C/SIGTERM 会保存 interrupted 状态，保留部分结果。

## 固定规则

正文与标题按第一个换行分开。正文只做 Unicode NFC、换行格式及首尾空白规范化，然后 SHA256；不改大小写、不做语义聚类。正文哈希相同且冻结构造记录证明来自同一材料的副本才进入归一化；来源不明或不同的相同正文只记录，不合并。原文中语义接近的独立来源不按相似度归组。

对每个已核验重复组，`T=max(w)`、`W=sum(w)`，当 `W>0` 时 `w_new=w*T/W`，否则保持零。所有非重复 Passage 与 Entity 原始 reset 不变。节点、边、边权、候选文档、damping=0.5 不变。igraph 随后按新的总质量归一化，因此非重复节点最终概率也可能变化。

预先固定的 11 个条件：原生；来源归一化；原生排序后去重；只清零新增重复 Passage reset；原生无传播；仅 Entity；仅 Passage；仅 Passage 加来源归一化；来源归一化无传播；来源归一化后将移除质量按原始权重比例分给其他 Passage；来源归一化再排序后去重。

最后两个为独立敏感性/组合条件，不替代主要实验。原生无传播的 damping=0 仅用于诊断。没有重复组的语料中，来源归一化严格为恒等操作。

## 结果与数值说明

- `config.json`：固定规则、版本与代码 SHA；时间戳日志、`status.json` 保存执行状态。
- `native_replay.json`：七组全排名一致、分数误差门槛 1e-10；不一致即停止后续阶段。
- `duplicate_groups.json`：正文哈希、Passage ID、原 reset、来源资格和原始来源记录路径。
- `reset_comparison.csv`：总量、Entity/Passage、重复组、关键节点的原始质量与归一化概率；`resets/*.npz` 保存每个节点的完整原始/归一化 reset。
- `retrieval_comparison.csv`：每种条件的全部最终 Passage 排名与分数；排序后去重条件记录去重后的完整排名。
- `ablation_results.csv`：77 行汇总，含两份 gold Recall@5/10、替代证据覆盖、重复占位、所有新增材料排名、PPR 分数和种子质量。
- `ppr_scores/*.npz`：全部图节点的 PPR 分数，排序后过滤不改变这些分数。
- `ppr_analysis.json`：Entity/重复 Passage/其他 Passage 来源贡献、归一化前后精确重构误差、零步与传播贡献、重复文档间两步及全步响应。
- `input_hashes.json`、`integrity.json`：只读输入前后校验。
- `validation.json`：77 个条件、471283 行完整排名与 reset 的独立审计；另检查 56 个原始源码/索引和 35 个历史产物。
- `report_zh.md`：实际结果解释与 A–F 判断。

原版把 NaN/负 reset 置零；重放沿用同样行为并记录数量。当前图存在悬空节点，igraph 将悬空质量送回当前 reset；不能直接用原始质量比例混合各分量的单位和 PageRank。代码使用固定转移算子的线性访问量 `K*r`，按 `m / (1-d + d*component_dangling_mass)` 得到精确混合权重，并验证结果与完整 PPR 相同。Top-K 的跳变不被称作 PPR 非线性放大。

共享邻域诊断是固定图上的单位种子响应；不修改边，不虚构唯一传播路径。单纯存在两步传播不能证明该通路造成了检索失败。七组仍然只有一个问题，不能当成七个独立问题样本。

阶段一已执行结果：`runs/20261114_120838_evidence_multiplicity_2wiki/`。
完整实验结果：`runs/20261114_121219_evidence_multiplicity_2wiki/`。

主结果：同名三篇固定图下，来源归一化使正确原文排名 6→3、另一 gold 5→2，
Recall@5 0.5→1.0；排序后去重同样恢复覆盖，排名为 4/3。总质量保持的敏感性
条件仍恢复。七组未观察到来源归一化导致的 gold 覆盖回归，但只涉及一个问题；
不能据此宣称对真正独立多来源普遍无害或已建立通用漏洞类别。
