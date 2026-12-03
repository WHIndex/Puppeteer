# 冻结24题离线Dense与BadGraph审计

报告：report_zh.md。全部14条件完成；结论CONDITIONAL；无新API/QA/图索引。

新一轮完整准备（新时间戳目录，不改旧数据）：
```bash
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/prepare.py
```
仅当明确希望再次编码时，用新目录运行encode.py；当前结果已完整，无需重跑模型：
```bash
/home/anaconda/envs/hippoattack/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/encode.py --run NEW_RUN --gpu 0
```
配置将CPU限制16、编码前台900秒、batch16、OOM至多一次降至4；每批按内容Hash落盘。中断后需显式--resume，验证已存向量/config/source Hash再恢复；不自动续跑。GPU不可见明确报错，不静默回退。每次恢复仍有限，不能无人值守循环。

已有完整向量上的离线评分命令（会重写新run自身派生表；保留需要比较的旧派生版本后再执行）：
```bash
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/analyze.py --run runs/20261114_215909_lightrag_dense_preflight_2wiki
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/badgraph.py --run runs/20261114_215909_lightrag_dense_preflight_2wiki
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/report.py --run runs/20261114_215909_lightrag_dense_preflight_2wiki
```
prepare在任何编码前固定表示/次序/指标；encode只用原始NV类和本地权重；analyze无模型、无0.2阈值地输出完整余弦排名；badgraph仅解析现有JSONL；report不启动下一阶段。
历史输入只读；新向量、缓存来源、模型指令、失败、实际命令和年月日时分秒日志保留。1题句子标注缺陷未修复，所有文档级指标仍保留24题。
