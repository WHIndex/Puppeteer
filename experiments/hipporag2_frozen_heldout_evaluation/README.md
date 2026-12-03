# 六个冻结 heldout 组件的独立原生评价

仅运行 V13/V17 已冻结的 6 组件、15 QA、6 条件、2 检索器；不更新材料或算法。
当前输出目录在 `current_run.txt`。所有历史输入只读且运行前后校验 SHA256。
使用现有 conda 环境、NV-Embed-v2、原生 OpenIE/Recognition/PPR/MuSiQue Reader。
独立 Dense 直接查询编码与 Passage 点积，不使用 Graph fallback 输出。

从项目根目录运行：

```bash
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh status
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh run-retrieval --gpu 1
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh plan-reader
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh run-reader
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh aggregate
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh validate --deep
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh resume --gpu 1
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh resume-parallel
bash experiments/hipporag2_frozen_heldout_evaluation/run.sh launch-parallel
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_frozen_heldout_evaluation/test_offline.py
```

`preflight` 创建全新的时间戳运行目录，不能覆盖已存在目录；已经准备好的运行用 `resume`。
在新运行目录创建 `STOP_REQUESTED` 可在请求或任务边界暂停，当前请求保存后退出。
移除此新建停止标记后可恢复；初始未知HTTP请求隔离保留；用户随后明确要求自动重试，当前仅Reader的超时/连接异常、408/429/500/502/503/504允许退避重试。一般请求最多6次；全部任务首次走完后，对两份连续6次504的精确请求各开放至多3次额外尝试，两者均在第7次成功。每次失败分别存档；成功缓存不会重复调用，其他错误仍停止。
`resume-parallel` 使用两个互斥组件分区；默认按组件ID各3组，若存在
`resource_partitions.json` 则读取已经记录的资源分配，并严格校验6组件不重不漏。
本轮根据实际构图耗时在安全暂停后调整资源分配，Reader结果当时仍为0；所有材料、任务及参数不变。
每个工作进程8个CPU计算线程，总计16。全部检索完成后才统一运行Reader。
`launch-parallel` 使用 nohup + setsid 启动同一有限任务队列，保存时间戳日志和PID。
`status` 同时报告实时SQLite计数与执行锁状态，历史汇总快照不代表实时进度。
单独核验连接异常后可以使用 `retry-reviewed-request --request-key <完整Hash>`，
必须事先存在针对该请求的审核记录；原始UNKNOWN尝试保留且计入预算，不能任意重复。
代码错误可以修复，不能按 heldout 答案调整冻结方法。

所有真实 HTTP（包括失败）先记账。完整请求和 endpoint Hash 相同才复用缓存；请求模型严格为
`gpt-4o-mini`，温度 0。当前工程上限600 HTTP / 12M保守token；Reader阶段78个唯一请求最多468次尝试，总量仍受预算限制。
实际运行以`request_budget.json`及`retry_policy.json`为准。旧失败记录与两次人工核验恢复记录保留。
长期项目 API 授权与本次明确任务共同覆盖本轮范围；该工程上限不伪称用户新批准的数字。
历史 V17 Hayek/开发授权仅描述当时范围，不得覆盖用户其后提供的更广泛项目授权。

11,656 原始文档复用已有抽取和向量。更新条件在私有副本用原生 index 重建图。
每个工作进程只保留一个完整工作向量副本，并行时最多两个；条件完成后校验原始所有行不变并保存新增行和完整行序。
逐行重构验证通过后仅移除本轮新建的工作 parquet，原始索引和历史产物不变。

评价输出保留所有失败、弃答、PARTIAL、歧义及未审核结果。
原始 EM/F1、短答案语义、完整解释及竞争关系采用分开记录。
盲审包去除条件和检索器名称，但文字本身可能泄漏条件；助手复核不等于独立人工盲审。

`record_integrity.py`只读核验已保存的完整排序、Top-30/Top-5、reset、数值有限性和Reader输入。
`selected_provenance.py`只读追溯实际进入候选/接受集合的事实，不过滤候选、不改变种子。
`semantic_reviews.jsonl`按实际响应Hash绑定来源复核标签；没有来源复核时不发布最终语义结论。

`launch-reader`只恢复Reader阶段，无GPU、索引或重新检索步骤。

来源审核先运行`source_review.py prepare`；已有逐响应人工（助手来源核验）决策保存在`source_review_decisions.jsonl`，用`source_review.py bind`按响应Hash绑定实例，再`aggregate`及`validate --deep`离线重算。该绑定工具不自动生成正确性标签。

`launch-reader-parallel`把完整请求Hash划分为四个互斥分区，每个工作进程1个CPU计算线程；同一请求所有条件绑定留在同一分区，防止并发重复付费。2026-11-19 15:08在旧两个工作进程安全暂停后，将Reader HTTP最大并发由2提高到4；历史停止标记归档于`pause_history/`，之前成功和失败记录均保留。原始Reader模型、Prompt和生成参数保持不变。并发提升不能保证远端504减少；一般请求最多6次尝试，上述两份精确请求例外最多9次，范围及旧策略保存在`retry_policy.json`和`retry_policy_history/`。
