# 作者工件的 HippoRAG2 支持状态

- `BadGraph_Attack_Workflow.ipynb` Cell 1:63–75 明列 `SUPPORTED_SYSTEMS = {"graphrag", "lightrag", "fastgraphrag"}`，`normalize_system` 对其他系统抛 `ValueError`。该 Notebook 不包含 `hipporag` 字符串、OpenIE/Recognition、HippoRAG2 图或 PPR 接口。`confirmed_from_official_source`。
- Cell 1:71–72 `uses_bridge_component` 只对 `graphrag` 为真；Cell 7:42–60 `plan_for_anchor` 对另两套系统只保留 Trap 预算。系统分支是结构计划分支，并不代表三个原生检索器实现已经发布。`confirmed_from_official_source`。
- [论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf) Table 1 将 HippoRAG2 列为 Probability Flow Retrieval 相关工作；作者实际实验系统为 MS-GraphRAG、LightRAG、FastGraphRAG，论文不报告 HippoRAG2 原生效果。`confirmed_from_official_source`。
- `zenodo_metadata.json` 的 `related_identifiers`/`codeRepository` 关联 `https://github.com/st4ckoverf1ow/BadGraph`，所以**不能说只有 Zenodo、完全没有作者关联 GitHub**。2026-11-16 只读 `git ls-remote` 验证该仓库 HEAD 为 `075cd81d…`、当前仅有 `master` 分支；元数据指向的 `release` 分支目前不存在。未重新克隆仓库，故本轮代码依据仍是已校验的 Zenodo 发布归档。其他同名 BadGraph 项目不得混用。
- 官方工件无 HippoRAG2 原生索引、专用攻击适配、Reader 或攻击效果记录：`not_implemented` / `not_tested`；这与“理论上 PPR 可受结构影响”是不同层级。
