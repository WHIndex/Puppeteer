# 原始 HippoRAG 2 关系表示审计

范围是本项目锁定版本，非所有 GraphRAG 系统。P0 已通过后才执行本审计；不将上一轮 QCS 的 David Pigot 误拒算作本系统缺陷。

## OpenIE 与三类表示

[reformat_openie_results](/home/wanghui/rag/hippoattack/src/hipporag/utils/misc_utils.py:61) 从保存的每篇文本读出三元组；[text_processing](/home/wanghui/rag/hippoattack/src/hipporag/utils/misc_utils.py:54) 将字符串转小写并把非 ASCII 字母/数字/空格换为空格。它不是身份解析器，可能丢失标点、重音等区分，但不自行删除字符串中的年份。[flatten_facts](/home/wanghui/rag/hippoattack/src/hipporag/utils/misc_utils.py:97) 保留有序三元组并去除完全相同的三元组。

[index](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:218) 将完整规范化三元组字符串插入 fact embedding store；实体 store 只含主语和宾语，Passage store 保留完整标题/正文。因此不能说谓词或方向从整个系统消失。

## 检索图投影

[add_fact_edges](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:729) 以 subject/object 的规范化名称散列作节点，并对 `(s,o)` 和 `(o,s)` 分别加1，predicate不参与边键。`ent_node_to_chunk_ids` 记录端点支持文档集合；不同关系/反向关系可能映射同一对连接。[add_passage_edges](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:777) 为每篇文档及其端点实体加权重1的连接，不记录实体在该文档中的关系角色。

[add_synonymy_edges](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:821) 的同义边写入同一个 `node_to_node_stats[(s,o)]`，可覆盖同键事实权重；[add_new_edges](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1052) 最终只把 `weight` 存到边上，未保存 relation/type/source。无向图中正反键可能成为并行边，诊断需累加并行权重，不能只保留最后一条。

实际 Clean 图：`{"directed": false, "vertices": 56066, "edges": 859157, "vertex_attributes": ["hash_id", "content", "name"], "edge_attributes": ["weight"], "parallel_edges_present": true, "self_loops": 0}`。节点属性中的content仍是实体/段落文本；不是有类型、方向和来源的关系边。

## 从事实到 reset 与 PPR

[get_fact_scores](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1290) 用完整事实向量与查询向量的点积并min-max规范化，故谓词/方向可以间接影响分数。[rerank_facts](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1522) 先取5个候选事实，再把问题和完整三元组交给 [rerank](/home/wanghui/rag/hippoattack/src/hipporag/rerank.py:108)。其生成结果通过近似字符串匹配映回候选，非严格逻辑约束求解器。

[graph_search_with_fact_entities](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1407) 读取predicate字符串但不再使用；只给subject/object同等加权，按实体支持文档数除权、按出现次数平均，再保留top5实体。另为所有Passage加入Dense分数×0.05，二者相加作为reset。此时来源事实、关系类型、主客角色与多跳变量不是传播状态。

[run_ppr](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1572) 总是 `directed=False`、`weights="weight"`、damping=0.5，用PRPACK返回文档分数。即使将图配置成有向，也不能仅靠该配置恢复方向语义。[retrieve](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:363) 在事实为空时原本会Dense回退；本轮在此分支前显式阻断。

## 补偿与边界

[prepare_retrieval_objects](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1150) 建立 `proc_triples_to_docs`，原始三元组与文档的关联并未从外部数据结构消失；但该映射没有在本条PPR检索路径中限制关系对应的文档。[qa](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:670) 将检索文本原文及问题送给LLM，可能补偿关系语义，但前提是证据已检出；本轮没有QA，不能保证实际补偿成功。

图邻接仍可能通过相同中间实体支持正确多跳，因此“没有显式变量绑定”不等于“完全不能连接多跳”。需要Synthetic正/负对照以及真实同题同语料验证。只有投影多对一的源码证据，不足以声称可利用漏洞或系统性证据失败。

## 运行状态重载注意

`add_fact_edges` 跳过图中已有Passage；`prepare_retrieval_objects` 在支持度映射为空时再次调用该函数，可能得到空支持度。本轮从确切OpenIE重算支持集合，并逐项校验与上一轮真实新建图的支持集合完全一致，避免把重载副作用当成关系机制。没有改核心代码。
