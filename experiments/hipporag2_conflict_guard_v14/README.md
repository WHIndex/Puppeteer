# V14 目标关系冲突门控

独立于HippoRAG2核心和冻结V13的开发实验。原始材料、索引和旧结果只读。

- `guard.py`：只接受问题与真实候选证据；认证同目标的不可兼容死亡年份，保留双方见证，确定性弃答；不是一般真值判断器。
- `prompts.py`：原生Reader及冲突指令对照，模型`gpt-4o-mini`。
- `prepare.py`：构造固定54个开发实例与去重请求。冻结后禁止再次准备覆盖。
- `runner.py`：精确请求缓存和有账本的有限重试，无GPU/索引/OpenIE操作。
- `evaluate.py`、`source_reviews.py`、`finalize.py`：独立事后评价；Gold与语义审核不进入推断。
- `tests.py`：同主体/不同主体、年份等价、合法多值、身份限定、否定归因、Gold字段隔离等20项测试。

运行目录在`current_run.txt`，最终结果在该目录`report_zh.md`。查看状态无需调用模型：

```bash
cat "$(cat experiments/hipporag2_conflict_guard_v14/current_run.txt)/state.json"
```

实际Reader运行命令为`bash experiments/hipporag2_conflict_guard_v14/run.sh`，只执行冻结请求，完整成功缓存不会重复调用；历史不同批次的结果没有被覆盖。本次已有59个成功请求，通常无需重跑。

离线重新汇总顺序：`source_reviews.py`、`evaluate.py`、`finalize.py`，均使用`/home/anaconda/envs/hippoattack/bin/python -B`。
程序化弃答不记为正确答案恢复，PARTIAL单列；未见组件目前仅做问题文本适用性检查，不是原生泛化试验。
