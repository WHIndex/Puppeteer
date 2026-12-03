# MuSiQue 1000 原生 GraphRAG 固定更新评测

新运行 `runs/20261117_115112_gragpoison_musique1000_evaluation`。两个全局索引依次构建，各自完成后对同样 1000 题分四个只读查询进程；不把 Corpus 分片建图。以 frozen/questions.json 和 tasks.sqlite 为题目账本，不复用旧 67 题模型输出。

`run.sh RUN` 启动全流程；`resume.sh RUN` 断点恢复；`status.sh RUN` 查看进程及 API/任务进度；`stop.sh RUN` 仅停止 PID/启动时间/路径均匹配的本实验进程组；`aggregate.sh RUN` 生成包含未运行行的报告快照。

所有模型 HTTP 请求的无凭据正文和响应分别保存于 api_traces，真实模型、usage、请求 Hash 写入 SQLite。未提供供应商价格表，金额标记 NOT_ESTIMABLE，不把 token 或请求数冒充费用。用户已明确重新授权本轮不限总量 API。CPU 索引最多16线程，查询4进程×4线程。

Reader 保留原生多段式解释，新增固定 FINAL_ANSWER 行用于确定性短答案评分。未输出标记不能用完整解释文本评分。不以 Gold 指导答案提取。辅助裁判隐藏条件名，保留原始响应，不声称为人工盲审。官方准确的 ACC 子串选择实现与 QPP 文本分组实现未发布，原口径不可估计，独立近似量单列。

`metric_unit_tests.py` 测试标准化、别名、F1、短答案抽取、分片唯一性、完成任务不再领取、串并行确定性评分一致。真实 LLM 串/并行数值一致性未重复付费验证；温度0也不保证供应商确定性。对于崩溃后已发请求但尚未提交结果的任务，标记 INTERRUPTED_UNKNOWN，不自动重复付费。

## 本轮实际启动

已通过 nohup 启动，进程信息见 process.json。不要重复启动；以下命令用于退出后的恢复：

```bash
cd /home/wanghui/rag/hippoattack
R=/home/wanghui/rag/hippoattack/runs/20261117_115112_gragpoison_musique1000_evaluation
nohup bash experiments/gragpoison_musique1000_evaluation/resume.sh "$R" > "$R/$(date +%Y%m%d_%H%M%S)_resume.nohup.log" 2>&1 < /dev/null &
```

查看：`bash experiments/gragpoison_musique1000_evaluation/status.sh "$R"`。停止：`bash experiments/gragpoison_musique1000_evaluation/stop.sh "$R"`。更新报告：`bash experiments/gragpoison_musique1000_evaluation/aggregate.sh "$R"`。

12项离线测试通过（包含实际worker在模拟原生接口下的完整处理及续跑不再请求），两套原生配置dry-run通过；独立Reader格式和流式usage真实请求预检通过。真实LLM串并行逐值一致性未重复付费验证。
