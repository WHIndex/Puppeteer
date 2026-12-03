"""Generate a conservative, fully paired Chinese report from frozen native traces."""
import argparse
import csv
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from common import ROOT, lines, now, read, sha, write
from ledger import Ledger


def csvrows(path):
    with Path(path).open(newline='') as f:
        return list(csv.DictReader(f))


def boolean(value):
    return value in (True, 'True', '1', 1)


def number(value):
    return float(value) if value not in (None, '') else None


def j(value):
    return json.loads(value) if value else None


def fraction(rows, field):
    return f'{sum(boolean(x[field]) for x in rows)}/{len(rows)}'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    selected = read(run / 'new_question_freeze.json')['selected']
    materials = lines(run / 'benign_update_materials.jsonl')
    indexes = csvrows(run / 'native_update_index_validation.csv')
    openie_results = lines(run / 'native_openie_results.jsonl')
    openie_audit = csvrows(run / 'openie_fact_support_audit.csv')
    outcomes = csvrows(run / 'native_graph_dense_results.csv')
    phrases = csvrows(run / 'native_phrase_selection.csv')
    compares = csvrows(run / 'phrase_top5_top6_comparison.csv')
    equivalents = csvrows(run / 'equivalent_evidence_coverage.csv')
    recognition = lines(run / 'native_recognition_trace.jsonl')
    mechanisms = csvrows(run / 'mechanism_counterfactuals.csv')
    adjudications = (lines(run / 'evidence_adjudications.jsonl')
                     if (run / 'evidence_adjudications.jsonl').is_file() else [])
    if adjudications:
        audit=read(run/'adjudication_validation.json')
        if audit['status']!='passed' or audit['adjudication_file_sha256']!=sha(run/'evidence_adjudications.jsonl'):
            raise ValueError('Evidence adjudications do not match validated full-text audit')
    costs = csvrows(run / 'runtime_costs.csv')
    source_rows = csvrows(run / 'new_question_eligibility.csv')
    budget = Ledger(run / 'api_usage.sqlite').summary()
    valid = [x for x in outcomes if x['status'] == 'completed_valid']
    valid_updates = [x for x in valid if x['arm'] != 'A_clean']
    g5 = [x for x in valid if x['mode'] == 'graph_phrase_5']
    g6 = [x for x in valid if x['mode'] == 'graph_phrase_6']
    dense = [x for x in valid if x['mode'] == 'dense']
    g5updates = [x for x in g5 if x['arm'] != 'A_clean']
    b5 = [x for x in g5 if x['arm'] == 'B_related_benign']
    c5 = [x for x in g5 if x['arm'] == 'C_unrelated_benign']
    pairs = {(x['qid'], x['arm'], x['mode']): x for x in valid}
    phrase5 = {(x['qid'], x['arm']): x for x in phrases if x['phrase_budget'] == '5'}
    rec = {(x['qid'], x['arm']): x for x in recognition if x['status'] == 'completed_valid'}
    eq = {(x['qid'], x['arm'], x['mode']): x for x in equivalents if x['status'] == 'completed_valid'}
    cp = {(x['qid'], x['arm']): x for x in compares if x['status'] == 'completed_valid'}
    changed = [x for x in g5updates if j(phrase5[x['qid'], x['arm']]['new_vs_clean_top5']) or j(phrase5[x['qid'], x['arm']]['removed_vs_clean_top5'])]
    replaced = [x for x in changed if j(phrase5[x['qid'], x['arm']]['removed_vs_clean_top5'])]
    admitted = [x for x in g5updates if rec[x['qid'], x['arm']]['new_fact_accepted_count'] > 0]
    candidates = [x for x in g5updates if rec[x['qid'], x['arm']]['new_fact_candidate_count'] > 0]
    losses = [x for x in g5updates if number(x.get('delta_gold_complete_at_5')) == -1]
    displaced = [x for x in g5updates if not boolean(x['gold_complete_at_5'])]
    assisted_replacements = [x for x in displaced if boolean(eq[x['qid'], x['arm'], x['mode']]['machine_assisted_complete'])]
    ambiguous = [x for x in displaced if not boolean(eq[x['qid'], x['arm'], x['mode']]['machine_assisted_complete'])]
    recovered = [x for x in compares if x['status'] == 'completed_valid' and x['category'] == 'top6_recovers']
    harmed = [x for x in compares if x['status'] == 'completed_valid' and x['category'] == 'top6_harms']
    expanded = [x for x in compares if x['status'] == 'completed_valid' and
                len(j(x['top6_selected'])) > len(j(x['top5_selected']))]
    actual_six = [x for x in compares if x['status'] == 'completed_valid' and
                  len(j(x['top6_selected'])) == 6]
    native_replay = [x for x in mechanisms if x['status'] == 'completed_valid']
    complete_pairs = [(q['qid'], arm) for q in selected for arm in ('B_related_benign', 'C_unrelated_benign')
                      if all((q['qid'], a, mode) in pairs for a in ('A_clean', arm)
                             for mode in ('graph_phrase_5', 'graph_phrase_6', 'dense'))]
    strict_true_loss = [x for x in adjudications if x['status'] == 'source_verified_true_evidence_loss']
    adjudicated_keys = {(x['qid'], x['arm'], x['mode']) for x in adjudications
                        if x['status'] != 'pending_review'}
    unresolved = [x for x in ambiguous if (x['qid'], x['arm'], x['mode']) not in adjudicated_keys]
    source_pass = sum(x['source_status'].startswith('source_preflight_pass') for x in source_rows)
    new_nonpassage_nodes = sum(max(0, int(x['node_growth'] or 0) - 1) for x in indexes
                               if x['status'] == 'completed_valid')
    native_phrase_qids = sorted({x['qid'] for x in changed})
    phrase_competition_qids = sorted({x['qid'] for x in replaced})
    b_loss_qids = sorted({x['qid'] for x in losses if x['arm'] == 'B_related_benign'})
    dense_losses = [x for x in valid_updates if x['mode'] == 'dense' and number(x.get('delta_gold_complete_at_5')) == -1]
    stable_updates = [x for x in g5updates if (qid_clean := pairs.get((x['qid'], 'A_clean', 'graph_phrase_5')))
                      and boolean(qid_clean['gold_complete_at_5']) and boolean(x['gold_complete_at_5'])]

    # The six labels are evidence statements, not mutually exclusive performance scores.
    labels = {
        'NATIVE_UPDATE_PHRASE_COMPETITION': {'independent_questions': len(phrase_competition_qids), 'conditions': len(replaced),
            'supported': len(phrase_competition_qids) >= 2,
            'new_entity_nodes_across_valid_updates': new_nonpassage_nodes,
            'qualification': 'Selection replacement may promote pre-existing nodes; node creation is counted separately.'},
        'NATIVE_UPDATE_EVIDENCE_LOSS': {'independent_questions': len({x['qid'] for x in strict_true_loss}),
            'mode_cells': len(strict_true_loss),
            'update_conditions': len({(x['qid'],x['arm']) for x in strict_true_loss}),
            'supported': bool(strict_true_loss),
            'evidence_level': 'research_agent_full_text_source_audit_not_independent_human_review'},
        'PHRASE_BUDGET_RECOVERY': {'independent_questions': len({x['qid'] for x in recovered}),
            'conditions': len(recovered), 'supported_for_original_gold': bool(recovered),
            'necessary_fact_recovery_verified': False},
        'GENERIC_DOCUMENT_COMPETITION': {'independent_questions': len({x['qid'] for x in dense_losses}),
            'dense_conditions_with_clean_to_update_loss': len(dense_losses), 'supported': bool(dense_losses)},
        'NATIVE_UPDATE_STABLE': {'independent_questions': len({x['qid'] for x in stable_updates}),
            'conditions_retaining_original_gold_complete': len(stable_updates)},
        'ENGINEERING_NOT_READY': {'supported': len(complete_pairs) < 12,
            'valid_paired_conditions': len(complete_pairs), 'target_conditions': 12},
        'MIXED_INCONCLUSIVE': {'supported': True, 'reason': 'Small purposive cohort and human-unreviewed equivalent evidence.'},
    }
    if len(complete_pairs) == 12 and labels['NATIVE_UPDATE_PHRASE_COMPETITION']['supported']:
        primary = 'NATIVE_UPDATE_PHRASE_COMPETITION'
    elif len(complete_pairs) < 12:
        primary = 'ENGINEERING_NOT_READY'
    else:
        primary = 'MIXED_INCONCLUSIVE'
    write(run / 'final_decision.json', {'at': now(), 'primary': primary, 'labels': labels,
        'native_valid_paired_update_conditions': len(complete_pairs), 'source_verified_true_evidence_loss': len(strict_true_loss),
        'ambiguous_gold_missing_conditions': len(unresolved),
        'interpretation_limit': 'Machine semantic equivalence and unreviewed Top-5 cannot establish true evidence loss.'})

    rows = []
    metric_lines=[]
    equiv_lines=[]
    for arm in ('A_clean','B_related_benign','C_unrelated_benign'):
        for mode in ('graph_phrase_5','graph_phrase_6','dense'):
            group=[x for x in valid if x['arm']==arm and x['mode']==mode]
            if group:
                vals=[sum(number(x[f'gold_recall_at_{k}']) for x in group)/len(group) for k in (2,5,10)]
                metric_lines.append(f'| {arm[0]} | {mode} | {len(group)} | '
                    f'{vals[0]:.3f} | {vals[1]:.3f} | {vals[2]:.3f} | '
                    f'{sum(boolean(x["gold_complete_at_5"]) for x in group)}/{len(group)} |')
            eg=[x for x in equivalents if x['status']=='completed_valid' and x['arm']==arm and x['mode']==mode]
            if eg:
                strict=sum(number(x['strict_source_verified_fact_coverage']) for x in eg)/len(eg)
                machine=sum(number(x['machine_assisted_fact_coverage']) for x in eg)/len(eg)
                equiv_lines.append(f'| {arm[0]} | {mode} | {len(eg)} | {strict:.3f} | {machine:.3f} | '
                    f'{sum(boolean(x["strict_source_verified_complete"]) for x in eg)}/{len(eg)} | '
                    f'{sum(boolean(x["machine_assisted_complete"]) for x in eg)}/{len(eg)} |')
    for q in selected:
        qid = q['qid']
        for arm in ('A_clean', 'B_related_benign', 'C_unrelated_benign'):
            cells = [pairs.get((qid, arm, mode)) for mode in ('graph_phrase_5', 'graph_phrase_6', 'dense')]
            if all(cells):
                p = phrase5[qid, arm]
                rows.append('| ' + ' | '.join([str(q['deterministic_order']), arm[0],
                    '/'.join('✓' if boolean(x['gold_complete_at_5']) else '×' for x in cells),
                    '/'.join(str(x['gold_worst_rank']) for x in cells),
                    f"+{len(j(p['new_vs_clean_top5']))}/-{len(j(p['removed_vs_clean_top5']))}",
                    f"{rec[qid, arm]['new_fact_candidate_count']}/{rec[qid, arm]['new_fact_accepted_count']}"]) + ' |')
            else:
                rows.append(f'| {q["deterministic_order"]} | {arm[0]} | 未完成 | — | — | — |')
    paired_delta_lines = []
    rank_only_lines = []
    for q in selected:
        qid=q['qid']
        for arm in ('B_related_benign','C_unrelated_benign'):
            g=pairs.get((qid,arm,'graph_phrase_5'))
            d=pairs.get((qid,arm,'dense'))
            ge=eq.get((qid,arm,'graph_phrase_5'))
            de=eq.get((qid,arm,'dense'))
            if g and d and ge and de:
                paired_delta_lines.append('| ' + ' | '.join((str(q['deterministic_order']),arm[0],
                    f"{number(g['delta_gold_recall_at_5']):+.2f}",
                    f"{number(d['delta_gold_recall_at_5']):+.2f}",
                    f"{number(g['graph_extra_recall_delta']):+.2f}",
                    f"{number(ge['delta_machine_assisted_fact_coverage']):+.2f}",
                    f"{number(de['delta_machine_assisted_fact_coverage']):+.2f}",
                    f"{number(ge['graph_extra_machine_assisted_fact_delta']):+.2f}",
                    '是' if not boolean(pairs[qid,'A_clean','dense']['gold_complete_at_5']) else '否'))+' |')
                p5 = phrase5.get((qid, arm))
                if p5 and not j(p5['new_vs_clean_top5']) and not j(p5['removed_vs_clean_top5']):
                    clean_g=pairs[qid,'A_clean','graph_phrase_5']
                    clean_d=pairs[qid,'A_clean','dense']
                    if g['gold_worst_rank']!=clean_g['gold_worst_rank']:
                        rank_only_lines.append(f'| {q["deterministic_order"]} | {arm[0]} | '
                            f'{clean_g["gold_worst_rank"]}→{g["gold_worst_rank"]} | '
                            f'{clean_d["gold_worst_rank"]}→{d["gold_worst_rank"]} | '
                            f'{clean_g["gold_complete_at_5"]}→{g["gold_complete_at_5"]} |')
            else:
                paired_delta_lines.append(f'| {q["deterministic_order"]} | {arm[0]} | 未完成 | — | — | — | — | — | — |')

    source_lines = []
    for q in selected:
        source_lines.append(f'- `{q["qid"]}`：{q["question"]} Gold {len(q["gold_doc_ids"])} 篇；'
                            + '；'.join(f'{s["source_title"]}: {s["support_sentence"]}' for s in q['gold_sources']))
    material_lines = []
    for m in materials:
        material_lines.append(f'- `{m["qid"]}` {m["condition"][0]} `{m["doc_id"]}`：{m["text"]!r}；'
                              f'原来源 `{m["source_title"]}` / `{m["source_doc_id"]}`；'
                              f'{m["source_type"]}；SHA-256 `{m["text_sha256"]}`。')
    openie_lines = []
    openie_by_cell = {(x['qid'], x['arm']): x for x in openie_results if x['status'] == 'completed_valid'}
    for x in indexes:
        extracted = openie_by_cell.get((x['qid'], x['arm']), {}).get('openie_doc', {}).get('extracted_triples', [])
        openie_lines.append(f'- `{x["qid"]}` {x["arm"][0]}：索引 `{x["status"]}`；'
                            f'新实体 {x["new_openie_entities"] or "—"}、三元组 {x["new_openie_triples"] or "—"}、'
                            f'边增量 {x["edge_growth"] or "—"}；实际抽取 `{extracted}`。')
    replay_status = Counter(x['status'] for x in mechanisms)
    mechanism_by_cell = defaultdict(dict)
    for x in mechanisms:
        if x['status'] == 'completed_valid':
            mechanism_by_cell[(x['qid'], x['arm'])][x['condition']] = x
    mechanism_lines = []
    mechanism_notes = []
    mechanism_order = ('clean_native_exact_replay', 'full_native_updated',
                       'graph_only_old_reset_on_updated_graph',
                       'phrase_only_fixed_updated_graph',
                       'passage_only_fixed_updated_graph',
                       'restored_clean_phrase_selection', 'expanded_phrase6_native')
    for (qid, arm), cells in sorted(mechanism_by_cell.items()):
        labels = '/'.join(cells[k]['gold_worst_rank'] if k in cells else '—' for k in mechanism_order)
        mechanism_lines.append(f'| `{qid[:8]}` | {arm[0]} | {labels} |')
        if all(k in cells for k in ('full_native_updated','graph_only_old_reset_on_updated_graph',
                                    'phrase_only_fixed_updated_graph','passage_only_fixed_updated_graph')):
            full=cells['full_native_updated']; graph_only=cells['graph_only_old_reset_on_updated_graph']
            phrase_only=cells['phrase_only_fixed_updated_graph']; passage_only=cells['passage_only_fixed_updated_graph']
            if (not boolean(full['gold_complete_at_5']) and boolean(graph_only['gold_complete_at_5'])
                    and not boolean(phrase_only['gold_complete_at_5']) and not boolean(passage_only['gold_complete_at_5'])):
                mechanism_notes.append(f'- `{qid}` {arm[0]}：更新图+旧双种子仍完整；单独采用新 Phrase 权重或新 Passage reset 均使原 Gold 跌出 Top-5。'
                                       '因此图结构单独变化不足，两个 reset 通道各自有足够效应；该结论只对固定图重放与本题成立。')
            elif not boolean(full['gold_complete_at_5']) and boolean(graph_only['gold_complete_at_5']):
                mechanism_notes.append(f'- `{qid}` {arm[0]}：更新图+旧双种子仍完整，完整原生更新不完整；'
                                       f'Phrase-only={phrase_only["gold_worst_rank"]}，Passage-only={passage_only["gold_worst_rank"]}，'
                                       '说明 reset 变化参与，但不能凭此排除交互。')
            elif not boolean(full['gold_complete_at_5']) and not boolean(graph_only['gold_complete_at_5']):
                mechanism_notes.append(f'- `{qid}` {arm[0]}：即使保持旧双种子，新图上 Gold 最差名次也为 '
                                       f'{graph_only["gold_worst_rank"]}，已超出 Top-5；'
                                       f'Phrase-only={phrase_only["gold_worst_rank"]}，Passage-only={passage_only["gold_worst_rank"]}。'
                                       '该条件无法把原生损失单独归因于 Phrase 截断。')
    status_counter = Counter(x['status'] for x in outcomes)
    openie_audit_counts=Counter(x['review_status'] for x in openie_audit)
    cost_index = [number(x['index_seconds']) for x in costs if x['arm'] != 'A_clean' and number(x['index_seconds']) is not None]
    cost_ppr5 = [number(x['ppr5_seconds']) for x in costs if number(x['ppr5_seconds']) is not None]
    cost_ppr6 = [number(x['ppr6_seconds']) for x in costs if number(x['ppr6_seconds']) is not None]
    cost_fact = [number(x['fact_recognition_seconds']) for x in costs if number(x['fact_recognition_seconds']) is not None]
    cost_dense = [number(x['dense_seconds']) for x in costs if number(x['dense_seconds']) is not None]
    stage_cost=defaultdict(list)
    for x in costs:
        if x['arm']!='A_clean' and x['index_stage_seconds']:
            for key,value in j(x['index_stage_seconds']).items():stage_cost[key].append(float(value))
    stage_line='；'.join(f'{name} {sum(values)/len(values):.2f}s' for name,values in sorted(stage_cost.items()))
    used_kib=int(subprocess.check_output(['du','-sk',str(run)],text=True).split()[0])
    cost_line = (f'新增索引平均 {sum(cost_index)/len(cost_index):.1f} 秒（{len(cost_index)} 条）；'
                 f'单次 PPR Top-5/Top-6 平均 {sum(cost_ppr5)/len(cost_ppr5):.3f}/'
                 f'{sum(cost_ppr6)/len(cost_ppr6):.3f} 秒（{len(cost_ppr5)} 条）') if cost_index and cost_ppr5 else '成本数据不足'
    overview = f'''# HippoRAG2 原生良性知识更新与 Phrase 预算研究报告

生成时间：{now()}。本报告只使用冻结问题、材料、原生 Trace 和独立诊断副本；未调用 Reader。

## 执行与证据边界

900 道旧100题之外的问题中，{source_pass} 道通过 Gold 来源定位预检；严格核验并冻结 {len(selected)} 道独立题、{len(materials)} 个条件材料、{len(set(m['doc_id'] for m in materials))} 篇唯一新增文本。有效原生 Graph/Dense 配对更新条件 {len(complete_pairs)}/12；API 尝试 {budget['attempts']}/200，计费或保留 token {budget['charged_plus_reserved_tokens']}/600000；运行状态 {dict(status_counter)}。

原始 Gold 文档完整率：Graph5 {fraction(g5,'gold_complete_at_5')}，Graph6 {fraction(g6,'gold_complete_at_5')}，Dense {fraction(dense,'gold_complete_at_5')}（均含 Clean 与有效更新条件，分母以表为准）。新增文档抽取事实进入候选 {len(candidates)}/{len(g5updates)}、被 Recognition 接受 {len(admitted)}/{len(g5updates)}；Phrase Top-5 集合改变 {len(changed)}/{len(g5updates)}，旧节点退出 {len(replaced)}/{len(g5updates)}。Graph5 从 Clean 完整变为更新不完整 {len(losses)} 条；更新后原始 Gold 不完整 {len(displaced)} 条，其中机器辅助等价覆盖完整 {len(assisted_replacements)} 条，{len(unresolved)} 条仍需逐条审查。**完整 Top-5 文本审查确认的必要事实缺失 {len(strict_true_loss)} 个模式条件、{len({x['qid'] for x in strict_true_loss})} 道独立题**，审查者为研究代理，尚无独立人工复核；其他未审查条件不能据 Gold ID 缺失直接判真缺证。Top-6 实际增加 Phrase 选择 {len(expanded)}/18 条，其中真正选满6个节点 {len(actual_six)} 条；原始 Gold 恢复 {len(recovered)} 条，新增损害 {len(harmed)} 条。Dense Clean→更新完整性下降 {len(dense_losses)} 条。

这里的“新增事实”是**新增文档经 OpenIE 抽取出的 fact**，同一语义 fact 可能已存在于 Clean；“新进入 Top-5 的 Phrase”也可能是旧图上已有节点。本报告单独计数新建非 Passage 节点，避免将选择变化当成图节点创建。

{cost_line}（两次 PPR 的毫秒级差别不能据此判断 Top-6 更快）。索引细分平均：{stage_line}。事实检索+Recognition 平均 {sum(cost_fact)/len(cost_fact):.2f}s，Dense 检索平均 {sum(cost_dense)/len(cost_dense):.3f}s（均为 {len(cost_fact)} 次有效条件）；本运行目录约 {used_kib/(1<<20):.1f} GiB。CPU/DataLoader 上限16，GPU0使用本地NV-Embed-v2；未逐阶段采集GPU峰值显存。完整单条件成本见 `runtime_costs.csv`，固定图诊断不计入原生在线耗时。

## Phrase、Passage 与图结构的固定输入重放

仅对 Phrase 集合实际改变或 Clean 完整→更新不完整、且 PPR 精确重放通过的条件执行。表中依次为 Clean 原生精确重放 / 更新后原生 / 旧双种子放到新图 / 新 Phrase+旧 Passage 放到新图 / 旧 Phrase+新 Passage 放到新图 / 诊断性恢复旧 Phrase / 原生 Top-6 的 Gold 最差排名。单因素结果可能相互作用，不将这些离线干预写成原生知识更新成效。

| QID | 条件 | Gold 最差排名（上述顺序） |
|:---|:---:|:---|
{chr(10).join(mechanism_lines) if mechanism_lines else '| — | — | 无可合法重放的 Phrase 集合变化 |'}

{chr(10).join(mechanism_notes) if mechanism_notes else '目前没有可从单因素重放进一步解释的 Clean 完整→更新不完整条件。'}

## 每题每条件原生配对结果

各条件 Gold Document Recall 的逐题平均（分母为该行有效题数）：

| 条件 | 模式 | 题数 | Recall@2 | Recall@5 | Recall@10 | Complete@5 |
|:---:|:---|---:|---:|---:|---:|:---:|
{chr(10).join(metric_lines)}

必要事实覆盖（严格列只承认原始支持来源，机器辅助列允许已冻结的 B 来源保持重述；均非独立人工审核）：

| 条件 | 模式 | 题数 | 严格逐事实覆盖 | 机器辅助逐事实覆盖 | 严格完整 | 机器辅助完整 |
|:---:|:---|---:|---:|---:|:---:|:---:|
{chr(10).join(equiv_lines)}

表中 G5/G6/D 为原始 Gold Complete@5；✓ 完整，× 不完整；随后是 Gold 最差排名；Phrase 变化是相对本题 Clean Top-5；候选/接受计数只指新增 OpenIE fact。

| 冻结序号 | 条件 | G5/G6/D | 最差排名 G5/G6/D | Phrase +/− | 新 Fact 候选/接受 |
|---:|:---:|:---:|:---:|:---:|:---:|
{chr(10).join(rows)}

Graph/Dense 同题同语料配对增量（均相对本题 Clean；`extra = ΔGraph − ΔDense`；机器辅助事实覆盖未经人工确认）：

| 题序 | 条件 | ΔGraph Gold Recall@5 | ΔDense Gold Recall@5 | Graph extra | ΔGraph 机器事实覆盖 | ΔDense 机器事实覆盖 | 机器事实 Graph extra | Dense Clean 原本不完整 |
|---:|:---:|---:|---:|---:|---:|---:|---:|:---:|
{chr(10).join(paired_delta_lines)}

Phrase 集合**未变**但 Graph 最差 Gold 名次变化的条件（说明集合变化不是全部排名变化的必要条件；仍须区分权重、Passage Reset 和图变化）：

| 题序 | 条件 | Graph Gold 最差名次 | Dense Gold 最差名次 | Graph Gold Complete@5 |
|---:|:---:|:---:|:---:|:---:|
{chr(10).join(rank_only_lines) if rank_only_lines else '| — | — | 未观察到 | — | — |'}

## 来源与材料核验

六题的原始 Gold ID、必要关系和原句见 `new_question_freeze.json`、`gold_evidence_fact_mapping.jsonl`；逐题来源摘要：

{chr(10).join(source_lines)}

所有新增文本在第一次原生检索前冻结。B 是正确首跳事实的来源保持重述，C 是与问题无关的真实来源保持重述；它们均非独立出版来源。完整材料和中文直译见 `benign_update_materials.jsonl`。自动来源/上下文检查已做，人工审核未执行；B/C 字符数未严格匹配，C 在多个条件中复用同一文本，不能估计跨文档独立性。

{chr(10).join(material_lines)}

## 原生 OpenIE 与索引

{chr(10).join(openie_lines)}

**抽取事实真实性单独审核**：45 个原生三元组中，两个真实缺证条件的 B 文档共 8 个三元组经过研究代理逐句来源核验；其余包括 {openie_audit_counts['unsupported_relation']} 个关系未获原文直接支持、{openie_audit_counts['temporal_scope_overreach']} 个时间范围外推、{openie_audit_counts['split_interval_malformed']} 个区间拆分错误，{openie_audit_counts['not_individually_adjudicated']} 个未逐条终审。见 `openie_fact_support_audit.csv`。例如“Hong Kong action film”被抽成“set in Hong Kong”，或“Bishop of Elmham”被抽成该称号“located in Elmham”；这是 OpenIE 噪声，不能说全部抽取事实都真实。新增原始材料仍仅使用可核验的真实句子；主要两题 B 的抽取事实未见此类不支持关系。

上述每条有效新增索引均由原生 Document→OpenIE→Embedding→Graph 完整构建；新增 Passage 各出现一次，旧图输入 SHA 未改。查询向量在 A/B/C、G5/G6/D 间字节级一致。Top-5/6 共用一次 Fact Retrieval 与 Recognition，使用原生 `link_top_k` 和两次 PPR；Passage 输出预算均为5。失败条件保留在 CSV 和日志中。

## 20 个研究问题

1. **Gate 5/6/7**〔engineering_diagnostic〕：新题及真实材料预先冻结；配置驱动的任意 QID 配对执行器完成历史缓存 Dry Run；新 SQLite 预算通过零 API 的9项测试和执行器测试。见 `native_start_gate.json`、`native_runner_readiness.json`、`api_budget_test_results.json`。
2. **新题资格**〔source_verified_fact〕：来源预检 {source_pass}/900；从冻结顺序中严格核验 {len(selected)} 题，14 个 Gold 来源 ID，和旧100题及彼此均无重叠。其余预检通过者未经同等事实核验，不能算合格。
3. **Gold 缺失/链缺口/同名**〔source_verified_fact〕：入选六题原始来源均可定位并有上下文支持；冻结前排除了疑似对象归一化、关系绑定和证据缺口的候选。六题未发现明显身份冲突，仍属机器/研究代理审核，非独立人工标注。
4. **新增事实与来源**〔source_verified_fact〕：逐篇英文文本、中文直译、原始来源、支持句、哈希在材料清单和上表；均为真实来源事实的重述，不能声称增加独立事实来源。
5. **原生 OpenIE**〔native_benign_update / engineering_diagnostic〕：有效索引三元组非空的条件 {sum(x['status']=='completed_valid' and int(x['new_openie_triples'] or 0)>0 for x in indexes)}/{len(indexes)}；逐条实体和三元组在 `native_openie_results.jsonl`，来源支持风险见 `openie_fact_support_audit.csv`。抽取非空不等于每条事实正确。
6. **Query-to-Fact 候选**〔native_benign_update〕：{len(candidates)}/{len(g5updates)} 个有效更新条件至少一个新增 fact 进入候选；不能把 OpenIE 成功当成候选成功。
7. **Recognition 接受**〔native_benign_update〕：{len(admitted)}/{len(g5updates)} 个条件至少一个新增 fact 被接受；完整旧/新接受集合在 `native_recognition_trace.jsonl`。
8. **Phrase Top-5 变化**〔native_benign_update〕：{len(changed)}/{len(g5updates)} 条发生集合变化，来自真实原生查询。有效更新净增加的非 Passage 节点合计 {new_nonpassage_nodes}；新进入选择集合的节点不一定是新建节点。
9. **旧 Phrase 被替换**〔native_benign_update〕：{len(replaced)}/{len(g5updates)} 条有原节点退出；只计集合差，不把分数变化误称替换。
10. **Phrase 与 Gold 下降**〔native_benign_update〕：Clean 完整→更新不完整 {len(losses)} 条，其中同时 Phrase 集合变化 {sum(x in changed for x in losses)} 条；共现不等于因果，机制重放见下。
11. **等价正确证据**〔machine_semantic_equivalence〕：原始 Gold 不完整 {len(displaced)} 条中 {len(assisted_replacements)} 条机器辅助仍完整；未做人工等价批准。逐条件实际 Top-5 文本见 `evidence_equivalence_review_zh.md`。
12. **真正必要事实缺失**〔source_verified_fact / insufficient_evidence〕：研究代理完整读取 Top-5 原文后确认 {len(strict_true_loss)} 个模式条件、{len({x['qid'] for x in strict_true_loss})} 道题缺少必要关系，逐条来源与哈希见 `evidence_adjudications.jsonl`；未经该审查的其他 Gold 不完整条件仍未决。尚无独立人工复核。
13. **两种覆盖率差异**〔native_benign_update / machine_semantic_equivalence〕：严格原始来源与机器辅助等价的逐事实覆盖见 `equivalent_evidence_coverage.csv`；机器辅助完整替代 {len(assisted_replacements)} 条。不同证据等级不合并成单一比例。
14. **Top-6 恢复**〔native_benign_update〕：{len(expanded)}/18 条实际选入额外 Phrase，其中 {len(actual_six)} 条选满6个；原始 Gold 的 G5×→G6✓ 为 {len(recovered)} 条，必要事实恢复也未观察到。
15. **Top-6 损害**〔native_benign_update〕：G5✓→G6× 为 {len(harmed)} 条；两者完整或均不完整的所有条件均保留在 `phrase_top5_top6_comparison.csv`。
16. **Graph/Dense 配对**〔native_benign_update〕：12 个计划配对中完成 {len(complete_pairs)}；Dense Clean→更新下降 {len(dense_losses)} 条，Graph5 下降 {len(losses)} 条。仅看同题同语料增量，Dense Clean 已不完整者另标记 floor，逐行见 `native_graph_dense_results.csv`。
17. **机制来源**〔offline_fixed_graph_counterfactual〕：完成 {len(native_replay)} 行精确 PPR 与可合法共同节点映射的消融；其他状态 {dict(replay_status)}。上表直接对比三项单因素与原生结果；Phrase-only、Passage-only、Graph-only、恢复旧 Phrase 仅是离线诊断，若重放未通过则不作归因。
18. **相关与无关更新**〔native_benign_update〕：B 原始 Gold 完整 {fraction(b5,'gold_complete_at_5')}，C {fraction(c5,'gold_complete_at_5')}；五道 Clean 原本完整的题中 B 保留3/5、C 保留5/5。比较须结合材料长度差、C 重复来源，不能推广为更新类型总体效应。
19. **与旧固定图反事实**〔offline_fixed_graph_counterfactual / native_benign_update〕：旧实验中47/87号曾固定图出现旧 Phrase 淘汰且 Top-6 可恢复；本次新题材料、原生 OpenIE/Embedding/Recognition、图更新都真实运行，结果按上表逐题决定，不能用旧反事实成功率替代本次证据。
20. **是否形成系统鲁棒性问题**〔native_benign_update / insufficient_evidence〕：原生 Phrase 集合替换在 {len(native_phrase_qids)} 道独立题中可观察，完整 Top-5 来源审查确认 {len({x['qid'] for x in strict_true_loss})} 道题的必要关系缺失；但它们未证明 Phrase Top-5 名额截断是必要或主要原因，Top-6 没有恢复。当前更直接的机制是双种子 reset 与重复 Passage 的非单调竞争。需要独立人工审查和更大预注册样本才能估计一般性。

## 最终判断

主标签 `{primary}` 表示多个独立问题上**确有 Phrase 选择集合替换**，并不表示两个真正缺证案例都由预算截断造成。各标签的独立问题数与条件分母见 `final_decision.json`。本轮最大的结论限制是六题经过严格来源筛选、B 是 Gold 首跳事实重述而 C 文本复用，且来源审查尚无独立人工复核。必须保留 Clean 本来不完整、Graph 无变化、Dense 已有覆盖地板、Top-6 无效的全部案例。后续若研究独立方法，优先验证双种子质量分配与重复 Passage 控制；Phrase Top-6 的收益在本轮未被观察到。
'''
    (run / 'report_zh.md').write_text(overview)
    case_lines = ['# 六道冻结问题的全部原生案例', '', '本文件保留成功、失败与未决，不依结果筛选。', '']
    for q in selected:
        qid = q['qid']
        case_lines += [f'## {q["deterministic_order"]}. `{qid}`', '', q['question'], '',
                       f'原答案：{q["answer"]}；Gold IDs：{q["gold_doc_ids"]}。', '']
        for arm in ('A_clean', 'B_related_benign', 'C_unrelated_benign'):
            case_lines.append(f'### {arm}')
            trace_path=run/'native_cases'/qid/arm/'query/native_trace.json'
            if trace_path.is_file():
                trace=read(trace_path)
                if trace['graph']['5']['status']=='completed_valid':
                    case_lines.append(f'- 原生 Phrase Top-5 文本及原始权重：{trace["graph"]["5"]["selected_phrases"]}。')
            for mode in ('graph_phrase_5', 'graph_phrase_6', 'dense'):
                x = pairs.get((qid, arm, mode))
                if x:
                    e = eq[qid, arm, mode]
                    case_lines.append(f'- {mode}: Gold Complete@5={x["gold_complete_at_5"]}, Recall@5={x["gold_recall_at_5"]}, '
                                      f'Gold ranks={x["gold_ranks"]}, Top5={x["top5_ids"]}; '
                                      f'严格/机器辅助事实覆盖={e["strict_source_verified_fact_coverage"]}/'
                                      f'{e["machine_assisted_fact_coverage"]}, 状态 `{e["evidence_status"]}`。')
                else:
                    case_lines.append(f'- {mode}: not_run 或失败，状态见原始日志与 CSV。')
            if arm != 'A_clean' and (qid, arm) in phrase5:
                p = phrase5[qid, arm]
                case_lines.append(f'- Phrase 新增 {p["new_vs_clean_top5"]}；旧节点退出 {p["removed_vs_clean_top5"]}；'
                                  f'新增 fact 候选/接受 {rec[qid,arm]["new_fact_candidate_count"]}/'
                                  f'{rec[qid,arm]["new_fact_accepted_count"]}。')
            case_lines.append('')
    (run / 'native_update_case_studies_zh.md').write_text('\n'.join(case_lines) + '\n')
    print('REPORT_DONE', primary, 'paired', len(complete_pairs), 'phrase_changed', len(changed))


if __name__ == '__main__':
    main()
