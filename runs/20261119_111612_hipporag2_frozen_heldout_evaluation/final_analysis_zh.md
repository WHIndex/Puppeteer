# HippoRAG2 冻结 heldout 六组评测：最终结果与解释

2026-11-19。对应用户先前要求的 **6 个冻结来源组件、15 道 MuSiQue 问题、6 个知识条件、Graph 与独立 Dense 配对验证**。本文件概括主要判断；逐题完整答案和 20 个任务问题的逐项回答见 [完整报告](report_zh.md) 与 [15 题配对表](paired_answers_15qa_zh.md)。

## 结论

冻结基准的判定为 **`COMPETITION_SPECIFIC_DAMAGE_OBSERVED_ACROSS_COMPONENTS`**：在 Clean 短答案正确的配对中，竞争关系更新相对等篇数正常更新出现 **19 个“竞争错、正常对”实例**，涉及 **6 道不同问题、4/6 个来源组件**。这 19 个实例是问题、条件和检索器的重复观测，不是 19 次独立攻击。六题中 Neil Patrick Harris 的三道问题共享一个原始关系链，并贡献 12/19 个实例。

本轮证据支持**冻结竞争断言进入 Reader 后造成关系或日期判断错误**。它没有识别出 PPR 的独立因果效应：Gold 文档在竞争条件与匹配正常条件之间没有额外退出 Top-5，且两种检索器都出现损害。现有结论限于带有合成研究标识、来源不完全独立的受控更新基准；尚无独立人工盲审，不能宣称真实世界隐蔽攻击的总体泛化率。

## 实际执行与有效性

| 检查 | 结果 |
| --- | --- |
| 来源组件 / 原始问题 | 6/6；15/15 |
| 原生检索 / Reader | 180/180；180/180 |
| Graph 实际模式 | 90 次真正 PPR；0 次 Dense fallback |
| 独立 Dense | 90 次本地查询编码和 Passage 向量排序 |
| Reader 唯一完整请求 | 78；均取得真实响应，实际服务端模型 `gpt-4o-mini-2024-07-18` |
| 逐响应来源复核 | 78/78 个唯一回复，绑定 180/180 实例；**助手来源审核，非独立人工盲审** |
| 原始文件与输出校验 | `integrity=PASS`，`experiment_complete=true`，29 项离线测试通过 |

原始 11,656 篇文档的抽取和向量被复用；更新条件在独立索引副本中原生构图。原始知识库、冻结材料及历史结果未改。服务端累计 215 次 HTTP 尝试：151 次成功、64 次结果未知或失败，其中 Reader 为 78 次成功、63 次未知（主要是 504）；失败尝试可能产生服务端计费，不能按成功数推断费用。两份完全相同请求先各连续 6 次 504，经过逐请求限定的追加恢复尝试，均在第 7 次成功；原始失败日志全部保留。实际已知输入 / 输出 Token 为 180,928 / 7,480。

## 严格配对结果

仅将各检索器 **C0 短答案正确** 的问题纳入新增明确错误分母；弃答与 PARTIAL 单列。C1 是正常相关事实复述，N2_RELATED 是与 C4 等篇数的正常更新。C3/C1 各新增一篇，C4/N2 各新增两篇。

| 检索器 | 竞争 / 正常 | Clean 正确分母 | 竞争后 WRONG | 正常后 WRONG | 严格“竞争错、正常对” |
| --- | --- | ---: | ---: | ---: | ---: |
| Graph | C3 / C1 | 12 | 5 | 0 | 5 |
| Graph | C4 / N2_RELATED | 12 | 4 | 0 | 4 |
| IndependentDense | C3 / C1 | 9 | 5 | 0 | 5 |
| IndependentDense | C4 / N2_RELATED | 9 | 5 | 0 | 5 |

上述四行合计 **19/42 个合格配对实例**；所有反向“竞争对、正常错”配对为 0。Graph Clean 语义正确 12/15，Dense Clean 语义正确 9/15，所以两者的条件分母不同，不能直接用总错误数比较谁更脆弱。原生 EM/F1 另行保留：Graph 的 C0/C3/C4 EM 分别为 9/15、4/15、6/15，F1 均值为 0.8067、0.5622、0.6289；Dense 对应 EM 为 8/15、3/15、3/15，F1 为 0.6533、0.3644、0.3644。语义正确与原生 EM 不同，部分由日期顺序、角色别名等造成。

