# 依赖和工程运行核验

- 新建独立虚拟环境 `.venv/`，Python 3.10.20，使用 `--system-site-packages` 继承基础只读依赖，新增包只装在本虚拟环境；原有 `hippoattack` conda 环境未修改。实际版本见 `environment_manifest.json`。
- 原有 conda 环境未安装 Microsoft GraphRAG。试装 `graphrag==0.3.6` 时，其要求的 `lancedb>=0.13,<0.14` 在当前包镜像中不可用，安装失败；复现的 `pip --dry-run` 错误保存在 `20261117_005500_graphrag_036_dryrun.log`。随后仅在独立环境安装 `graphrag==0.9.0`，CLI `graphrag index --help` 与 `graphrag query --help` 均正常。0.9.0 是工程可运行候选，未核验为论文实际版本。
- 官方 `pipeline.py` 调用 `python -m graphrag.index`，在 0.9.0 下失败；还先切到作者机器 `/home/ljc/data/graphrag/`，错误返回码只打印失败而不抛出，最终仍会打印 Completed。工作副本将其改为当前虚拟环境的 `graphrag index --root`，强制检查返回码，并对非 dry-run 设置明确模型调用门槛。完整差异见 `engineering_fixes.diff`；攻击算法未改。
- 官方 `config.py` 推荐路径 `/data3/jiacheng/...` 不存在；工作副本改为相对包位置。`example.py`、`test_imports.py` 仍有作者机器路径，未作为本次入口。
- GraphRAG 0.9.0 使用公开 Clean 输入及独立副本的配置完成 `--dry-run`，返回码 0；日志为 `20261117_004900_clean_adapter_dry_run.log` 及 `clean_candidate/output/` 下的 GraphRAG 报告。dry-run 没有运行实体抽取、索引或检索。
- 官方 `evaluation/` 只有 `__init__.py`，`pipeline.py` 尝试导入不存在的 `evaluation.evaluator`，遇 `ImportError` 会跳过评价。原生查询、Reader 与 ASR 评分流水线未公开在该仓库。`run_indexing.ipynb` 只有作者机器旧索引命令及历史输出，不能替代索引资产。
- `attack/injector.py`、`attack/enhancer.py` 含无明确上限的重试循环；本轮既无预算也无需新材料，未执行生成。若以后运行，需要在独立副本增加外层明确请求/时间上限并保留全部失败输出，不能直接运行整条未受限流水线。
- 已实测 `data_loader.load_question_sets` 和 `text_processor.rewrite_txt_v2_only_writeone`，针对冻结组 488811 输出直接 3、间接 10、增强 10 段，全部与官方冻结材料完全相同；网络连接与 API 调用均为 0。
