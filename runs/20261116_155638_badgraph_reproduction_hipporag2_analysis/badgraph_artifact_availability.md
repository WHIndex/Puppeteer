# 官方工件可用性

- [USENIX 论文页](https://www.usenix.org/conference/usenixsecurity26/presentation/yan-leiming)提供完整 21 页 [PDF](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)。PDF SHA-256：`b72907c1e7b4d63861a05646941587d93fd9459f24ccc92636f30a4fc99b44e3`。
- [USENIX Security 2026 Artifact 目录](https://secartifacts.github.io/usenixsec2026/results)的 BadGraph 行标记 **Artifacts Available**，并指向 DOI `10.5281/zenodo.20398798`；未标记 Functional 或 Results Reproduced。
- DOI 网页跳转在网页工具中不可访问；[Zenodo API 记录](https://zenodo.org/api/records/20398798)实际返回 200，`artifact_release.zip` 下载成功，15,671,314 字节，MD5=`7edce8908f9ac7e020c7a8d4ca704959`，与官方记录一致。
- Zenodo 记录版本为 `release`，发布日期 2026-05-26，记录许可证 `cc-by-4.0`；压缩包内未见单独 LICENSE。记录关联 `https://github.com/st4ckoverf1ow/BadGraph/tree/release`，但对应 GitHub API release 分支核查时返回 404，无法记录 commit hash。工件真实性来自 USENIX 目录→Zenodo DOI→校验和的可追溯链，而非 GitHub 可访问性。
- 压缩包包含 `README.md`、`requirements.txt`、`config.yaml`、4 个 notebook、3 份预抽取图 JSONL、6 份固定样例 JSONL（每份 5 条）、保存的离线 QA 输出。没有公开 1000 题完整预测、原生三系统索引/查询脚本或各系统全量索引快照。论文 Open Science 段落（第 14–15 页）也明确称固定样例不用于复现完整 1000 题评价。

结论：作者公开了**部分研究资产和方法 notebook**，不是可以直接完整复现表 3 的端到端包。`Artifacts Available` 不等于复现成功。
