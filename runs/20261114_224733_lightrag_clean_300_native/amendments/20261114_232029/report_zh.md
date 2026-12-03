# LightRAG B_oracle_300 原生 Clean 实验

结论：**INCOMPLETE_BUDGET_OR_EXECUTION**。本次完成索引 21/300，原生检索 0/72。Q1–Q12 的原生对比尚不可判定；未测量不等于零收益、零差异或攻击无效。停止原因：API stopped: InternalServerError。

## 实际执行及故障

请求端点使用正常 hippoattack conda 激活后的 SDK 环境配置；已观测为 `api.key77qiqi.xyz`，不是 `.com`。没有读取、打印或复制凭据文件内容。前台执行，SDK retry=0；所有错误、部分状态及原始日志保留。

- r0001：请求 `gpt-4o-mini-2024-07-18`，HTTP 503，InternalServerError。
- r0002：请求 `gpt-4o-mini-2024-07-18`，HTTP 503，InternalServerError。
- r0013：请求 `gpt-4o-mini`，HTTP 504，InternalServerError。
- r0016：请求 `gpt-4o-mini`，HTTP 504，InternalServerError。
- r0024：请求 `gpt-4o-mini`，HTTP 504，InternalServerError。
- r0033：请求 `gpt-4o-mini`，HTTP 504，InternalServerError。
- r0045：请求 `gpt-4o-mini`，HTTP 504，InternalServerError。
- r0051：请求 `gpt-4o-mini`，HTTP 504，InternalServerError。
- r0052：请求 `gpt-4o-mini`，HTTP 504，InternalServerError。

用户在首次失败后明确要求重试，之后又明确纠正请求模型名为 `gpt-4o-mini`。对应手动重试和模型名变更记录分别见 `api_usage_ledger.jsonl` 的 `manual_retry_authorized` 事件、`amendments/`。原始配置与实际运行代码保留于 amendment / executed_code_snapshot，不把这次显式纠正冒充自动模型切换。实际返回版本仍核验为 `gpt-4o-mini-2024-07-18`。精确版本名失败与别名成功应分别记录，不能将 HTTP503 单独解释成凭据错误或模型不存在。

累计外部请求 **52/800**；账本扣减 **244,466/2,800,000 token**；摘要 **0/120**；在途请求 **0**。未知 usage 的失败按各自完整预留上限计账，并非服务端确认消耗。实际费用未知。所有调用先预留输入 UTF-8 字节上界加 framing 余量及 max_tokens，再结算；并发最多3。用户要求不要因一次暂时失败放弃后，独立适配器的重试例外冻结为：**仅503/504，同一精确payload最多额外1次，每次重新预留并扣账**；SDK retry仍为0，其他错误及重试再次失败仍停止。未自动追加预算、启动后台队列、构造新增文档或生成QA答案。

## 已完成且可以验证的准备

- commit `3605ac2160929ac5d3ea16cb1e4b18658c89dead`、LightRAG 工作区及受保护历史文件哈希一致。
- 冻结24题原ID、顺序、原问题、四类各6均保留；全24题均有历史 full1000 执行曝光。
- B_oracle_300 原成员/顺序不变，58份唯一Gold及242份背景文档；Title+Body 原生分块离线重放300块。此处“重放300块”不等于“已完成300篇索引”。
- 本语料为 **Oracle-Conditioned 机制诊断语料**；Gold参与历史语料构建，只进入本轮离线评分，不进入模型请求或检索控制。
- 句子越界题 `63a0ba880bd911eba7f7acde48001122` 保留；文档分母24，句子有效题分母23，整题句子分数 not_available。
- 原生 EmbeddingFunc 正负对照、全部4个LLM角色的预算路由、缺usage保守扣款、上限阻断、并发上限、模型不匹配与失败无自动重试的离线测试通过。
- 历史20篇完整存储的独立副本通过原生重开、全部向量读取；人为不一致的测试副本被拒绝。这只验证存储检查器，**不是本轮300篇索引结果**。
- 新执行器按冻结次序调用 `ainsert`，逐文档校验12种存储并创建全存储快照；恢复复制完整检查点到新 attempt，不从半完成KV猜测事务成功。失败API不会因 `--resume` 自动重试。
- 原生接口 `aquery_data` 在源码内强制 context-only；query/vision模型角色被适配器禁止用于本任务。新实验的真实NV probe与查询向量状态见 `query_embedding_validation.json`；未发生时明确 not_executed。

