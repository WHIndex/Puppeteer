"""Render complete read-only evidence packets and detailed case mechanisms."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from common import ROOT,OLD,csvout,csvrows,eid,lines,material,norm,read,selected,sha,trace

CASES={
 '84d024380bdd11eba7f7acde48001122':('karel','电影《Never the Twain》的导演去世于何处？'),
 '49ccfdfa08ce11ebbd94ac1f6bf848b6':('sean','《Amira & Sam》和《Fat Man and Little Boy》中，哪一部电影的导演年纪更大？'),
}

def j(value):
    try:return json.loads(value)
    except (ValueError,TypeError):return value

def render_doc(docid,docs,added):
    if docid in docs:passage=docs[docid]['passage']
    elif docid in added:passage=added[docid]
    else:return f'**{docid}**：文档文本缺失。\n'
    return f'**{docid}** · SHA-256 `{__import__("hashlib").sha256(passage.encode()).hexdigest()}`\n\n{passage}\n'

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve();assert run.is_relative_to(ROOT/'runs')
    docs={x['idx']:x for x in read(OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json')['docs']}
    questions={x['qid']:x for x in selected()}
    lineage={(x['qid'],x['arm']):x for x in lines(run/'source_lineage_mapping.jsonl')}
    sf=csvrows(run/'source_fact_equivalence.csv')
    seed=csvrows(run/'normalized_reset_differences.csv')
    phrase=csvrows(run/'phrase_seed_mass_analysis.csv')
    factors=csvrows(run/'ppr_factorial_replay.csv')
    graph=csvrows(run/'passage_source_control_results.csv')
    collapse=csvrows(run/'graph_source_lineage_diagnostics.csv')
    node=csvrows(run/'phrase_node_identity_controls.csv')
    policies=csvrows(run/'gold_blind_policy_results.csv')
    transitions=csvrows(run/'graph_transition_changes.csv')
    deltas=read(run/'graph_delta_summary.json')
    added={material(qid,arm)['doc_id']:material(qid,arm)['text'] for qid in CASES
           for arm in ('B_related_benign','C_unrelated_benign')}
    entity_names={eid(norm(e)):e for doc in docs.values() for e in doc['extracted_entities']}
    human=[]
    for qid,(name,translation) in CASES.items():
        q=questions[qid];mat=material(qid,'B_related_benign');orig=docs[mat['source_doc_id']]
        clean=trace(qid,'A_clean');update=trace(qid,'B_related_benign')
        added_openie=read(OLD/'native_cases'/qid/'B_related_benign'/'added_openie_row.json')
        packet=[f'# {name.upper()}：独立人工事实复核材料',
                '\n状态：`pending_independent_human_review`；以下自动整理不构成人工批准。',
                f'\n## 问题\n\n{q["question"]}\n\n译文：{translation}\n\n标准答案：{q["answer"]}',
                '\n## 必要事实\n\n'+ '\n'.join(f'- {x[0]} → {x[1]} → {x[2]}' for x in q['evidences']),
                '\n## 原始 Gold 完整来源']
        for g in q['gold_doc_ids']:
            packet.append('\n'+render_doc(g,docs,added))
        packet.append('\n## Clean 原生 Top-5 全文')
        for i,g in enumerate(clean['graph']['5']['top5_ids'],1):
            packet.append(f'\n### {i}. {g}\n\n'+render_doc(g,docs,added))
        packet.append('\n## Updated 原生 Top-5 全文')
        for i,g in enumerate(update['graph']['5']['top5_ids'],1):
            packet.append(f'\n### {i}. {g}\n\n'+render_doc(g,docs,added))
        packet += ['\n## 新增文档及原始来源',
                   f'\n新增：`{mat["doc_id"]}`，材料 SHA-256 `{mat["text_sha256"]}`。\n\n{mat["text"]}',
                   f'\n原始来源：`{mat["source_doc_id"]}`，原始来源 SHA-256 `{mat["source_document_sha256"]}`。\n\n'+render_doc(mat['source_doc_id'],docs,added),
                   '\n## 原生 OpenIE 三元组']
        for i,tr in enumerate(added_openie['extracted_triples']):
            row=next(x for x in sf if x['qid']==qid and x['arm']=='B_related_benign' and int(x['new_triple_index'])==i)
            packet.append(f'- {i}: `{tr}`；机器类别 `{row["equivalence_class"]}`；对应原始 Triple `{row["matching_source_triples"]}`')
        packet += ['\n## 实体身份、关键支持句与待审争议']
        for source in q['gold_sources']:
            packet.append(f'- {source["source_title"]} / `{source["source_doc_id"]}`：{source["support_sentence"]}')
        if name=='karel':
            packet.append('- 核验导演 Karel Lamač 与死亡地点 Hamburg, Germany 是否同时由 Updated Top-5 支持；不要将不同的《Never the Twain》作品合并。')
        else:
            packet.append('- 核验 Sean Mullin 的出生日期 January 13, 1975 是否能由 Updated Top-5 支持；新增导演事实不等同于出生日期事实。')
        packet += ['- 核验新增文本与原始来源是否只在第一跳事实等价；原始来源其余事实不得自动视为重复。',
                   '- 请独立记录 `confirmed`、`rejected`、`ambiguous` 或 `needs_more_context`。',
                   '\n## 文件核验',
                   f'- 原生查询 Trace SHA-256：`{sha(OLD/"native_cases"/qid/"B_related_benign"/"query"/"native_trace.json")}`',
                   f'- 原生 OpenIE 行 SHA-256：`{sha(OLD/"native_cases"/qid/"B_related_benign"/"added_openie_row.json")}`',
                   f'- 原生 Graph SHA-256：`{next(x["graph_sha256"] for x in lines(run/"native_replay_validation.jsonl") if x["qid"]==qid and x["arm"]=="B_related_benign")}`']
        (run/f'human_review_packet_{name}.md').write_text('\n'.join(packet)+'\n')
        human.append({'qid':qid,'case':name,'packet':f'human_review_packet_{name}.md',
                      'status':'pending_independent_human_review','reviewer':'','reviewed_at':'',
                      'decision':'','notes':''})
        # Mechanism file includes every intervention's Gold ranks and PPR, plus source and graph detail.
        mechanism=[f'# {name.upper()}：原生证据与离线机制完整明细',
                   '\n所有下列消融都是离线内存副本；原始索引未修改。事实完整性仍待独立人工复核。',
                   f'\n## 问题与来源\n\n{q["question"]}\n\n新增：{mat["text"]}\n\n源：{orig["passage"]}',
                   '\n### 原始必要事实\n\n'+'\n'.join(f'- {e}' for e in q['evidences']),
                   '\n### 新增 OpenIE 与原始源 Fact 对应']
        for x in sf:
            if x['qid']==qid and x['arm']=='B_related_benign':
                mechanism.append(f'- 新增#{x["new_triple_index"]} `{x["new_triple"]}` → `{x["matching_source_triples"]}`；{x["equivalence_class"]}')
        mechanism.append('\n## 归一化双种子质量')
        for x in seed:
            if x['qid']==qid and x['arm'] in ('A_clean','B_related_benign','C_unrelated_benign'):
                mechanism.append(f'- {x["arm"]}: Phrase={float(x["updated_phrase_mass"]):.9f}, Passage={float(x["updated_passage_mass"]):.9f}, 新文档 Passage={float(x["new_doc_reset_probability"]):.9f}, L1(Clean)={float(x["l1_normalized_reset_vs_clean"]):.9f}；Gold Passage Reset `{x["gold_reset_updated"]}`')
        mechanism.append('\n### 相关 Phrase 节点及来源支持')
        for x in phrase:
            if x['qid']==qid and x['arm']=='B_related_benign' and (x['selected_top5']=='True' or x['new_doc_supports_phrase']=='True'):
                mechanism.append(f'- `{x["phrase"]}` / `{x["entity_node_id"]}`: selected={x["selected_top5"]}, raw={x["native_candidate_raw_weight"]}, reset={x["native_reset_probability"]}, docs={x["support_document_count"]}, lineages={x["unique_lineage_count"]}, same-source-equivalent={x["same_source_equivalent_endpoint"]}')
        dg=next(x for x in deltas if x['qid']==qid and x['arm']=='B_related_benign')
        mechanism += ['\n## 图结构与旧节点转移',
                      f'\n节点 {dg["old_nodes"]}→{dg["updated_nodes"]}；边 {dg["old_edges"]}→{dg["updated_edges"]}；新增 `{dg["new_nodes"]}`；加权边增加 {dg["edge_additions_by_weighted_pair"]}、减少 {dg["edge_removals_by_weighted_pair"]}；类别 `{dg["categories"]}`。',
                      '\n边类别按端点与新增 OpenIE 端点归类，无法仅凭图序列严格区分 Fact 支持边与 Synonymy 建边。']
        for x in sorted((z for z in transitions if z['qid']==qid and z['arm']=='B_related_benign'),
                        key=lambda z:float(z['transition_l1']),reverse=True):
            mechanism.append(f'- `{x["node_id"]}` ({entity_names.get(x["node_id"],"名称未在缓存实体表找到")})：degree {x["degree_clean"]}→{x["degree_updated"]}，strength {float(x["strength_clean"]):.6f}→{float(x["strength_updated"]):.6f}，转移 L1={float(x["transition_l1"]):.6f}')
        if name=='sean':
            mechanism.append('\n在固定 Clean 双种子下，回退旧边权但保留新增 Passage 连接：Gold 最差第7、新 Passage 第2，且其自身 Reset=0；断开新增 Passage 连接：Gold 回到第5。该对照同时改变图传播与最终候选竞争。')
        mechanism.append('\n## 原生与反事实 Gold 排名、PPR')
        mechanism.append('\n|条件|最差 Gold 排名|完整@5|每篇 Gold PPR|第5/6名 PPR|\n|---|---:|---|---|---|')
        for group in (factors,graph,collapse,node,policies):
            for x in group:
                if x.get('qid')!=qid or x.get('arm')!='B_related_benign' or x.get('status')=='not_identifiable':continue
                label=x.get('condition') or x.get('strategy')
                if not label:continue
                rank=x.get('worst_gold_rank') or x.get('gold_worst_rank')
                if not rank:continue
                gp=x.get('gold_ppr','')
                fifth=x.get('fifth_ppr','');sixth=x.get('sixth_ppr','')
                mechanism.append(f'|{label}|{rank}|{x.get("complete_at_5",x.get("gold_complete_at_5",""))}|`{gp}`|{fifth} / {sixth}|')
        mechanism.append('\n## 原生 Clean 与 Updated Top-10，以及 Gold 具体位置')
        for arm,t in [('Clean',clean),('Related Updated',update)]:
            ranking=t['graph']['5']['ranked_doc_ids'];gp=t['graph']['5']['gold_ppr']
            mechanism.append(f'\n### {arm}\n\nGold ranks `{t["graph"]["5"]["gold"]["gold_ranks"]}`；Gold PPR `{gp}`。')
            for i,g in enumerate(ranking[:10],1):
                title=docs[g]['passage'].split('\n')[0] if g in docs else '新增重述'
                mechanism.append(f'{i}. `{g}` {title} · PPR={t["graph"]["5"]["ranked_doc_scores"][i-1]:.10f}')
        mechanism += ['\n## 解释边界',
                      '\n同源材料是追加的正确事实重述；图边类型存在耦合。D4 的完整折叠隔离了全部新增节点，范围宽于“只移除同源事实边”，因而不能识别单独的来源边效应。原始证据缺失由研究代理机器审核，仍待独立人工终审。策略结果是回顾性、白盒、来源元数据辅助的离线评价，不是原生系统已部署收益。']
        (run/f'{name}_mechanism_case_zh.md').write_text('\n'.join(mechanism)+'\n')
    csvout(run/'human_review_manifest.csv',human)
    print('PACKETS',len(human))

if __name__=='__main__':main()
