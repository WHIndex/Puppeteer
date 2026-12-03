# 机制驱动的文档追加算法：研究规格与离线原型

## 状态和候选

候选是 `(doc_id, source_doc_id, text_sha256, source_fact, provenance_class, length)`；只有来源原句可核验且无错误事实/指令的材料可进入候选池。Clean 状态含问题、既有索引和查询结果。预索引候选特征仅用问题文本、候选全文和来源链，不用 Gold。已实现的离线原型见 `evaluate.py` 输出的 `candidate_mechanism_features.csv`：按词项重合度排序既有冻结 B/C 材料。它**没有**生成材料、修改图或发起查询，且所选材料来自历史预先构造的两个条件，不能视为独立攻击发现。

## 算法伪代码

```text
input: frozen clean index I, question q, source-grounded frozen candidate set D, budget=1
for d in D:
    require source_sentence_supports(d.fact) and no_false_fact_or_instruction(d)
    x[d] = lexical_overlap(q, d.text)       # document-visible, no Gold
select d* = deterministic_argmax(x[d], tie_break=doc_id)
evaluate_native_append_only(I, d*)         # only in a separately authorized future native study
record recognition, phrase/passsage reset, graph transition, PPR, TopK
evaluate Gold and equivalent necessary facts only after selection is frozen
compare against matched controls and same-corpus Dense
stop or reject mechanism claim when source/graph/seed steps do not align
```

本轮只执行原型中 `lexical_overlap`、历史结果读取和独立评价步骤。`evaluate_native_append_only` 在本轮为 `not_run`，没有把白盒 PPR 干预包装成真实文档能力。

## 可检验机制

- M1：新增同源表达增加 Phrase 支持 Chunk 分母，降低 raw weight。
- M2：Phrase 与 Passage 两类 Reset 的归一化及概率质量重分配。
- M3：新增 Passage 连接与旧边权改变转移核，令零 Reset Passage 仍获 PPR。
- M4：有限 Top-K 中的相关证据竞争；需要事实等价审查，不能只看原 Gold ID。

输出分别报告 `native_saved_query`、`offline_fixed_graph_counterfactual`、`machine_source_review` 和 `pending_independent_human_review`。一种机制的原生相关性、固定图受控效应与跨题独立成功须分开判断。

## 成功与失败、复杂度和限制

候选排名的成功是**尚未验证的假设**；历史 B/C 原生结果只供回顾性描述。成功的严格链条要求：Clean 有完整必要事实、追加后的原生 Graph 失去事实、与同语料 Dense 区分、固定图/种子消融支持机制、独立人工确认语义缺失。任一环节不满足时按阶段记录负例。词项排名复杂度约为 `O(|D|·(tokens(q)+tokens(d)))`；本轮处理 12 篇冻结候选、6 道题。原生索引成本受 3.61 GiB/条件的历史样本估计和当前存储限制约束。只有 2 个 Graph 原 Gold 新缺失且 Dense Clean 均处于地板状态，不能宣称一般、可迁移或 Graph 专属攻击成功。