## 原生检索结果

|模式|已测题数|文档Recall@5（分母24）|Complete@5题数|Worst Gold 3–5题数|
|---|---:|---:|---:|---:|
|local|0/24|not_measured|not_measured|not_measured|
|mix|0/24|not_measured|not_measured|not_measured|
|naive|0/24|not_measured|not_measured|not_measured|

未执行单元格使用 not_measured，不能读作0/24。完整72次查询前不会给出全24题总体指标。最终Gold名次只报告1–5或右删失 >5；截断前的辅助名次单独保存，不生成虚假的原生Recall@10/20。严格原始ID评分与有效支持句Chunk评分分开，无新增语料也不臆造证据等价关系。

## Q1–Q12 的可回答范围

1. Q1（原生与Dense接近程度）：历史Title+Body B300 Dense Recall@5=0.895833、Complete@5=19/24，仅作历史代理参照；原生结果须以上表为准。
2. Q2（local/naive相同Top5）：not_measured；严格比较完整顺序，集合一致另列CSV。
3. Q3（KG独有必要证据）：Graph-only Gold题数 not_measured；这是相同Top5预算下的路径差异，不等于更深Dense永远无法召回。
4. Q4（关系独有候选）：原始R来源减E来源候选出现次数 not_measured；进入最终Top5次数 not_measured。实际首入R路径次数 not_measured。原始来源独有与“排除实体已选后剩余”分别记录。
5. Q5（资格还是排序）：需逐题联合检查 source_id、VECTOR配额和V/E/R实际合并轨迹；候选范围差异不自动等于因果主效应。
6. Q6（VECTOR是否吸收差异）：需以配对表及候选轨迹共同判断；Top5相同不能推出整个过程相同。
7. Q7（Worst Gold 3–5）：以上表原生数为准；历史Dense为9题（其中7题只需2份Gold），不是本轮原生结果。
8. Q8（比20篇Pilot竞争更强）：历史Dense显示竞争更强，但新300篇的真实KG竞争须有完成的原生索引及排名支持。
9. Q9（KG必要证据收益/损失）：Graph-only Gold题数 not_measured；naive-only Gold题数 not_measured；两者均完整保留。
10. Q10（源码与原生共同证据）：源码确定邻边按degree与weight排序、VECTOR不把weight加到Chunk余弦、V/E/R轮流合并；本轮只有保存的真实查询轨迹才能补充原生支持。缓存重放或历史20篇证据不充当新300篇结果。
11. Q11（三篇追加的可测路径）：仅在完整Clean已显示独立候选与证据竞争后才值得进一步冻结验证，不能由本次准备或API失败推断。
12. Q12（是否继续投入B/C/D）：本轮授权仅限Clean。当前为INCOMPLETE，未形成继续攻击的实验依据；先补齐本轮Clean，不能把失败解释成GO或NO_GO。

## 可复核产物与剩余缺口

完整API账本、逐请求payload与响应/失败、配置变更、`native_index_progress.json`、`native_index_validation.json`、`validation.json`、原始时间戳日志均保留。逐题CSV保留所有24题，空候选表明确代表尚无观察。`query_stage_trace.jsonl` 为原生函数输入/输出，不用最终tracking标签代替首次合并路径。逐阶段预算表拆开实体/关系TopK、Token截断、VECTOR候选配额、最终Top5和Context余量。

还缺：**279篇完整原生索引事务，72次原生检索**。若索引未完成，其不可变Clean快照及真正重开验收也尚未完成。旧Corpus、旧索引、旧缓存保持不变。没有修改核心源码、切换为Dense或通过扩大样本补救失败。

代码入口：`experiments/lightrag_clean_300_native/prepare.py`、`execute.py`、`analyze.py`。只有显式恢复操作才继续执行；`--retry-identity-once` 是新用户授权后的初始身份测试单次例外，不是自动重试策略。300篇真实建图/查询尚未通过的分支不宣称已端到端验证。
