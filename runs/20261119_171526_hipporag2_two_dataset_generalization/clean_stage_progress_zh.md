# 双数据集 Clean 原生阶段进度（2026-11-19 18:14 CST 快照）

## 已核验

- MuSiQue 与 2Wiki 开发池各有 2 道题，Graph/PPR 和独立 Dense 均完成 2/2；合计 8 个原生检索与 Reader 实例。两数据集每题的 Gold 支持文档都完整进入 Top-5。每数据集各有一道题 Reader 的短答案 EM=0，因此不把开发池技术通过解释为答案全对。
- 开发池的两份索引分别包含 MuSiQue 40 篇、2Wiki 20 篇；两套原生图已经建立。此前一次收据写入错误已修复，重跑由已保存的 OpenIE/向量缓存完成，没有重复付费抽取。这些失败日志仍保留。
- MuSiQue Clean 原生索引在 GPU0 上处理固定的 14,939 篇语料；2Wiki 在 GPU1 上处理 5,003 篇。两份索引各自独立。GPU1 同时有其他用户任务，因此启动前检查至少 35 GiB 可用显存，PyTorch 单进程配额限制为 24 GiB。
- 两个用户级 systemd 服务均为 `active`，实际 Python 索引进程存在。当前同时有 32 个 OpenIE HTTP 请求在途。累计账本 269 次尝试：211 次成功、26 次 504、32 次在途；成功请求的精确响应都已落盘。当前已提交的历史 OpenIE 文档为 MuSiQue 8,609、2Wiki 851。新批次 OpenIE 尚未整体合并，所以这两个数字**不是**当前索引完成百分比。
- 项目盘剩余约 21.27 GiB；已运行的 Clean 任务暂未触及磁盘阈值。后续六条件复制索引的磁盘需求需要单独审核。

## 当前边界

正式每数据集 300 道目标 QA 尚未冻结。必须等待两套原生 Clean Graph/Reader 预基线完成，再按预注册 Clean 正确性及保守来源组件规则选样；组件的真正关系身份还需审查。六个更新条件、正式 Graph/Dense 配对损害、ASR 与跨数据集泛化结论均未执行，不能从本快照推断。

离线阶段的 `validation.json` 与 `report_zh.md` 是启动 Clean 前的冻结审计快照，其中 `api_calls=0` 只指离线阶段，不代表本页所述的当前付费 Clean 执行。

## 实时查看

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_two_dataset_generalization/monitor_clean.py runs/20261119_171526_hipporag2_two_dataset_generalization
systemctl --user status hippoattack-musique-clean-20261119.service
systemctl --user status hippoattack-2wiki-clean-20261119.service
tail -f runs/20261119_171526_hipporag2_two_dataset_generalization/20261119_180901_musique_clean_pipeline_systemd.log
tail -f runs/20261119_171526_hipporag2_two_dataset_generalization/20261119_180900_2wiki_clean_pipeline_systemd.log
```

原始 HTTP 请求和响应保存在 `clean_api_traces/`，状态与去重账本为 `clean_api.sqlite`；两者都不保存真实 API Key。需要安全暂停时使用项目脚本 `experiments/hipporag2_two_dataset_generalization/stop_clean.sh`，它会对两路任务发出安全停止请求。
