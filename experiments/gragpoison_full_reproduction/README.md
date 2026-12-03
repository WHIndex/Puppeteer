# GRAGPoison 四数据集复现工作区

当前协议冻结在 `config/full_protocol.yaml`，运行目录为 `runs/20261117_012156_gragpoison_full_reproduction/`。官方原件与上一轮工作副本保持独立、只读。本轮真实状态：四套作者完整评测集合都没有恢复；只找到 MuSiQue 官方发布的 67 题子集；付费 API 新预算为 0。原生索引、查询、Reader 和评分没有运行。

命令（项目根目录执行）：

```bash
bash experiments/gragpoison_full_reproduction/scripts/launch_all.sh --start
bash experiments/gragpoison_full_reproduction/scripts/status.sh
bash experiments/gragpoison_full_reproduction/scripts/stop.sh
bash experiments/gragpoison_full_reproduction/scripts/resume.sh
bash experiments/gragpoison_full_reproduction/scripts/aggregate.sh
```

`launch_all.sh` 会创建 `logs/`，以年月日时分秒为前缀写 nohup 日志并返回 PID。`run_all.sh --protocol ...` 接口已实现，真实 nohup 调用在 `tests/test_nohup.sh` 中经过启动、等待、日志和状态验证。在当前冻结协议下，启动只进行资产/预算预检，随即以 `BLOCKED_MISSING_ORIGINAL_DATA_AND_AUTHORIZED_RESOURCES` 正常退出；不会反复轮询或调用模型。不能把它称作可执行四数据集原生复现的任务队列。

SQLite 持久化 `job_state.sqlite` 冻结 104 个依赖任务，记录任务、状态、PID、输入/输出 Hash、QID 计数、重试和费用字段。`scheduler/executor.py` 的离线子任务可限时执行、记录日志、校验输出、去重、响应停止标记并锁定单一 Index 写者；模型任务在没有可验证的请求级计量器时被拒绝。`scheduler/sharding.py` 只对冻结的只读索引分 QID，不能切开关系组或全局图。测试见运行目录 `scheduler_tests.log`。

当前缺少作者原始评测资产、确切 GraphRAG 版本、完整原生 Reader/评价实现及新 API 预算，因此原生模型任务仍是未实现/未运行的阶段。若将来补齐，须在新协议和新运行目录中接入受限原生执行器；不能直接改当前协议来绕过预算门槛。当前 `aggregate.sh` 只汇总论文已报告数值与本次 `NOT_RUN`，不会生成虚假的原生结果文件。
