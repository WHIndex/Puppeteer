# 离线资源审计与冻结集

主报告：[report_zh.md](report_zh.md)。判断：CONDITIONAL，仅针对准备可行性。

重新执行全部离线阶段（自动创建新时间戳目录）：
```bash
cd /home/wanghui/rag/hippoattack
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_realistic_scale_feasibility/audit.py
```
独立单问题入口骨架预检（自动选冻结首题；可用--qid指定冻结ID）：
```bash
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_realistic_scale_feasibility/native.py --audit-dir runs/20261114_213026_lightrag_realistic_scale_feasibility --corpus B_oracle_100 --mode local --output runs/NEW_TIMESTAMP_native_plan/plan.json
```
`NEW_TIMESTAMP`替换为年月日时分秒。输出文件必须不存在；若置于当前审计目录内，只允许放入新建entry_checks子目录。
本入口只生成预检计划，--execute会明确拒绝；真实有预算native编排留待下一阶段接线，绝无Dense回退。

文件职责：resources.py环境/存储/缓存；dataset.py曝光/冻结/分块/Gold/子集；costs.py历史调用拆解与估算；protocol.py预注册；adapter_check.py实际包装器正负对照；audit.py统筹、校验、报告；native.py独立预检骨架。
所有旧文件只读，新日志位于本目录且以年月日时分秒开头。无需nohup，不启动后台队列。
主检索结果not_run；缺失的排名not_measured；主Top5无法给出的最终Recall@10/20为not_available。
