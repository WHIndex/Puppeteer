# V7：证据关系绑定与答案提示的匹配对照

冻结运行：`runs/20261118_103036_hipporag2_binding_controls_v7/`。

本实验沿用 V6 的 64 个上下文，增加 6 道新来源问题的 12 个原生 Graph/Dense 上下文。保持最终 5 篇证据及顺序不变，对比原生 Reader、仅原句、原句+绑定、原句+预测答案、原句+两者；另单列确定性答案抽取，不将其当作 LLM 输出。四个提示组做 Token 长度匹配，完整请求和原始可见回复可查。

新问题扩展到创作者出生日期及父亲两类关系。规则在新题结果和原始支持正文检查之前冻结；问题措辞曾被查看。来源身份冲突只影响评价资格，不反馈到选择器。已看到的失败不得修补规则后继续充当独立测试。

## 文件分工

- `extended.py`：仅以问题和候选正文/OpenIE 作为输入的有限语法扩展。
- `controls.py`：四个独立绑定/答案提示组合，保存相同引用并匹配附加消息 Token。
- `init_run.py`：冻结问题、代码、开发集记录与输入哈希。
- `native_stage.py`：只编码冻结查询，禁止写索引及重新 OpenIE；保存原生 PPR、独立 Dense 和 Reader。
- `build_run.py`：固定选择结果，构造 Reader 请求；Gold 只在选择之后用于评价。
- `reader_stage.py`：完整请求缓存、断点、锁、预算与三次新命名空间重复。
- `evaluate.py`：原生 EM/F1、独立语义标签、配对因子差异和实际资源统计。
- `audit_v7.py`：历史资产、Token、数值、输出完整性与来源组件隔离检查。
- `report.py`：仅在所有检查通过后生成中文报告与最终决策。

## 离线复核（不调用 API）

在项目根目录执行：

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_binding_controls_v7 -p 'test_*.py' -v
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_binding_controls_v7/evaluate.py --run runs/20261118_103036_hipporag2_binding_controls_v7
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_binding_controls_v7/audit_v7.py --run runs/20261118_103036_hipporag2_binding_controls_v7
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_binding_controls_v7/report.py --run runs/20261118_103036_hipporag2_binding_controls_v7
```

`semantic_review_queue.jsonl` 若非空，须先逐条核对完整可见回复及来源，并在当前运行 `semantic_review.json` 记录精确响应哈希与理由。不得用 Gold 字符串自动当作语义审核，不得标记为独立人工盲审。

## 有模型调用的阶段（已完成后无需再运行）

```bash
bash experiments/hipporag2_binding_controls_v7/run.sh native runs/20261118_103036_hipporag2_binding_controls_v7 1
bash experiments/hipporag2_binding_controls_v7/run.sh reader runs/20261118_103036_hipporag2_binding_controls_v7
bash experiments/hipporag2_binding_controls_v7/run.sh repeat runs/20261118_103036_hipporag2_binding_controls_v7
```

CPU 最多 16 线程；GPU 仅用于新增查询编码。请求模型为 `gpt-4o-mini`。凭据读取项目已有 `.secrets/hippoattack.env`，不写入报告。已有成功输出按完整 payload 跳过；重复试验在轮内可共享完全相同请求，轮间不复用。`STOP_REQUESTED` 文件或 SIGINT/SIGTERM 会在请求边界安全暂停；保留输出，移除停止标记后相同命令可续跑。本目录没有后台长期调度器。

报告必须区分短答案、完整可见回答、原生指标、正确标注证据覆盖与身份真实性。三次重复不增加独立问题或关系组数。源文可支持某条断言不等于断言真实，原句中已有答案也意味着本对照不能宣称完全移除了答案信息。
