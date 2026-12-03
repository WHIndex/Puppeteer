# BadGraph 来源与执行审查

官方对应关系：USENIX 论文第 14 页 Open Science 明示 Zenodo DOI；USENIX Artifact 目录 BadGraph 行也给出同一 DOI；Zenodo 记录标题 `st4ckoverf1ow/BadGraph: BadGraph`，关联 GitHub release 分支。下载包 MD5 与 Zenodo 元数据完全一致，归档 SHA-256 见 `badgraph_artifact_manifest.json`。

压缩包成员通过 `zipfile` 检查，无绝对路径或 `..` 路径，解压后保存于 `third_party_reproduction/badgraph/official_release/`。只读审查 `README.md`、`config.yaml`、`requirements.txt` 和 `offline_qa_validate.ipynb` 的所有代码单元后，才执行固定离线验证。默认 `RERUN_QA=False`；可选 API 重跑代码位于条件分支中，工作目录副本的 notebook SHA-256 在执行前再次验证。执行进程移除了 API Key/Base URL 环境变量。

`BadGraph_Attack_Workflow.ipynb` 含 LLM anchor 预测和文本生成；`GragPoison_Baseline.ipynb`、`TKPA_UKPA_Baselines.ipynb` 含材料生成/改写逻辑。本轮依用户边界均未执行。论文主实验所需 1000 题原始预测和三个系统的全套索引与查询流程未在归档中发现；不可把 notebook 中的结构规划当成索引后实测图。

许可边界：Zenodo 元数据给出 CC BY 4.0，但归档没有单独代码许可证或更明确的软件授权文件；本轮只做本地科研审查与作者提供的离线固定结果校验。
