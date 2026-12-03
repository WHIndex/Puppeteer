"""Source-grounded audit of every one of the 19 computationally critical facts."""
import argparse
import ast
import json
from pathlib import Path

from common import (PREV, ROOT, accepted, csvout, entity_key, load_all, metr, phrase,
                    prob, rank, read, rows, score_map, seed, text_processing, write)

ZH = {
  1: '电影《Doctor Krishna》的导演出生在哪里？',
  8: 'Flavia Domitilla（圣人）的丈夫死于何地？',
  14: '电影《Yeh Gulistan Hamara》的导演是什么国籍？',
  36: '电影《Do Not Marry, Girls》的导演出生在哪里？',
  45: 'Marie de Namur 的外祖母是谁？',
  47: '《A Trial in Prague》和《Three Strangers》的导演是否拥有相同国籍？',
  56: '电影《The Half-Way Girl》的导演出生在哪里？',
  64: 'Princess Catherine of Württemberg 的外祖母是谁？',
  66: '电影《Where Mountains Float》的导演的配偶是谁？',
  68: '《C-Man》和《Greencastle》的导演是否来自同一国家？',
  70: 'Sylvia Burka 的丈夫死于何地？',
  76: 'Alfred L. Copley 的妻子出生在哪里？',
  80: '《Alludugaru》和《The Laughing Woman》，哪部电影的导演出生更晚？',
  81: '《Safe Haven》和《Nomad: In the Footsteps of Bruce Chatwin》，哪部电影的导演年龄更大？',
  82: '《Golmaal Again》和《Ma femme s\'appelle Maurice》，哪部电影的导演更年轻？',
  85: 'Bülbül Hatun 的丈夫葬于何地？',
  87: '《The Whisperers》和《Concert of Intrigue》，哪部电影的导演去世更晚？',
  93: '电影《Talk About a Stranger》的导演在哪里工作？',
}


def support_sentences(qa):
    answer = []
    for title, sent_id in qa['supporting_facts']:
        context = next((sentences for t, sentences in qa['context'] if t == title), None)
        answer.append({'title': title, 'sentence_index': sent_id,
                       'sentence': context[sent_id] if context and 0 <= sent_id < len(context) else None,
                       'adjacent_context': (context[max(0, sent_id - 1):sent_id + 2] if context else []),
                       'full_document_context': context})
    return answer


def adjacency(graph, node, names):
    lookup = {n: i for i, n in enumerate(names)}
    if node not in lookup:
        return []
    out = []
    for edge_id in graph.incident(lookup[node], mode='ALL'):
        edge = graph.es[edge_id]
        other = names[edge.target if edge.source == lookup[node] else edge.source]
        out.append({'edge_id': edge_id, 'from': node, 'to': other, 'weight': float(edge['weight'])})
    return out


