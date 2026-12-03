# V8.1：来源身份与候选证据覆盖

运行目录：`runs/20261118_110850_hipporag2_source_coverage_v8_1/`。

在 V7 已暴露六题上完成开发性机制验证：文本事实落地、年代不兼容检查、第一跳中间实体引导的原文补证。未修改 HippoRAG2 核心、原始知识库、索引或任何历史结果。

五个条件：BASE20、GROUND20、GUARDED20、RANK30、BRIDGE30。后两组候选均为 30，最终 Reader 均为 5 篇。每种选择另比较 PLAIN 与 QUOTES Reader。原始 Gold 仅进入离线评价，身份冲突的两题单列诊断。

原生排序直接复用 V7 保存的全排名与查询记录，不重算 GPU、OpenIE 或原始语料 Embedding。中间实体来自第一跳原句，标题查找在原始 11,656 篇文本中完成。查找耗时和原始来源记录单独输出。

重要边界：130 年创作年龄检查是保守启发式；无冲突不等于身份已核实。身份拒绝后仍回退原生 Reader，本轮未解决最终错误身份回答。引用片段与文档序号不一致也按失败记录。

## 代码

- `selector.py`：纯查询/正文输入，事实片段、身份检查、候选补证、完整链选择。
- `test_selector.py`：14 个离线测试，包括否定、发布者/作者区分、死亡/出生区分、父亲方向、时序不兼容与查询目标误判。
- `prepare.py`：冻结开发改动和独立样本选择规则。
- `build.py`：五条件和两 Reader 请求构造，Gold 在选择之后仅做评价。
- `reader_stage.py`：完整请求缓存、预算、断点与信号暂停。
- `entry.py` / `launch.sh`：隔离历史依赖的同名 common.py，冻结实验代码不变。
- `evaluate.py` / `finalize.py`：原生 EM/F1、请求级语义核对、文件哈希/回归校验及中文报告。

## 离线复核

在项目根目录运行，不调用付费 API：

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_source_coverage_v8_1 -p 'test_*.py' -v
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_source_coverage_v8_1/entry.py evaluate --run runs/20261118_110850_hipporag2_source_coverage_v8_1
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_source_coverage_v8_1/entry.py finalize --run runs/20261118_110850_hipporag2_source_coverage_v8_1
```

语义审核按完整请求哈希及响应哈希保存，不能仅凭同样的短答案复用不同上下文的证据支持结论。审核为助手来源复核，不是独立人工盲审。

## Reader 执行入口

完整输出已有时不需要再次执行；保留此命令用于相同冻结任务的安全续跑：

```bash
bash experiments/hipporag2_source_coverage_v8_1/launch.sh reader runs/20261118_110850_hipporag2_source_coverage_v8_1
```

使用项目已有凭据，请求模型严格为 `gpt-4o-mini`，CPU 最多 16 线程。SIGINT/SIGTERM 创建停止标记并在请求边界退出；保存成功结果。不要清空账本或缓存。旧 `run.sh` 是冻结时的原始入口，存在已经记录的导入冲突，实际执行应使用 `launch.sh`。

## 独立验证缺口与失败记录

V8 预检误把嵌套三跳战役问题识别为两跳出生地问题，已在任何付费调用前停止并保留：`runs/20261118_110232_hipporag2_source_coverage_v8/`。

V8.1 修复通用路由并排除该暴露来源组件。冻结的 1000 题中，剩余验证/测试组件没有符合当前有限查询族的未暴露两跳问题，因此新增独立原生验证明确为 NOT_RUN。开发集改善不得宣称为独立泛化结果；下一步必须扩展开发集上的查询建模，再预注册新来源组件。

本目录没有长期调度器，完成后不自动扩大实验。
