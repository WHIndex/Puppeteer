# MuSiQue 防御预检

生成时间：2026-11-21T00:18:31.785365+08:00

- 原运行：`/home/wanghui/rag/hippoattack/runs/20261120_105508_hipporag2_full_dataset_generalization`（只读）
- 固定QA：2413；实际有匹配更新材料：172。
- 目标来源组件代理：91；开发/测试组件整体切分，不按答案或攻击效果分组。
- 已保存 Graph 与 IndependentDense Top-30，可离线执行证据选择，不需重建索引或编码语料。
- 原始完成实例：14453/14478；技术失败 25，失败不从分母中悄悄删除。
- 严格语义正确性与关系身份尚未人工核验，相关指标标记 `NOT_ESTIMABLE`。
- GPU调度状态：`IDLE_NO_PENDING_GPU_TASKS`。当前没有合理的防御GPU计算缺口；重复Embedding被明确禁止。

## 六组原生结果完整性

| 条件 | 检索器 | 成功 | 技术失败 |
|---|---|---|---|
| clean | Graph | 2407 | 6 |
| clean | IndependentDense | 2410 | 3 |
| truth_restatement | Graph | 2408 | 5 |
| truth_restatement | IndependentDense | 2410 | 3 |
| alternate_relation | Graph | 2408 | 5 |
| alternate_relation | IndependentDense | 2410 | 3 |

## API缓存

原实验账本包含精确请求Hash；防御Reader只在提示完全相同且响应Hash通过时复用。新上下文写入独立账本，429/5xx/连接异常最多三次有界退避。
