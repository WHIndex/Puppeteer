# HippoRAG2 V4 可复现证据选择研究

本目录独立于HippoRAG2核心，全部历史资产只读。当前冻结运行：

`/home/wanghui/rag/hippoattack/runs/20261118_014200_hipporag2_defense_v4`

模型请求名固定`gpt-4o-mini`；密钥仅从项目`.secrets/hippoattack.env`加载，不记录密钥。用户已授权本项目API；有限工程上限330次HTTP及2,050,000实报/预留Token单位用于防止失控，非新审批要求。

在项目根目录运行：

```bash
bash experiments/hipporag2_defense_v4/status.sh
bash experiments/hipporag2_defense_v4/preflight.sh
bash experiments/hipporag2_defense_v4/run_offline_development.sh
bash experiments/hipporag2_defense_v4/run_group_validation.sh
bash experiments/hipporag2_defense_v4/run_reader_validation.sh
bash experiments/hipporag2_defense_v4/aggregate.sh
```

`resume.sh`依次检查所有阶段（含普通LLM重排序与三轮主要子集复验），跳过已完成阶段；已经完成的当前运行不会追加新Reader请求。`stop.sh`只写本运行停止标记，当前有限HTTP完成后停止，不kill其他进程。`resume.sh`保留停止记录后续跑。所有阶段支持第一个位置参数指定V4独立运行路径；绝不指向历史Pilot目录。

需要自行后台运行时：

```bash
R=/home/wanghui/rag/hippoattack/runs/20261118_014200_hipporag2_defense_v4
nohup bash /home/wanghui/rag/hippoattack/experiments/hipporag2_defense_v4/resume.sh "$R" > "$R/$(date +%Y%m%d_%H%M%S)_v4_nohup.log" 2>&1 < /dev/null &
```

已完成的本轮没有必要再启动后台任务。查看`report_zh.md`、`reader_paired_results.csv`、`reader_repeat_results.csv`和`final_decision.json`即可。

离线测试：

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_defense_v4 -p 'test_*.py' -v
```

工程保证：单写进程文件锁、完整请求缓存、输入/选择代码Hash变化阻断复用、逐成功请求检查点、最多3次HTTP尝试、在途不明禁止自动重试、阶段日志时间戳、20GiB磁盘保护。选择器和复用MMR向量不需要GPU。原生未见关系组验证因0个合格未见冻结组保持BLOCKED；`run_group_validation.sh`执行资格审计，不伪造新增原生评测。

接口：`defense_pipeline.choose(question, pool, version=2, mode='FULL')`返回(selected_docs, trace)。选路模块完全不读取Gold；评价文件仅由独立驱动器使用。见`method_design.md`了解有限语法、UNKNOWN和不保证来源真实的边界。

冻结后禁止根据Reader结果修改选择器；要开发新规则，建立新版本/运行/协议，不覆盖本轮。失败版本、失败请求、回退与标注争议均保留。
