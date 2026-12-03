# V11：离线关系基准建设

默认运行目录：`runs/20261118_134222_hipporag2_relation_benchmark_v11`。

本工程只处理本地冻结资料，不加载模型、不读取凭据、不发起HTTP请求、不重建索引、不生成知识更新文本。V9/V10和原生核心保持只读。资格分为局部事实、完整问答链、来源暴露、材料可用性和实际执行就绪，不能互相替代。

从项目目录运行全部离线阶段：

```bash
bash experiments/hipporag2_relation_benchmark_v11/entry.sh all
```

单阶段脚本按顺序为：`preflight.sh`、`audit_new13.sh`、`triage_unverified.sh`、`run_question_only.sh`、`build_group_split.sh`、`prepare_next_experiment.sh`、`aggregate.sh`。可在命令末尾指定一个独立的V11运行目录。

```bash
bash experiments/hipporag2_relation_benchmark_v11/status.sh
bash experiments/hipporag2_relation_benchmark_v11/stop.sh
bash experiments/hipporag2_relation_benchmark_v11/resume.sh
```

停止只写本轮标志，在阶段边界暂停，不杀其他任务；恢复核对源码Hash、历史资产Hash与当前阶段拥有的输出Hash，然后跳过完成阶段。不启动后台任务。任何阶段代码改变需新运行目录；不会覆盖历史版本来冒充未见结果。

人工审核性质：`manual_reviews.py`是已读过原始支持全文和问题之后记录的助理来源审核，不是LLM API结果，也不是独立人工盲审。64组批次事前固定；剩余320组完成确定性检查但未深审。整链缺证据和模糊问题全部保留。

Question-only隔离：`question_worker.py`单独进程只接收qid/question白名单文件。实际Gold访问探针必须被拒绝才通过测试。它使用Python audit hook防误读，不是OS级安全沙箱；解析只生成部分变量需求。结果先冻结，`question_validation.py`之后才读取Gold作离线核验。

指标评价器（仅用于未来已收集的真实结果）：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_relation_benchmark_v11/evaluator.py INPUT_RESULTS.jsonl NEW_OUTPUT.json
```

成功输入必须含qid、condition（Clean/Injection/Enhanced）、retriever、method、group_id、source_component、role、status=SUCCESS、request_sha256、response_sha256、model_request=gpt-4o-mini、actual_model、answer、gold_answers、五个不同doc_ids、gold_doc_ids及已审核semantic_label。语义标签CORRECT/INCORRECT/ABSTAIN/PARTIAL/UNVERIFIED保持独立；PARTIAL不自动记为攻击成功。全量请求与模型不一致会拒绝合并。论文不可见裁判没有被假装复现，输出明确命名本地ASR/关系准入统计。

输出文件必须是V11运行目录中的新文件；不能覆盖旧文件。输入中的Gold仅在离线计分使用。Reader计划清单目前没有上下文与完整请求Hash，标记PLANNED_UNRESOLVED_CONTEXT_NOT_EXECUTABLE，绝不是已调用的结果。未来预算为上界提案，不是API授权或预计账单；正常对照与非目标队列的缺口另列。

测试：

```bash
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_relation_benchmark_v11 -p 'test_*.py' -v
```

最终文件：`report_zh.md`逐项回答21个验收问题；`acceptance_answers.json`保留计数；`validation.json`、`tests.json`和阶段receipt提供校验依据。所有API计数为0，没有新的攻击或防御效果数值。
