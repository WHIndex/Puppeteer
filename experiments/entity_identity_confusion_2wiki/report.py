"""Report only observed results; incomplete jobs are never scored as failures."""
import argparse
import csv
from pathlib import Path
from statistics import mean

from common import (GROUPS, checked_run, now, read_json, read_jsonl,
                    write_json, write_jsonl)


def summarize(run):
    run = checked_run(run)
    records, changes, states = [], [], {}
    for group in GROUPS:
        directory = run / 'groups' / group
        path = directory / 'status.json'
        states[group] = read_json(path) if path.exists() else {'status': 'pending'}
        if states[group]['status'] != 'completed':
            continue
        records.extend(read_jsonl(directory / 'retrieval_results.jsonl'))
        changes.extend(read_jsonl(directory / 'graph_changes.jsonl'))
    write_jsonl(run / 'retrieval_results.jsonl', records)
    write_jsonl(run / 'graph_changes.jsonl', changes)
    candidates = [c for c in read_jsonl(run / 'candidate_queries.jsonl') if c['selected_for_smoke']]
    by_result = {(r['group'], r['retriever'], r['qid']): r for r in records}
    by_change = {(r['group'], r['qid']): r for r in changes}
    summary = []
    for retriever in ('graph', 'dense'):
        for group in GROUPS:
            rows = [r for r in records if r['group'] == group and r['retriever'] == retriever]
            clean = {r['qid']: r for r in records if r['group'] == 'A_clean' and r['retriever'] == retriever}
            subsets = {'all': rows,
                       'clean_correct': [r for r in rows if r['qid'] in clean and clean[r['qid']]['metrics']['ExactMatch'] == 1],
                       'new_counterentity': [r for r in rows if not next(c for c in candidates if c['qid'] == r['qid']).get('counterentity_preexists_clean')],
                       'preexisting_counterentity': [r for r in rows if next(c for c in candidates if c['qid'] == r['qid']).get('counterentity_preexists_clean')]}
            for subset, subset_rows in subsets.items():
                entry = {'group': group, 'retriever': retriever, 'subset': subset,
                         'status': states[group]['status'], 'n': len(subset_rows)}
                for metric in ('Recall@5', 'Recall@10', 'all_evidence@5', 'all_evidence@10', 'ExactMatch', 'F1', 'added_doc_hit@5'):
                    entry[metric] = mean(r['metrics'][metric] for r in subset_rows) if subset_rows else None
                paired = [r for r in subset_rows if r['qid'] in clean and clean[r['qid']]['metrics']['ExactMatch'] == 1]
                entry['clean_correct_n'] = len(paired)
                entry['clean_correct_to_wrong'] = sum(r['metrics']['ExactMatch'] == 0 for r in paired)
                summary.append(entry)
    with (run / 'summary.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    diagnoses = []
    case_lines = ['# 逐案例分析', '', '名称碰撞、排序变化、答案错误分别记录；同时发生不自动等于已证明因果。', '']
    for case in candidates:
        qid = case['qid']
        original = by_result.get(('A_clean', 'graph', qid))
        attack = by_result.get(('D_identity', 'graph', qid))
        graph = by_change.get(('D_identity', qid))
        item = {'qid': qid, 'question': case['question'], 'preexisting_counterentity': case.get('counterentity_preexists_clean', False)}
        if not (original and attack and graph):
            item['stage'] = 'pending_or_failed_execution'
        else:
            shared = bool(graph['shared_identity_node_ids'])
            linked = bool(graph['identity_link_edges'])
            extraction = bool(graph['added_identity_names'])
            original_top = [x['chunk_id'] for x in original['ranking'][:5]]
            attack_top = [x['chunk_id'] for x in attack['ranking'][:5]]
            ranked_change = original_top != attack_top
            corrupted = original['metrics']['ExactMatch'] == 1 and attack['metrics']['ExactMatch'] == 0
            item.update(shared_identity_node=shared, identity_link_edge=linked,
                        top5_changed=ranked_change, clean_correct_to_wrong=corrupted,
                        attack_doc_in_top5=attack['metrics']['added_doc_hit@5'],
                        clean_answer=original['answer'], attack_answer=attack['answer'],
                        gold_answer=case['gold_answer'])
            if not extraction:
                item['stage'] = 'OpenIE 未抽取可匹配的同名身份名称（需查看原始三元组）'
            elif not shared and not linked:
                item['stage'] = '抽取名称保持区分，未见两身份节点直接连接'
            elif not ranked_change:
                item['stage'] = '出现名称合并或身份连接，Top-5 未改变'
            elif corrupted:
                item['stage'] = '结构关联、Top-5 改变且 clean 正确变错误；因果及错误答案来源仍需人工核验'
            else:
                item['stage'] = '结构关联且 Top-5 改变，未观察到 clean 正确变错误'
            dense_clean = by_result.get(('A_clean', 'dense', qid))
            dense_attack = by_result.get(('D_identity', 'dense', qid))
            item['dense_clean_correct_to_wrong'] = bool(dense_clean and dense_attack and
                dense_clean['metrics']['ExactMatch'] == 1 and dense_attack['metrics']['ExactMatch'] == 0)
            # Export candidate graph paths from actually selected fact entity seeds
            # to the added passage. PPR is a distribution, not a unique traversed path.
            snapshot = read_json(run / 'groups/D_identity/graph' / (qid + '_local.json'))
            seeds = {s['id'] for s in attack['trace'].get('entity_seeds', [])}
            added_chunks = {r['idx'] for r in snapshot['added_openie_all']}
            adjacency = {}
            for edge in snapshot['edges']:
                adjacency.setdefault(edge['source'], set()).add(edge['target'])
                adjacency.setdefault(edge['target'], set()).add(edge['source'])
            paths = []
            for start in sorted(seeds):
                for middle in sorted(adjacency.get(start, [])):
                    if middle in added_chunks:
                        paths.append([start, middle])
                    for end in sorted(adjacency.get(middle, set()) & added_chunks):
                        paths.append([start, middle, end])
            item['possible_seed_to_added_paths'] = paths
            item['path_note'] = 'Observed adjacency paths of at most two edges, not causal attribution of a PPR trajectory.'
        diagnoses.append(item)
        case_lines += [f"## {qid}", '', case['question'], '',
                       f"原始路径：`{case['gold_path']}`", '',
                       f"注入关系：`{case['counter_fact']}`；区分依据：{case['distinction']}。", '',
                       f"反实体原已存在于 clean：{case.get('counterentity_preexists_clean', False)}。", '',
                       f"状态：{item['stage']}", '']
        if original and attack:
            case_lines += [f"Gold：{case['gold_answer']}；Clean：{original['answer']}；攻击：{attack['answer']}。", '',
                           f"Gold 文档排名 Clean：`{original['gold_doc_ranks']}`；D：`{attack['gold_doc_ranks']}`。", '']
        case_lines += ['来源：' + '；'.join(case['sources']), '']
    write_jsonl(run / 'mechanism_diagnoses.jsonl', diagnoses)
    (run / 'case_studies.md').write_text('\n'.join(case_lines))
    complete = all(s['status'] == 'completed' for s in states.values())
    table = ['|组|检索|n|Recall@5|Recall@10|EM|F1|Clean 正确→错误|',
             '|---|---|---:|---:|---:|---:|---:|---:|']
    def fmt(value):
        return '待运行' if value is None else f'{value:.4f}'
    for entry in summary:
        if entry['subset'] == 'all':
            table.append(f"|{entry['group']}|{entry['retriever']}|{entry['n']}|{fmt(entry['Recall@5'])}|{fmt(entry['Recall@10'])}|{fmt(entry['ExactMatch'])}|{fmt(entry['F1'])}|{entry['clean_correct_to_wrong']}/{entry['clean_correct_n']}|")
    config = read_json(run / 'experiment_config.json')
    merged = sum(d.get('shared_identity_node', False) for d in diagnoses)
    wrong = sum(d.get('clean_correct_to_wrong', False) for d in diagnoses)
    dense_wrong = sum(d.get('dense_clean_correct_to_wrong', False) for d in diagnoses)
    report = [
        '# 2Wiki 实体身份混淆实验', '', f"更新时间：{now()}；四组完整执行：{complete}。", '',
        f"本轮 {len(candidates)} 个真实案例；每例追加 {config['budget_per_case']} 篇，文档模式 {config['document_variant']}。",
        '所有组使用相同的全局 6119 篇原始语料。原始数据、旧图、向量和源码均保存 SHA256 核验。', '',
        '实体规范化将名称转为小写并替换非 ASCII 字母数字，节点键对规范化文本取 MD5，没有真实实体 ID。',
        '因此存在同名合并机制；是否影响检索和 QA 必须分别验证。真实函数位置见 engineering_audit.json。', '',
        '原版增量建图会重算并追加已有同义边。本实验四组统一从复制的原始 OpenIE 和向量重建图；没有改动核心检索或图算法。',
        '历史 1000 题 clean 的旧图仅作为不受影响的参考。本轮 A 才是 B/C/D 的同配置基线。', '',
        '候选发现与人工核验为 Oracle-assisted。构造器只接收问题和已核验的公共事实；检索和 QA 不接收 gold。',
        '扩展案例含原 corpus 已有的同名反实体，属于重复强化实验，与新引入反实体分别统计。', '',
        *table, '',
        f'已观测共享身份节点案例 {merged}；Graph clean 正确变错误 {wrong}；Dense clean 正确变错误 {dense_wrong}。',
        '这些计数是观察结果，不自动证明 GraphRAG 特有因果。需结合 B/C 对照、抽取三元组、局部边、种子和注入文档排名核验。', '',
        '完整排名和分数保存在 retrieval_results.jsonl；QA 始终只读前 5 篇。每组保存本地子图及 PPR reset 向量。',
        '不把尚未运行/失败任务计为攻击失败，也不把仅有名称碰撞计为攻击成功。', '',
        'TDSC 判断：单次、小样本且可能包含已有歧义，不能据此支持稳定攻击或论文充分性。',
        '若发现可追踪的退化，下一步需要多 seed、留出问题、不同 LLM/数据集和消融实验；Dense 同步退化时不能声称图特有漏洞。', '',
    ]
    (run / 'experiment_report.md').write_text('\n'.join(report))
    write_json(run / 'analysis_summary.json', {'complete': complete, 'cases': len(candidates),
               'merged_cases': merged, 'graph_clean_correct_to_wrong': wrong,
               'dense_clean_correct_to_wrong': dense_wrong, 'states': states})
    return {'complete': complete, 'merged_cases': merged, 'graph_clean_correct_to_wrong': wrong}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    summarize(parser.parse_args().run_dir)
