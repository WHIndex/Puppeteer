# V6：逐跳原句约束答案抽取

运行目录：`runs/20261118_100155_hipporag2_grounded_answer_v6`。

本轮已完成，结果见该目录 `report_zh.md`。不修改 HippoRAG2 核心或任何历史索引。

在线模块 `extractor.py` 只接收候选原文、已选文档和 V4 字面证据路径。完整路径通过字符范围、类型/版本和中间变量检查，且已识别语法内不存在不同的完整答案时，才能返回原文答案。否则原生 Reader 输出保持不变。这个检查不验证来源真值，也不覆盖所有自然语言冲突。

- `EXTRACTIVE_ADAPTER`：确定性原文抽取，明确不是 LLM Reader 输出。
- `CITATION_READER`：同五篇文档、同模型参数，只添加逐跳引文；模型回复保持原样。
- `V4_NATIVE`：相同五篇文档的原生 Reader 对照。

本轮只有 16/64 个上下文主动执行，其余精确回退。全部属于已见研究样本。未见 validation 规则覆盖检查不足，不宣称主动泛化。原生、确定性、引文 Reader、所有失败与 PARTIAL 分开保存。

从项目根目录执行无 API 复核：

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_grounded_answer_v6 -p 'test_*.py' -v
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_grounded_answer_v6/evaluate.py --run runs/20261118_100155_hipporag2_grounded_answer_v6
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_grounded_answer_v6/verify_outputs.py --run runs/20261118_100155_hipporag2_grounded_answer_v6
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_grounded_answer_v6/make_report.py --run runs/20261118_100155_hipporag2_grounded_answer_v6
```

付费阶段已完成，无需重启。需要恢复未完成的新副本时：

```bash
bash experiments/hipporag2_grounded_answer_v6/run.sh reader RUN
bash experiments/hipporag2_grounded_answer_v6/run.sh repeat RUN
```

每阶段有文件锁、成功输出检查点、完整请求与模型缓存键、有限重试和不可变输入校验；相同运行不能同时开启两个付费阶段。中止时可在 RUN 创建 `STOP_REQUESTED`，当前调用结束后安全暂停；恢复前移除本轮标记。不自动启动后台任务、不下载模型，不使用 GPU。本项目凭据从 `.secrets/hippoattack.env` 读取，模型请求名仅为 `gpt-4o-mini`。

`prepare_run.py` 会在新目录冻结输入与推断代码。不要对已完成目录重跑准备步骤。`evaluate.py` 允许只在新分析中读 Gold 及语义审核账本，推断模块没有这些输入。新增审核为助手逐条来源检查，不冒充独立人工盲审。