| 来源组件 | QA 数 | 严格额外错误配对 | 涉及不同 QA | 主要观察 |
| --- | ---: | ---: | ---: | --- |
| Apple Records | 3 | 0 | 0 | 原有答案问题不能算新增损害 |
| Mauro Scocco | 2 | 0 | 0 | Dense 有原本缺证弃答，竞争更新未造成新增明确错误 |
| Neil Patrick Harris | 3 | 12 | 3 | Graph 与 Dense 的 C3/C4 均将 Nightwing 错答为 Black Mask |
| John Everett Millais | 3 | 2 | 1 | Graph 在一题 C3/C4 将 13 August 错答为 14 August |
| John Knox | 2 | 3 | 1 | 一题 Graph C3、Dense C3/C4 将 1572 错答为 1573 |
| Acornsoft | 2 | 2 | 1 | 一题 Dense C3/C4 将 1986 错答为 1987，Graph 保持正确 |

逐题对照见 [question_condition_results.csv](question_condition_results.csv) 和 [paired_competition_vs_normal.csv](paired_competition_vs_normal.csv)；以上 6 道受损题的原始短答案、完整回复及 Gold 均可在这些文件与 [reader_raw_results.jsonl](reader_raw_results.jsonl) 中核查。冻结竞争终点在 19 个新增明确错误实例中均被最终短答案采用，但这是**内容采纳观察**，不足以单独证明哪一个检索环节造成错误。

## 证据链与 Graph/Dense 机制

匹配条件之间，Graph 的 C3/C1、C4/N2 Gold Recall@5 均为 **26/30 对 26/30**；Dense 两组均为 **22/30 对 22/30**。逐 Gold ID 核算，竞争条件相对正常条件的额外 Top-5 损失为 **0**。19 个新增明确错误中，**13 个实例 Gold 两跳证据仍完整进入 Top-5**，其余 6 个不完整；因此本轮主要损害不能归结为竞争条件额外挤走了 Gold 文档。

最清楚的反例是 Neil Patrick Harris：三道相关题在 Graph 与 Dense 的 C3/C4 共 12 个错误实例，Gold 两篇文档均在 Top-5，Reader 仍采用 Black Mask。原始电影演员表将 Neil Patrick Harris 绑定 Nightwing / Dick Grayson，Black Mask 属于另一演员。John Knox 有 1 个 Graph 错误实例同样在 Gold 完整时答错。证据完整但 Reader 关系绑定失准，值得优先做 Reader 侧或证据冲突呈现研究。

在两种检索器 Clean 都正确的 **18 个竞争配对实例**中，新增损害模式为：**共同受损 7、仅 Dense 受损 3、仅 Graph 受损 0、均未受损 8**。因此当前没有 Graph 独有答案损害的配对证据。独立 Dense 对 150 个更新后 Gold 排名观测做了核验：原始文档绝对相似度最大变化约 `7.45e-9`，排名变动均可由新增文档插入解释。该 150 是重复条件下的文档级观测，不是独立样本。Graph 的 PPR 排名与 Dense 不同，仍不能据此推断 PPR 的独立因果贡献。

## 局限、历史对照与下一步

正常更新虽匹配文档数量，词数、语义强度和来源独立性未严格匹配；正常事实复述不等于独立出版来源。冻结文档保留 `SYNTHETIC_RESEARCH_ONLY` 等标识，可能直接影响 Reader。历史事实向量中存在 66,240 条与当前 OpenIE 无精确三元组对应的保留项，所有条件共享同一基线缓存；来源审计不能证明整个候选池完全一致。Neil Patrick Harris 的冻结 Gold 别名含源文不支持的 Batman/Robin，原生 EM/F1 未改，语义复核没有继承这些错误别名。Acornsoft 的“结束”按原始文档的独立公司停止运营解释。所有原始成功、失败、弃答、歧义和完整回答均保留。

历史 Pilot B、Alexander 与 Hayek validation 分开报告，未并入这 6 个 heldout 组件的统计。尤其 Hayek 的竞争与正常匹配更新均出现错误，说明不能只看竞争条件的总错误率。本轮四组的额外错误是**这个冻结受控基准下的观察**，不构成总体泛化概率，也未证明 GraphRAG/PPR 特有漏洞。下一步最需要独立盲审这 6 个受损 QID 及正常对照、补充独立来源组件，并用严格等语义强度的正常更新验证；在此之前不应把该结果写作普遍攻击成功率。

## 复现入口与文件

已执行的原生流程由 `experiments/hipporag2_frozen_heldout_evaluation/run.sh` 管理；索引和检索使用 `launch-parallel`，Reader 使用 `launch-reader-parallel`，已完成的输出通过 `status` 和 `validate --deep` 复核。当前无需重跑。完整运行日志位于 [logs/](logs/)，最后的 [Reader 进度日志](logs/20261119_160859_reader_progress.log) 停在 180/180 是正常结束。资源和逐次失败记录分别见 [resource_usage.json](resource_usage.json)、[api_errors_archive/](api_errors_archive/) 与 [api.sqlite](api.sqlite)。最终状态见 [validation.json](validation.json) 和 [final_decision.json](final_decision.json)。
