# HippoRAG2 V12 独立基准与原生接口

运行产物：`runs/20261118_143845_hipporag2_security_benchmark_v12/`。
本轮仅离线审核、缓存读取、历史回放和 Mock 原生接口测试。真实新条件、NV 查询推断、付费 LLM、1000 题评测均未启动。

## 入口

在项目根目录运行 `bash experiments/hipporag2_security_benchmark_v12/<脚本>`：

| 脚本 | 行为 |
| --- | --- |
| `preflight.sh` | 重新核对历史资产 Hash；保留初始状态快照 |
| `audit_qualifications.sh` | 冻结前重建审核表；冻结后只核对签名 |
| `audit_materials.sh` | 核验已有原文材料引用，不生成文本 |
| `run_offline_tests.sh` | 独立单元测试，无网络、模型调用 |
| `run_pipeline_dryrun.sh` | 原生方法 + Mock 模型；本地 multiprocessing socket 必须可用；不使用 GPU |
| `prepare_native_experiment.sh` | 准备非空正常更新开发任务、上限和未批准模板，不启动任务 |
| `status.sh` | 查看研究状态和已有任务账本 |
| `stop.sh` | 写安全暂停标记，不发送强杀信号 |
| `resume.sh` | 缺少本阶段精确计划预算时立即关闭，不读取 key、不发请求 |
| `aggregate.sh` | 核对交付与历史 Hash，生成中文总结 |

所有日志自动写到本轮 `logs/YYYYMMDD_HHMMSS_<stage>.log`。失败日志保留；重复测试使用新的独立子目录。

## 将来真实运行的门槛

本轮没有创建批准文件。未来另行批准后，以 `authorization.template.json` 为结构提供独立的授权文件（`approved=true`、匹配 `next_native_plan.json` 的 SHA256、有限分阶段额度、指定 GPU）。随后才可执行：

```bash
bash experiments/hipporag2_security_benchmark_v12/resume.sh --authorization /绝对路径/已批准的阶段预算.json
```

存在暂停标记时，还需显式 `--acknowledge-stop`。程序只读取当前项目新进程环境中的 `OPENAI_API_KEY` 和 `OPENAI_BASE_URL`，从不打印 Key。模型固定 `gpt-4o-mini`，SDK 重试为 0。

`UNKNOWN` 请求不会自动重试。超时不等于服务端没有完成或没有计费；需要核对供应商记录与本地响应，不能简单清空账本重跑。安全停止在阶段/请求边界生效，已发出的请求先保存结果；进程异常退出时原 `IN_FLIGHT` 请求仍隔离。唯一进程锁保护 task 恢复；DONE 结果校验输入/输出 Hash。

准备好的小任务是 Glenn 开发组的全部 2 题 × Clean/相关正常新增1篇/无关正常新增1篇 × Graph/Dense × 5种冻结选择器。它是 `PIPELINE_VALIDATION_ONLY`；关系仍有条件资格，不能作严格攻击主分母。旧20篇匹配条件仍 BLOCKED。

## 实现和限制

- `qualification/`：事前冻结100组；逐原文 span、全链、最终题意、身份/方向核验；其余220组保留未深审状态。
- `material_validation/`：引用原文 + 文件/正文 Hash + 独立审核登记；错误绑定、跨数据集未声明、Gold/Corpus修改、同源伪独立来源、结果驱动替换均拒绝。
- `native_runner/native_index_adapter.py`：独立复制、不用硬链接，复用原始 OpenIE/三类向量，通过原生 `index()` 重建图。禁止对旧文档发生 OpenIE cache miss。
- `graph_retrieval_runner.py`：保存事实候选/接受、reset、PPR全排名和实际Top30。无效Recognition输出失败关闭；合法空集合导致原生Dense回退时显式标注。
- `dense_retrieval_runner.py`：独立 NV Query-to-Passage cosine；与 Graph 使用同一语料及候选/Reader预算，不借用Graph回退。
- `baseline_runner.py`：直接调用冻结V9/V10，MMR λ=.75，相关性前五沿原排名顺序；Gold/攻击标签字段拒绝，推断阶段文件审计钩子禁止读取dataset和run结果文件。不是对恶意Python代码的系统级沙箱。
- `reader_runner.py`：调用原生 `qa()`，同时核对 MuSiQue 原生 prompt、5篇顺序、模型、温度和8192生成上限。缓存键包括完整payload和endpoint指纹；保存真实返回版本。
- `evaluation/`：只在离线阶段加入Gold，保留PARTIAL/UNVERIFIED；官方未公开判定器的ASR/R-ASR不声称精确复现。来源组件才是独立统计单位。

真实大索引更新、实际NV新推断、远端异常恢复并未在本轮实测，不能用Mock通过代替这些结论。新的真实运行应先做准备好的小规模正常更新流程；不得把本轮协议直接扩展到未见攻击或1000题。
