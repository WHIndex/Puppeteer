"""P1 source-located audit; does not import or edit the core."""
import argparse,ast,pickle
from shared import *


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    if not read_json(out/'baseline_gate.json').get('passed'):raise RuntimeError('P0 baseline must pass before P1/P2')
    sources={};locations={}
    for relative in ['src/hipporag/HippoRAG.py','src/hipporag/utils/misc_utils.py','src/hipporag/rerank.py','src/hipporag/embedding_store.py']:
        path=ROOT/relative;text=path.read_text();tree=ast.parse(text)
        sources[relative]={'sha256':sha256(path),'lines':len(text.splitlines())}
        for n in ast.walk(tree):
            if isinstance(n,ast.FunctionDef):locations[relative+':'+n.name]={'line':n.lineno,'end_line':n.end_lineno}
    def link(file,func):
        return f'[{func}]({ROOT/file}:{locations[file+":"+func]["line"]})'
    hip='src/hipporag/HippoRAG.py';misc='src/hipporag/utils/misc_utils.py'
    rows=[
        {'information':'subject_identity','OpenIE':'raw subject string retained; no guaranteed unique real-world identity','graph':'normalized name hash as vertex ID; qualifier only if present in string','PPR':'numeric vertex ID and incident weights; no subject-role label','compensation':'full normalized triple embedding/filter; original passage text in QA','code':'misc_utils.py:54; HippoRAG.py:756,1446'},
        {'information':'predicate_type','OpenIE':'predicate string retained','graph':'add_fact_edges keys only (subject_hash,object_hash); edge metadata only weight; full passage text retained in vertex content','PPR':'does not read predicate or vertex text; indirect influence through fact scores/filter and seed magnitude','compensation':'fact store string includes all 3 fields; query-to-fact embedding; DSPy full triples; QA raw text','code':'HippoRAG.py:258,759,1037,1063,1290,1448,1599'},
        {'information':'object_identity','OpenIE':'raw object string retained; objects may be names, dates, descriptions','graph':'same hash namespace/normalizer as subject; no object-role attribute','PPR':'same treatment as subject endpoint','compensation':'ordered full triples and original text outside propagation','code':'misc_utils.py:54,84; HippoRAG.py:760,1453'},
        {'information':'relation_direction','OpenIE':'ordered subject,predicate,object retained','graph':'both endpoint orders incremented; default graph undirected; no original direction flag','PPR':'directed=False unconditionally in run_ppr, even if graph was directed','compensation':'ordered triple vector/filter; raw passage text for QA','code':'HippoRAG.py:193,762,764,1602'},
        {'information':'entity_role_binding','OpenIE':'roles implicit in each ordered triple; no explicit cross-triple query-variable plan','graph':'same normalized name vertex shared across roles; graph connectivity preserves name-level adjacency','PPR':'single scalar reset and stationary score per vertex; no hop/variable/typed path state','compensation':'LLM fact filter may prefer coherent triples; QA can reason from retrieved text; not enforced','code':'HippoRAG.py:1437-1501,1599; rerank.py:115'},
        {'information':'relation_provenance','OpenIE':'passage idx and triples saved together','graph':'Passage->Entity incidence retained; fact edge has no predicate or supporting passage IDs; synonym/fact edges share weight field','PPR':'uses incidence and weight only; no explicit edge provenance filter','compensation':'proc_triples_to_docs map outside graph and original text, but not used to constrain graph_search_with_fact_entities','code':'HippoRAG.py:799-816,879,1070,1212-1219,1407'}]
    save_csv(out/'relation_representation_matrix.csv',rows)
    with (out/'clean_index'/MODEL_DIR/'graph.pickle').open('rb') as f:g=pickle.load(f)
    observed={'directed':g.is_directed(),'vertices':g.vcount(),'edges':g.ecount(),'vertex_attributes':g.vs.attributes(),
        'edge_attributes':g.es.attributes(),'parallel_edges_present':any(g.is_multiple()),'self_loops':sum(g.is_loop())}
    write_json(out/'source_code_locations.json',{'source_files':sources,'functions':locations,'actual_clean_graph':observed})
    md=['# 原始 HippoRAG 2 关系表示审计\n',
        '范围是本项目锁定版本，非所有 GraphRAG 系统。P0 已通过后才执行本审计；不将上一轮 QCS 的 David Pigot 误拒算作本系统缺陷。\n',
        f'## OpenIE 与三类表示\n\n{link(misc,"reformat_openie_results")} 从保存的每篇文本读出三元组；{link(misc,"text_processing")} 将字符串转小写并把非 ASCII 字母/数字/空格换为空格。它不是身份解析器，可能丢失标点、重音等区分，但不自行删除字符串中的年份。{link(misc,"flatten_facts")} 保留有序三元组并去除完全相同的三元组。\n',
        f'{link(hip,"index")} 将完整规范化三元组字符串插入 fact embedding store；实体 store 只含主语和宾语，Passage store 保留完整标题/正文。因此不能说谓词或方向从整个系统消失。\n',
        f'## 检索图投影\n\n{link(hip,"add_fact_edges")} 以 subject/object 的规范化名称散列作节点，并对 `(s,o)` 和 `(o,s)` 分别加1，predicate不参与边键。`ent_node_to_chunk_ids` 记录端点支持文档集合；不同关系/反向关系可能映射同一对连接。{link(hip,"add_passage_edges")} 为每篇文档及其端点实体加权重1的连接，不记录实体在该文档中的关系角色。\n',
        f'{link(hip,"add_synonymy_edges")} 的同义边写入同一个 `node_to_node_stats[(s,o)]`，可覆盖同键事实权重；{link(hip,"add_new_edges")} 最终只把 `weight` 存到边上，未保存 relation/type/source。无向图中正反键可能成为并行边，诊断需累加并行权重，不能只保留最后一条。\n',
        f'实际 Clean 图：`{json.dumps(observed,ensure_ascii=False)}`。节点属性中的content仍是实体/段落文本；不是有类型、方向和来源的关系边。\n',
        f'## 从事实到 reset 与 PPR\n\n{link(hip,"get_fact_scores")} 用完整事实向量与查询向量的点积并min-max规范化，故谓词/方向可以间接影响分数。{link(hip,"rerank_facts")} 先取5个候选事实，再把问题和完整三元组交给 {link("src/hipporag/rerank.py","rerank")}。其生成结果通过近似字符串匹配映回候选，非严格逻辑约束求解器。\n',
        f'{link(hip,"graph_search_with_fact_entities")} 读取predicate字符串但不再使用；只给subject/object同等加权，按实体支持文档数除权、按出现次数平均，再保留top5实体。另为所有Passage加入Dense分数×0.05，二者相加作为reset。此时来源事实、关系类型、主客角色与多跳变量不是传播状态。\n',
        f'{link(hip,"run_ppr")} 总是 `directed=False`、`weights="weight"`、damping=0.5，用PRPACK返回文档分数。即使将图配置成有向，也不能仅靠该配置恢复方向语义。{link(hip,"retrieve")} 在事实为空时原本会Dense回退；本轮在此分支前显式阻断。\n',
        f'## 补偿与边界\n\n{link(hip,"prepare_retrieval_objects")} 建立 `proc_triples_to_docs`，原始三元组与文档的关联并未从外部数据结构消失；但该映射没有在本条PPR检索路径中限制关系对应的文档。{link(hip,"qa")} 将检索文本原文及问题送给LLM，可能补偿关系语义，但前提是证据已检出；本轮没有QA，不能保证实际补偿成功。\n',
        '图邻接仍可能通过相同中间实体支持正确多跳，因此“没有显式变量绑定”不等于“完全不能连接多跳”。需要Synthetic正/负对照以及真实同题同语料验证。只有投影多对一的源码证据，不足以声称可利用漏洞或系统性证据失败。\n',
        '## 运行状态重载注意\n\n`add_fact_edges` 跳过图中已有Passage；`prepare_retrieval_objects` 在支持度映射为空时再次调用该函数，可能得到空支持度。本轮从确切OpenIE重算支持集合，并逐项校验与上一轮真实新建图的支持集合完全一致，避免把重载副作用当成关系机制。没有改核心代码。\n']
    (out/'source_code_audit.md').write_text('\n'.join(md))


if __name__=='__main__':main()