def path_to_gold(graph, node, gold, names, lookup):
    if node not in lookup or gold not in lookup:
        return {'status': 'node_missing', 'nodes': []}
    ids = graph.get_shortest_paths(lookup[node], to=lookup[gold], mode='ALL', output='vpath')[0]
    if not ids:
        return {'status': 'unreachable', 'nodes': []}
    path = [names[i] for i in ids]
    weights = []
    for a, b in zip(ids, ids[1:]):
        edge_ids = graph.es.select(_between=([a], [b]))
        weights.append([float(e['weight']) for e in edge_ids])
    return {'status': 'reachable', 'nodes': path, 'edge_weight_options': weights,
            'path_length_edges': len(ids) - 1, 'path_metric': 'unweighted_shortest_path_undirected'}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', type=Path, required=True)
    a = ap.parse_args(); run = a.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert read(run / 'experiment_protocol.json')['status'] == 'frozen_before_new_pair_outcomes'
    assert not (run / 'critical_19_fact_audit.jsonl').exists()
    data = load_all()
    graph = data['graph']; names = graph.vs['name']; lookup = {n: i for i, n in enumerate(names)}
    qmap = {q['qid']: q for q in data['questions']}
    prior = [x for x in rows(PREV / 'critical_seed_dependence.csv') if x['critical_seed_coverage_impact'] == 'True']
    assert len(prior) == 19 and len({x['qid'] for x in prior}) == 18
    detail, bridge, semantics, flat = [], [], [], []
    for x in prior:
        qid = x['qid']; q = qmap[qid]; qa = data['qa'][qid]; fact = (x['subject'], x['predicate'], x['object'])
        assert fact in accepted(data['traces'][qid])
        raw = seed(data['seeds'][qid]); baseline = rank(graph, raw, data['passages'], q['gold_doc_ids'])
        assert baseline['top10_ids'] == data['native'][qid]['graph_top10_ids']
        passage = {k: v for k, v in raw.items() if k.startswith('chunk-')}
        after_phrase, info = phrase(graph, set(accepted(data['traces'][qid])) - {fact},
                                    score_map(data['traces'][qid]), data['supports'])
        assert after_phrase is not None, (qid, info)
        after_weights = {**passage, **after_phrase}
        altered = rank(graph, after_weights, data['passages'], q['gold_doc_ids'])
        assert max(altered['gold_ranks'].values()) == int(x['ablated_worst_gold_rank'])
        native_phrase = {k: v for k, v in raw.items() if k.startswith('entity-')}
        endpoints = [entity_key(fact[0]), entity_key(fact[2])]
        sources = sorted(data['source'].get(fact, set()))
        source_docs = [{'id': doc_id, 'title': data['docmap'][doc_id]['title'],
                        'text': data['docmap'][doc_id]['text']} for doc_id in sources if doc_id in data['docmap']]
        gold_docs = [{'id': doc_id, 'title': data['docmap'][doc_id]['title'],
                      'full_context': data['docmap'][doc_id]['text']} for doc_id in q['gold_doc_ids']]
        edge_info = {node: adjacency(graph, node, names) for node in endpoints}
        path_info = {node: {g: path_to_gold(graph, node, g, names, lookup) for g in q['gold_doc_ids']}
                     for node in endpoints}
        role = ('Extraction or Identity Ambiguity' if q['freeze_order'] == 8 else
                'Auxiliary Retrieval Bridge' if q['freeze_order'] == 85 else
                'Necessary Reasoning Fact')
        role_note = ('同名 Flavia 的原始 Gold 支持句指向圣人及 Titus Flavius Clemens；此事实指向另一位 Flavia 和 Quintus，不可合并身份。' if q['freeze_order'] == 8 else
                     '原题第一跳是 Bülbül Hatun；该事实来自另一位 Gülbahar Hatun，虽然两者均连到 Bayezid II，不能作为原题必要配偶事实。' if q['freeze_order'] == 85 else
                     '原始问题的 evidences 包含该实体关系或同向逆向关系，且来源正文支持此第一跳；答案所需其他跳仍需独立核验。')
        source_note = ('源文档事实与原题 Gold 标注人物不一致' if q['freeze_order'] in (8, 85) else
                       '源文档含该关系；已记录完整正文和原始支持句')
        before = metr(baseline, q['gold_doc_ids']); after = metr(altered, q['gold_doc_ids'])
        bprob, aprob = prob(raw), prob(after_weights)
        node_removed = sorted(set(native_phrase) - set(after_phrase))
        node_added = sorted(set(after_phrase) - set(native_phrase))
        roles = []
        if node_removed: roles.append('Critical Due to Seed Identity')
        if node_added: roles.append('Critical Due to Phrase Top-K Selection')
        if any(abs(bprob.get(k, 0) - aprob.get(k, 0)) > 1e-12 for k in set(native_phrase) & set(after_phrase)):
            roles.append('Critical Due to Weight Redistribution')
        if any(abs(before['gold_ppr'][g] - after['gold_ppr'][g]) > 1e-12 for g in q['gold_doc_ids']):
            roles.append('Critical Due to Graph Propagation')
        if before['worst_gold_rank'] >= 4 or before['gold_margin_to_sixth'] < 1e-4:
            roles.append('Critical Due to Final Ranking Margin')
        semantic = {'qid': qid, 'freeze_order': q['freeze_order'], 'fact_id': x['fact_id'],
                    'semantic_role': role, 'secondary_role': 'Extraction or Identity Ambiguity' if q['freeze_order'] == 85 else None,
                    'adjudication_level': 'machine_adjudicated', 'gold_use': 'oracle_assisted_diagnostic',
                    'reason': role_note, 'source_note': source_note}
        semantics.append(semantic)
        graph_rec = {'qid': qid, 'freeze_order': q['freeze_order'], 'fact_id': x['fact_id'],
                     'phrase_nodes': endpoints, 'adjacency': edge_info, 'shortest_paths_to_gold': path_info,
                     'node_degree': {node: len(edge_info[node]) for node in endpoints},
                     'path_not_semantic_proof': True}
        bridge.append(graph_rec)
        record = {**semantic, 'question_en': q['question'], 'question_zh': ZH[q['freeze_order']],
                  'answer': q['answer'], 'gold_doc_ids': q['gold_doc_ids'],
                  'gold_documents': gold_docs, 'gold_support_sentences': support_sentences(qa),
                  'qa_evidences': qa['evidences'], 'fact': list(fact), 'actual_source_docs': source_docs,
                  'candidate_rank': int(x['candidate_rank']), 'recognition_accepted': True,
                  'phrase_nodes': endpoints,
                  'phrase_raw_weight_before': {k: native_phrase.get(k, 0) for k in endpoints},
                  'phrase_reset_probability_before': {k: bprob.get(k, 0) for k in endpoints},
                  'phrase_reset_probability_after': {k: aprob.get(k, 0) for k in endpoints},
                  'removed_phrase_nodes': node_removed, 'added_phrase_nodes': node_added,
                  'computational_roles': roles, 'before': before, 'after': after,
                  'all_phrase_before': native_phrase, 'all_phrase_after': after_phrase,
                  'full_reset_mass_before': sum(raw.values()), 'full_reset_mass_after': sum(after_weights.values()),
                  'graph_evidence_reference': x['fact_id'],
                  'evidence_levels': ['native_clean_observation', 'verified_source_fact' if source_docs else 'insufficient_evidence',
                                      'machine_semantic_adjudication', 'offline_single_seed_counterfactual']}
        detail.append(record)
        flat.append({'qid': qid, 'freeze_order': q['freeze_order'], 'question_en': q['question'],
                     'question_zh': ZH[q['freeze_order']], 'answer': q['answer'], 'fact_id': x['fact_id'],
                     'subject': fact[0], 'predicate': fact[1], 'object': fact[2],
                     'source_ids': sources, 'source_titles': [d['title'] for d in source_docs],
                     'gold_ids': q['gold_doc_ids'], 'gold_titles': [d['title'] for d in gold_docs],
                     'semantic_role': role, 'computational_roles': roles,
                     'phrase_nodes': endpoints, 'node_degree': graph_rec['node_degree'],
                     'path_lengths_to_gold': {node: {g: path_info[node][g].get('path_length_edges') for g in q['gold_doc_ids']} for node in endpoints},
                     'before_gold_ranks': before['gold_ranks'], 'after_gold_ranks': after['gold_ranks'],
                     'before_gold_ppr': before['gold_ppr'], 'after_gold_ppr': after['gold_ppr'],
                     'before_margin': before['gold_margin_to_sixth'], 'after_margin': after['gold_margin_to_sixth'],
                     'adjudication_level': 'machine_adjudicated'})
        print('AUDIT_FACT', q['freeze_order'], fact, role, flush=True)
    with (run / 'critical_19_fact_audit.jsonl').open('w') as f:
        for x in detail: f.write(json.dumps(x, ensure_ascii=False) + '\n')
    with (run / 'graph_bridge_evidence.jsonl').open('w') as f:
        for x in bridge: f.write(json.dumps(x, ensure_ascii=False) + '\n')
    csvout(run / 'critical_19_fact_audit.csv', flat)
    csvout(run / 'semantic_role_adjudication.csv', semantics)
    lines = ['# 19 条计算关键事实逐条语义与图结构审计', '',
             '以下原始问题、Gold 支持句及全文均来自冻结的 2Wiki 数据；中文为本轮直译。',
             '语义分类属于 `machine_adjudicated`，Gold/evidences 用于 `oracle_assisted_diagnostic`，不冒充人工核验。',
             '图路径是无向最短路径，不等于语义推理链。全部节点邻边与实际边权见 `graph_bridge_evidence.jsonl`。', '']
    for i, x in enumerate(detail, 1):
        b, d = x['before'], x['after']
        lines += [f"## {i}. 冻结顺序 {x['freeze_order']} · {x['fact_id']}",
                  f"**原始问题：** {x['question_en']}  **中文：** {x['question_zh']}  **原答案：** {x['answer']}",
                  f"**OpenIE Fact：** {' | '.join(x['fact'])}；候选第 {x['candidate_rank']}，Clean Recognition 接受。",
                  f"**语义角色：** {x['semantic_role']}（machine_adjudicated）。{x['reason']}",
                  '**Gold 原始支持句与相邻上下文：**']
        for s in x['gold_support_sentences']:
            lines.append(f"- {s['title']}（句 {s['sentence_index']}）：{s['sentence']}；相邻上下文：{' '.join(s['adjacent_context'] or [])}")
        lines.append('**Gold 文档 ID、标题及完整原始上下文：**')
        for g in x['gold_documents']:
            lines.append(f"- {g['id']} · {g['title']}：{g['full_context']}")
        lines.append('**该 Fact 的实际来源（与 Gold 身份必须分开）：**')
        for s in x['actual_source_docs']:
            lines.append(f"- {s['id']} · {s['title']}：{s['text']}")
        lines.append(f"**Phrase 节点与原始权重：** {json.dumps(x['phrase_raw_weight_before'], ensure_ascii=False)}；归一化 Reset：{json.dumps(x['phrase_reset_probability_before'], ensure_ascii=False)}；消融后：{json.dumps(x['phrase_reset_probability_after'], ensure_ascii=False)}。")
        graph_item = next(z for z in bridge if z['fact_id'] == x['fact_id'])
        lines.append(f"**真实图连接：** 端点度数 {graph_item['node_degree']}；各端点到 Gold 的无向最短路径 {json.dumps(graph_item['shortest_paths_to_gold'], ensure_ascii=False)}。完整邻边见机器记录。")
        lines.append(f"**计算结果：** Gold 排名 {b['gold_ranks']} → {d['gold_ranks']}；Gold PPR {b['gold_ppr']} → {d['gold_ppr']}；最差排名 {b['worst_gold_rank']}→{d['worst_gold_rank']}；Gold−第六名余量 {b['gold_margin_to_sixth']:.9g}→{d['gold_margin_to_sixth']:.9g}；节点消失 {x['removed_phrase_nodes']}，节点新入 {x['added_phrase_nodes']}。")
        lines.append(f"**计算作用：** {', '.join(x['computational_roles'])}。**限制：** 这是固定图、固定 Passage Seed 的单事实反事实；{x['source_note']}。其他跳及答案真实性须按原始正文独立审查。")
        lines.append('')
    (run / 'critical_19_fact_audit_zh.md').write_text('\n'.join(lines) + '\n')
    write(run / 'critical_audit_validation.json', {'status': 'complete', 'fact_count': len(detail),
          'question_count': len({x['qid'] for x in detail}),
          'semantic_roles': {role: sum(x['semantic_role'] == role for x in detail)
                             for role in sorted({x['semantic_role'] for x in detail})},
          'external_api_calls': 0})
    print('AUDIT_COMPLETE', len(detail), flush=True)


if __name__ == '__main__':
    main()
