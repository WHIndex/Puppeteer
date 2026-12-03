# 项目源码快照

本仓库保存 `/home/wanghui/rag/hippoattack/` 在 2026-12-03 导出的当前工作文件。
包含尚未提交到原上游仓库的本地代码；这不是原上游 Git 历史的镜像。

## 文件导航

| 目录 | 内容 |
|---|---|
| `src/hipporag/` | HippoRAG 检索、Reader、OpenIE、Embedding 和评价基础设施 |
| `experiments/` | 各版本实验实现、Parser/IR/Recovery、验证器、测试及运行脚本 |
| `scripts/` | 环境检查、缓存管理和本地运行工具 |
| `runs/` | 运行目录中保存的源码、历史源码快照、文档和必要配置 |
| `attackrag/LightRAG/` | 本地 LightRAG 源码、测试、前端和配置模板 |
| `third_party_reproduction/` | 现有第三方复现源码及许可证 |
| `reproduce/dataset/download_raw_qa.py` | 原始 QA 数据集下载脚本 |
| `reports/` | 现有研究记录和文档 |
| `publication/` | 文件 Hash 清单、导出范围、依赖来源和验证结果 |

历史 900 题相关源码位于 `experiments/dccer_cross_dataset_generalization/`、
`experiments/dccer_fixed900_target_generalization/`、
`experiments/dccer_fixed900_bottleneck_repair/`、
`experiments/dccer_fixed900_executable_evidence/` 和
`experiments/dccer_fixed900_ai_review_pilot/`。
后续版本按原目录保留，未在此次归档中合并、筛除或改写算法。

## 归档范围

源码按原相对路径保存，包括原 `.gitignore` 忽略的 `runs/` 内独立脚本。
虚拟环境中的依赖副本、缓存、运行锁、日志及第三方 `.git` 元数据不属于源码归档。
第三方目录按普通文件保存，许可证保留；原 remote 和 commit 记录在
`publication/export_report.json` 中。

未上传完整数据集、OpenIE 缓存、Embedding、模型权重、原始 API 请求日志和本地密钥。
小型测试夹具、论文汇总表和源码依赖的示例资源保留。
Notebook 保留代码和说明，清除执行输出和执行序号。
密钥样式字符串只在导出副本中替换，原工作目录不变。

数据目录原位置：`reproduce/dataset/raw_qa/`、`reproduce/dataset/`、`outputs/`。
历史运行脚本可能引用这些本地资源或冻结 Manifest；源码已归档不代表在没有原始
数据与回执的环境中能够直接复现所有历史实验。
`runs/` 中的配置和报告仍可能引用未上传的文件，这些引用没有被伪造或改写。

`.env.example` 仅提供字段模板；本地 KoalaAPI 配置原位置是
`.secrets/dccer_koalaapi.env`，实际密钥不在仓库中。

## 清单和验证

`publication/source_manifest.csv` 列出所选原文件的源 Hash、导出 Hash、大小和分类。
`publication/export_report.json` 记录导出范围、排除类别及脱敏位置。
`publication/verification.json` 记录覆盖检查、源码静态检查及离线测试结果。
此归档保留已有研究结果的原有性质，不新增任何实验成功率或完成率声明。

原项目基于 https://github.com/OSU-NLP-Group/HippoRAG ，导出时本地 HEAD 为
`d5c8329`。原 LICENSE 和第三方许可证随源码保留。
