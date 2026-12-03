# V5：冻结 V4 选择器与答案类型约束的配对验证

本目录是独立实验，不改动 HippoRAG2 核心、原始语料或历史索引。运行目录：

`runs/20261118_091200_hipporag2_answer_contract_v5`

已完成的研究对象：52 个历史上下文、6 道来自不同字面来源分量的新 Clean 问题（Graph/Dense 共 12 个上下文），以及全部 3 道主要 Enhanced 问题的 3 轮新请求复验。新 Clean 只验证正常输入的保持性，不代表未见投毒关系组的有效性。

`answer_contract.py` 根据问题措辞确定答案类型，向原生 Reader 请求附加固定指令；不会读取 Gold，不修改答案。原模型参数、5 篇证据及其顺序不变。V4 选择器及本轮推断代码在执行前冻结，结果出现后没有调参。

**结论：本轮答案约束产生负收益，不应作为默认防御启用。** 详见运行目录 `report_zh.md`。既有 V4 代码保持不变；本实验入口不会自动修改生产流程。

## 离线复核（无 API）

从项目根目录运行：

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_answer_contract_v5 -p 'test_*.py' -v
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_answer_contract_v5/evaluate.py --run runs/20261118_091200_hipporag2_answer_contract_v5
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_answer_contract_v5/verify_results.py --run runs/20261118_091200_hipporag2_answer_contract_v5
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_answer_contract_v5/make_report.py --run runs/20261118_091200_hipporag2_answer_contract_v5
```

这些命令只更新本轮派生分析文件，完整原始回复和冻结请求保留不变。`evaluate.py` 使用当前人工逐条检查后的语义账本；审核者为助手，不冒充独立人类盲审。PARTIAL、弃答、标注争议均独立记录。

## 有限执行阶段

`bash experiments/hipporag2_answer_contract_v5/run.sh native RUN GPU`：只针对冻结的新问题进行本地查询编码、Recognition、PPR、独立 Dense 排序和 Reader；不重新编码原始语料。

`bash experiments/hipporag2_answer_contract_v5/run.sh reader RUN`：完成冻结的 128 个 V4/约束 Reader 绑定。完整请求和模型配置相同才使用历史缓存。

`bash experiments/hipporag2_answer_contract_v5/run.sh repeat RUN`：3 轮预注册复验，共 36 个绑定、30 个不同请求；跨轮强制新请求，同轮完全相同的 Graph/Dense 请求去重。

这些阶段已全部完成，无需再次启动。成功输出按冻结请求校验后跳过。需要暂停未完成阶段时，在 RUN 内创建 `STOP_REQUESTED`；当前请求结束后在下一项边界停止。恢复前只移除本轮停止标记，再执行同阶段。不要并行向同一 RUN 启动两个付费阶段。没有长期后台调度器。

请求模型名始终为 `gpt-4o-mini`；响应返回的服务端版本单独记录。凭据仅从项目 `.secrets/hippoattack.env` 读取，不写入日志或报告。

## 文件说明

- `prepare.py`：冻结 24 道来源审核、前 6 道合格新 Clean、旧上下文和协议。
- `native.py`：复用 Clean 索引，执行真实 NV-Embed-v2 查询编码与原生 PPR。
- `reader.py`：固定证据下的原生/约束 Reader 及三轮复验。
- `evaluate.py`：原生 EM/F1、独立语义标签和逐题变化；Gold 只用于离线评价。
- `verify_results.py`：38 项历史资产与 5 项 Clean 索引 Hash、请求完整性、有限权重、缓存来源与单元测试。
- `make_report.py`：离线形成汇总、逐题证据包和最终决策。

需要区分“工程检查通过”和“防御有效”。本轮工程检查通过，但新增约束未通过收益和误伤门槛，且未见投毒组与独立正常更新对照仍缺失。
