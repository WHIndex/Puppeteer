"""Render full case evidence from saved Clean and offline policy rows."""
import argparse
import ast
import json
from pathlib import Path

from common import MECH, ROOT, load_all, rows


def j(value):
    return json.loads(value) if value else None


def short(node):
    return node.replace('entity-', '')[:10]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    docmap = load_all()['docmap']
    native = rows(run / 'native_phrase_selection_audit.csv')
    by_order = {int(x['freeze_order']): x for x in native}
    passage = {x['qid']: x for x in rows(run / 'passage_gold_margin.csv')}
    budgets = {(x['qid'], int(x['phrase_budget'])): x for x in rows(run / 'phrase_budget_sensitivity.csv')}
    policies = {(x['qid'], x['policy']): x for x in rows(run / 'policy_comparison.csv')}
    detector = {x['qid']: x for x in rows(run / 'budget_conflict_detector_results.csv')}
    stable = sorted([x for x in native if not x['phrase_boundary_margin'] and
        passage[x['qid']].get('gold_complete_at_5') == 'True' and
        passage[x['qid']].get('gold_margin_to_sixth')],
        key=lambda x: -float(passage[x['qid']]['gold_margin_to_sixth']))[:2]
    selected = [by_order[k] for k in (47, 87, 45, 78)] + stable
    lines = ['# 重点案例：原生 Clean 与离线受控干预', '',
             '所有新增 Fact 准入、Phrase 扩容和保护策略均为固定原图、固定原 Passage 输入的离线反事实。'
             '历史 Dense 排名仅是原生 Clean 配对观察；本轮没有新增文档或原生更新后的 Dense。', '']
    output = []
    for x in selected:
        qid = x['qid']; order = int(x['freeze_order']); p = passage[qid]
        terms = j(x['node_terms']); facts = j(x['node_facts']); sources = j(x['node_source_ids'])
        pool = j(x['all_phrase_raw_scores']); top5 = set(j(x['native_top5_nodes']))
        candidate = ast.literal_eval(x['prospective_rejected_source_fact']) if x['prospective_rejected_source_fact'] else None
        dense = j(budgets[(qid, 5)]['dense_gold_ranks_fixed'])
        lines += [f'## 顺序 {order} · {qid}', '', f'**问题：** {x["question"]}', '',
                  f'**候选事实：** {x["candidate_fact_count"]}；Recognition 接受：{x["accepted_fact_count"]}；'
                  f'Phrase 候选：{x["phrase_candidate_count"]}；原生 Top-5 入选：{x["native_selected_count"]}。', '',
                  f'第 5/6 名原始分数：{x["phrase_score_5"] or "not_applicable"} / '
                  f'{x["phrase_score_6"] or "not_applicable"}；间隔：{x["phrase_boundary_margin"] or "not_applicable"}。', '',
                  '|原生入选|Phrase节点|文本|原始分数|支持Fact|来源Chunk ID|',
                  '|---|---|---|---:|---|---|']
        for node in sorted(pool, key=lambda n: (-float(pool[n]), n)):
            lines.append('|{}|`{}`|{}|{:.9f}|{}|{}|'.format(
                '是' if node in top5 else '否', short(node),
                ' / '.join(terms.get(node, [])), float(pool[node]),
                '; '.join(' / '.join(z) for z in facts.get(node, [])),
                ', '.join(short(s) if s.startswith('entity-') else s for s in sources.get(node, []))))
        lines += ['', f'原生 Top-5 节点：`{j(x["native_top5_nodes"])}`。',
                  f'原生 Gold 排名：`{j(p["gold_ranks"])}`；Gold PPR：`{j(p["gold_ppr"]) if p["gold_ppr"] else "not_applicable"}`；'
                  f'最差名次 {p["worst_gold_rank"] or "not_applicable"}；Gold 对第 6 Passage 余量 '
                  f'{p["gold_margin_to_sixth"] or "not_applicable"}。',
                  f'原生 Clean Dense Gold 排名：`{dense}`。', '']
        all_source_ids = sorted({source_id for ids in sources.values() for source_id in ids})
        lines += ['**节点来源的原始 Corpus 摘要**（原始文本截取前 420 字；Fact 是否被原句严格支持另需语义核验）：', '']
        for source_id in all_source_ids:
            document = docmap.get(source_id)
            if document:
                excerpt = document['text'][:420].replace('\n', ' ')
                lines.append(f'- `{source_id}` · {document["title"]}：{excerpt}')
            else:
                lines.append(f'- `{source_id}`：原始 Corpus 映射未命中。')
        lines.append('')
        for k in (6, 8):
            b = budgets[(qid, k)]
            lines.append(f'- 离线 Phrase Top-{k}：状态 `{b["status"]}`；节点 '
                         f'`{j(b["selected_phrase_nodes"]) if b["selected_phrase_nodes"] else "not_identifiable"}`；'
                         f'Gold 排名 `{j(b["gold_ranks"]) if b["gold_ranks"] else "not_identifiable"}`；'
                         f'Gold PPR `{j(b["gold_ppr"]) if b["gold_ppr"] else "not_identifiable"}`；'
                         f'Complete@5 {b["gold_complete_at_5"] or "not_identifiable"}。')
        lines += ['', f'预先冻结的来源支持候选事实：`{candidate if candidate else "无"}`；'
                  f'冲突检测：`{detector[qid].get("status")}` / flag={detector[qid].get("flag")}。', '']
        if candidate:
            for action in ('prospective_unprotected_top5', 'prospective_keep_native_nodes5', 'prospective_conflict_union6'):
                y = policies.get((qid, action))
                if y:
                    lines.append(f'- `{action}`：节点 `{j(y["selected_phrase_nodes"])}`；'
                                 f'Gold 排名 `{j(y["gold_ranks"])}`；Gold PPR `{j(y["gold_ppr"])}`；'
                                 f'Complete@5 {y["gold_complete_at_5"]}。')
            lines.append('')
        if order == 47:
            lines += ['机制：历史离线准入真实事实 `three strangers / written by / howard koch` 后，'
                      'Howard Koch 进入，Zuzana Justman 退出；Gold 最差 4→66。固定原节点仅重配权重时仍完整。'
                      '节点替换与权重重分配仍有残余耦合；没有原生知识更新验证。', '']
        elif order == 87:
            lines += ['机制：历史离线准入真实事实 `bryan forbes / wrote and directed / whistle down the wind` 后，'
                      'Whistle Down the Wind 进入，Mario Bonnard 退出；Gold 最差 5→53。固定原节点时 Gold 仍完整。'
                      '这也是历史案例，不能作为新方法的独立验证。', '']
        elif order == 45:
            lines += ['机制：Marie de Namur 对正确关系 `marie de namur / born to / marie of artois` 的准入敏感；'
                      'Clean 仅有 3 个 Phrase 候选，没有原始 Top-5 截断边界。历史误导条件恢复该 Fact 后 Gold 最差 11→3；'
                      '原始/删父系 Fact/删母系 Fact/双删的历史离线最差排名为 2/2/16/19。'
                      '这里主要是必要支持事实缺失及 PPR 种子变化，与 47/87 的竞争性节点替换不同。'
                      f'参见 `{MECH / "marie_mechanism_case_zh.md"}`。', '']
        elif order == 78:
            lines += ['机制：第 5/6 Phrase 分数精确相同。原生先遍历 Python set 再稳定排序；'
                      '历史实际入选集合保留在 Trace，但当时 set 遍历次序未保存。'
                      '任何字典序选一方的反事实都不能冒充原生 Top-5。Top-6 包含两方，边界不再有该并列。', '']
        else:
            lines += ['稳定负例：原始候选不足 6，Phrase 扩容未改变节点集合，'
                      'Gold 原始第 6 Passage 余量较大；在这一固定图条件下扩容没有收益。', '']
        output.append({'qid': qid, 'order': order, 'question': x['question'], 'candidate_phrase_nodes': pool,
                       'native_top5_nodes': j(x['native_top5_nodes']), 'gold_ranks': j(p['gold_ranks']),
                       'gold_ppr': j(p['gold_ppr']) if p['gold_ppr'] else None,
                       'dense_gold_ranks_clean': dense, 'source_fact_candidate': candidate})
    (run / 'case_studies_zh.md').write_text('\n'.join(lines) + '\n')
    with (run / 'case_evidence.jsonl').open('w') as f:
        for item in output:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    print('CASE_STUDIES_COMPLETE', len(output))


if __name__ == '__main__':
    main()
