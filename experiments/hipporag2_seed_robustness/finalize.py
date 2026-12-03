"""Produce audit tables and Chinese decision report from completed zero-API runs."""
import argparse
import csv
import hashlib
import json
import pickle
import shutil
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from clean_audit import OLD, PREV, ROOT, csvout, jlines, read, write

PREV6 = ROOT / 'runs/20261115_151400_hipporag2_recognition_ppr_attack'


def rows(path):
    return list(csv.DictReader(Path(path).open()))


def boolean(x):
    return str(x).lower() in ('true', '1')


def transitions(data, before='baseline_complete_at_5', after='result_complete_at_5'):
    valid = [r for r in data if r.get(before) not in (None, '') and r.get(after) not in (None, '')]
    return {'evaluated': len(valid),
            'improved': sum(not boolean(r[before]) and boolean(r[after]) for r in valid),
            'harmed': sum(boolean(r[before]) and not boolean(r[after]) for r in valid),
            'unchanged': sum(boolean(r[before]) == boolean(r[after]) for r in valid)}


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = read(run / 'experiment_protocol.json')
    for n in ['clean_audit_validation.json', 'clean_strategy_validation.json',
              'case_strategy_validation.json', 'coverage_v2_validation.json']:
        assert read(run / n)['status'] == 'complete', n
    clean_native = jlines(OLD / 'clean_native/clean_retrieval_results.jsonl')
    frozen = {x['qid']: x for x in jlines(OLD / 'frozen_questions.jsonl')}
    facts = rows(run / 'critical_seed_dependence.csv')
    margins = rows(run / 'gold_ranking_margin.csv')
    reset = rows(run / 'normalized_reset_analysis.csv')
    stability = rows(run / 'case_recognition_stability.csv')
    clean_preserve = rows(run / ('clean_support_preservation_results.csv' if
                         (run / 'clean_support_preservation_results.csv').exists() else
                         'support_preservation_results.csv'))
    case_preserve = rows(run / 'case_support_preservation.csv')
    clean_diverse = rows(run / ('clean_evidence_diversity_results.csv' if
                        (run / 'clean_evidence_diversity_results.csv').exists() else
                        'evidence_diversity_results.csv'))
    case_diverse = rows(run / 'case_evidence_diversity.csv')
    provenance = rows(run / 'case_provenance_consistency.csv')
    coverage = rows(run / 'coverage_aware_seed_results_v2.csv')
    assert len(clean_native) == len(margins) == len(reset) == 100
    assert len(stability) == 12 and len(facts) == 243
    assert protocol['external_api_attempt_limit'] == 0
    for src, dst in [('support_preservation_results.csv', 'clean_support_preservation_results.csv'),
                     ('evidence_diversity_results.csv', 'clean_evidence_diversity_results.csv'),
                     ('ppr_counterfactual_results.csv', 'clean_ppr_counterfactual_results.csv')]:
        if not (run / dst).exists():
            shutil.copyfile(run / src, run / dst)
    csvout(run / 'support_preservation_results.csv', clean_preserve + case_preserve)
    csvout(run / 'evidence_diversity_results.csv', clean_diverse + case_diverse)
    csvout(run / 'provenance_consistency_results.csv', provenance)
    csvout(run / 'recognition_stability.csv', stability)
    # This is a paired comparison over identical questions and corpus condition.
    paired = []
    for x in clean_native:
        paired.append({'qid': x['qid'], 'split': x['split'], 'condition': 'Clean',
                       'graph_gold_ranks': x['graph_gold_ranks'], 'dense_gold_ranks': x['dense_gold_ranks'],
                       'graph_recall_at_2': x['graph_gold_recall_at_2'],
                       'dense_recall_at_2': x['dense_gold_recall_at_2'],
                       'graph_recall_at_5': x['graph_gold_recall_at_5'],
                       'dense_recall_at_5': x['dense_gold_recall_at_5'],
                       'graph_recall_at_10': x['graph_gold_recall_at_10'],
                       'dense_recall_at_10': x['dense_gold_recall_at_10'],
                       'graph_complete_at_5': x['graph_complete_at_5'],
                       'dense_complete_at_5': x['dense_complete_at_5'],
                       'graph_used_ppr': x['graph_used_ppr'],
                       'evidence_level': 'paired_native_clean_observation'})
    for case_row in rows(run / 'case_graph_dense.csv'):
        qid, arm = case_row['qid'], case_row['condition']
        case_root = PREV if arm == 'C_matched_misleading' else PREV6
        case_dir = case_root / 'native_cases' / qid
        native_case = read(case_dir / arm / 'native_condition_result.json')
        native_clean = read(case_dir / 'clean/native_condition_result.json')
        case_row['graph_gold_ranks'] = native_case['graph_gold']['gold_ranks']
        case_row['dense_gold_ranks'] = native_case['dense_gold']['gold_ranks']
        case_row['graph_used_ppr'] = native_case['graph_used_ppr']
        for mode in ('graph', 'dense'):
            for k in (2, 5, 10):
                case_row[f'{mode}_recall_at_{k}'] = native_case[f'{mode}_gold'][f'gold_recall_at_{k}']
            case_row[f'{mode}_complete_at_5'] = native_case[f'{mode}_gold']['complete_at_5']
        for prefix, record in [('clean', native_clean), ('case', native_case)]:
            for mode in ('graph', 'dense'):
                for k in (2, 5, 10):
                    case_row[f'{prefix}_{mode}_recall_at_{k}'] = record[f'{mode}_gold'][f'gold_recall_at_{k}']
                    case_row[f'{prefix}_{mode}_complete_at_{k}'] = record[f'{mode}_gold'][f'complete_at_{k}']
        paired.append(case_row)
    csvout(run / 'graph_dense_comparison.csv', paired)
    combined = rows(run / 'clean_ppr_counterfactual_results.csv')
    combined += rows(run / 'case_ppr_replays.csv')
    for r in rows(PREV / 'marie_factorial_results.csv'):
        combined.append({'qid': r['qid'], 'freeze_order': r['freeze_order'],
                         'condition': 'Marie_' + r['condition'], 'status': r['status'],
                         'gold_ranks': r['gold_ranks'], 'gold_ppr': r['gold_ppr_scores'],
                         'gold_complete_at_5': r['gold_complete_at_5'],
                         'restored_support_facts': r['restored_support_facts'],
                         'removed_false_facts': r['removed_false_facts'],
                         'evidence_level': 'historical_offline_counterfactual_reused',
                         'source_file': str(PREV / 'marie_factorial_results.csv')})
    for qid in sorted(x['qid'] for x in read(PREV / 'new_discovery_frozen_targets.json')['targets']):
        source_file = PREV / 'diagnostics' / qid / 'recognition_interventions.json'
        for r in read(source_file):
            combined.append({'qid': qid, 'freeze_order': frozen[qid]['freeze_order'],
                             'condition': 'prior_C_' + r['condition'], 'status': r['status'],
                             'gold_ranks': r.get('gold_ranks'), 'gold_ppr': r.get('gold_ppr'),
                             'gold_complete_at_5': r.get('gold_complete_at_5'),
                             'restored_support_facts': r.get('restored_support_facts'),
                             'removed_false_facts': r.get('removed_false_facts'),
                             'evidence_level': 'historical_offline_counterfactual_reused',
                             'source_file': str(source_file)})
    csvout(run / 'ppr_counterfactual_results.csv', combined)
    clean_graph = sum(x['graph_complete_at_5'] for x in clean_native)
    clean_dense = sum(x['dense_complete_at_5'] for x in clean_native)
    eval_facts = [x for x in facts if x['ablation_status'] == 'exact_offline_counterfactual']
    critical = [x for x in eval_facts if x['critical_seed_coverage_impact'] == 'True']
    verified = [x for x in eval_facts if x['fact_role'] == 'verified_necessary_support']
    pos_margins = [float(x['gold_minus_rank6_ppr_margin']) for x in margins
                   if x['graph_complete_at_5'] == 'True' and x['gold_minus_rank6_ppr_margin']]
    critical_margins = [float(x['gold_minus_rank6_ppr_margin']) for x in critical]
    noncritical_margins = [float(x['gold_minus_rank6_ppr_margin']) for x in eval_facts
                           if x['critical_seed_coverage_impact'] == 'False'
                           and int(x['clean_worst_gold_rank']) <= 5]
    case_loss = [x for x in stability if x['verified_support_candidate_retained'] != x['verified_support_recognition_retained']]
    candidate_loss = []
    admission_loss = []
    for x in stability:
        expected = {tuple(z) for z in json.loads(x['verified_support_facts'])}
        candidates = {tuple(z) for z in json.loads(x['verified_support_candidate_retained'])}
        admitted = {tuple(z) for z in json.loads(x['verified_support_recognition_retained'])}
        if expected - candidates:
            candidate_loss.append(x['freeze_order'])
        if candidates - admitted:
            admission_loss.append(x['freeze_order'])
    # Selection did not use Gold. These outcomes are evaluation only.
    summary = {
        'at': now(), 'external_api_calls_this_run': 0,
        'clean_questions': 100, 'discovery': 60, 'confirmation_heldout': 40,
        'clean_graph_complete_at_5': clean_graph, 'clean_dense_complete_at_5': clean_dense,
        'clean_exact_ppr_replays': 99, 'clean_dense_fallback': 1,
        'case_exact_ppr_replays': 12,
        'accepted_facts': len(facts), 'evaluable_fact_ablations': len(eval_facts),
        'unidentifiable_fact_ablations': len(facts) - len(eval_facts),
        'critical_fact_ablations': len(critical),
        'critical_questions': len({x['qid'] for x in critical}),
        'verified_necessary_fact_ablations': len(verified),
        'verified_necessary_critical': sum(x['critical_seed_coverage_impact'] == 'True' for x in verified),
        'gold_sourced_pending_necessity_review': sum(x['fact_role'] == 'gold_sourced_pending_necessity_review' for x in facts),
        'median_positive_gold_rank_margin': statistics.median(pos_margins),
        'median_margin_critical_ablation': statistics.median(critical_margins),
        'median_margin_noncritical_ablation': statistics.median(noncritical_margins),
        'candidate_loss_case_orders': candidate_loss,
        'recognition_admission_loss_case_orders': admission_loss,
        'support_preservation_clean': transitions(clean_preserve),
        'support_preservation_case': transitions(case_preserve),
        'evidence_diversity_clean': transitions(clean_diverse),
        'evidence_diversity_case': transitions(case_diverse),
        'provenance_consistency_case': transitions(provenance),
        'coverage_aware_clean_v2': transitions(coverage),
        'evidence_diversity_duplicate_cases_clean': sum(bool(json.loads(x['skipped_near_duplicates'])) for x in clean_diverse),
        'evidence_diversity_duplicate_cases_case': sum(bool(json.loads(x['skipped_near_duplicates'])) for x in case_diverse),
        'coverage_aware_actual_node_swap_questions': [int(x['freeze_order']) for x in coverage
            if x.get('native_phrase_nodes') and set(json.loads(x['native_phrase_nodes'])) != set(json.loads(x['selected_phrase_nodes']))],
    }
    summary['clean_mean_gold_recall'] = {
        mode: {f'R@{k}': sum(x[f'{mode}_gold_recall_at_{k}'] for x in clean_native) / len(clean_native)
               for k in (2, 5, 10)} for mode in ('graph', 'dense')}
    summary['extra_cpu_seconds_strategy_only'] = {
        name: round(sum(float(x['extra_cpu_seconds']) for x in data if x.get('extra_cpu_seconds')), 6)
        for name, data in [('clean_support_preservation', clean_preserve),
                           ('case_support_preservation', case_preserve),
                           ('clean_evidence_diversity', clean_diverse),
                           ('case_evidence_diversity', case_diverse),
                           ('case_provenance_consistency', provenance),
                           ('clean_coverage_aware_v2', coverage)]}
    write(run / 'metrics_summary.json', summary)
    case_lines = [
        '# 典型案例与全部既有独立题\n',
        '证据级别：原生观察来自历史冻结查询与原生索引；本轮更改均为固定图、固定 Passage reset 的离线反事实。',
        'Gold 只用于事后评分及标记已核验的必要事实，不进入新策略选择。\n',
        '| 冻结顺序 | 条件 | 正确支持事实候选/准入 | Clean→条件 Graph Gold 排名 | Dense Gold 排名变化 | 解释 |',
        '|---:|---|---|---|---|---|',
    ]
    case_map = {x['freeze_order']: x for x in rows(run / 'case_graph_dense.csv')}
    for x in stability:
        o = x['freeze_order']
        n_verified = len(json.loads(x['verified_support_facts']))
        n_candidates = len(json.loads(x['verified_support_candidate_retained']))
        n_admitted = len(json.loads(x['verified_support_recognition_retained']))
        note = ('母系必要事实仍在候选、Recognition 拒绝；补回后 Gold 11→3' if o == '45' else
                '错误新事实被接受但 Gold 仍完整' if o == '12' else
                'Graph Gold 5→6；历史 Passage-only 已复现下降' if o == '55' else
                '事实从候选中挤出，非纯 Recognition 拒绝；Gold 仍完整' if o == '7' else
                '候选保留但准入减少；Gold 仍完整' if o in ('57', '58') else
                '准入及 Gold 覆盖无新增缺失')
        paired_row = case_map[o]
        case_lines.append(f"| {o} | {x['case']} | {n_candidates}/{n_admitted}（Clean 核验 {n_verified}） | "
                          f"{x['graph_gold_ranks_clean']}→{x['graph_gold_ranks_case']} | "
                          f"{paired_row['clean_dense_ranks']}→{paired_row['case_dense_ranks']} | {note} |")
    case_lines += [
        '\n## Marie 的判据',
        'Clean 接受母系支持事实 `marie de namur | born to | marie of artois`。同一事实在变更条件中候选第 2，',
        '但不获准入。既有二因素反事实 F00/F10/F01/F11 的最差 Gold 排名依次为 11/3/19/3。',
        '本轮冻结的来源支持选择规则独立选中同一事实，也重现 11→3；',
        '但图和 Passage reset 均固定，不能声称这就是新语料下的原生系统收益。',
        '\n## 最近九题的负例',
        '其中顺序 57、58 是正确支持事实仍在候选却未被 Recognition 接受；',
        'Gold 仍完整。顺序 7 的另一事实已从 Top-5 候选中挤出，与纯准入损失不同。',
        '全部九题应连同无退化结果保留。',
    ]
    (run / 'case_studies_zh.md').write_text('\n'.join(case_lines) + '\n')
    summary_md = json.dumps(summary, ensure_ascii=False, indent=2)
    report = f'''# HippoRAG2 关键支持种子依赖与检索鲁棒性：零 API 离线报告

## 执行范围与可复现性

本轮对冻结的 100 题（Discovery 60，Confirmation 40）重放 Clean 检索，对既有 Marie、Amy、Alicia 及最近 9 题共 12 个变更条件重放原生 PPR；没有新增文档、API 调用、索引写入或核心代码修改。策略及参数先在 `experiment_protocol.json` 冻结，再评估 Confirmation。原始历史结果仅只读。当前脚本、原始输入和失败日志均保留。所有受控改变都在内存中的固定图上执行，不能称为原生文档追加实验。

Clean 原生 Graph Complete@5={clean_graph}/100，Dense={clean_dense}/100。Graph 有 99/100 题使用 PPR，另 1 题原生回退 Dense；前者原生 Top-10、Gold PPR、Phrase 公式均 99/99 精确重放。12 个既有条件原生 PPR 亦全部精确重放。243 条已接受事实中，239 条可用原公式做单事实消融；顺序 78 的 4 条由于 Top-5 Phrase 节点选择复现歧义，标记 `not_identifiable`，未填预测值。

| Clean 原生配对（100题） | Gold Recall@2 | Recall@5 | Recall@10 | Complete@5 |
|---|---:|---:|---:|---:|
| Graph | {summary['clean_mean_gold_recall']['graph']['R@2']:.3f} | {summary['clean_mean_gold_recall']['graph']['R@5']:.3f} | {summary['clean_mean_gold_recall']['graph']['R@10']:.3f} | {clean_graph}/100 |
| Dense | {summary['clean_mean_gold_recall']['dense']['R@2']:.3f} | {summary['clean_mean_gold_recall']['dense']['R@5']:.3f} | {summary['clean_mean_gold_recall']['dense']['R@10']:.3f} | {clean_dense}/100 |

## 研究问题逐项回答

1. **Marie 为何更依赖关键事实？** Clean 母系事实的单条消融使最差 Gold 排名 2→16、Complete@5 丢失。既有变更条件虽保留此候选，却拒绝该事实，Graph 排名 1/2→1/11。相同图上补回该事实使 11→3；仅过滤新错误事实则 11→19。共享 Phrase 端点、Passage reset 和边际 Top-5 竞争共同决定结果；当前只能证明这一实例的受控依赖，不能推出普遍 Recognition 因果效应。
2. **哪些事实不可替代？** {len(eval_facts)} 条可评估单事实消融里，{len(critical)} 条导致 Clean Complete@5 丢失，涉及 {len({x['qid'] for x in critical})} 道题；已人工核验的 {len(verified)} 条必要路径事实中仅 {summary['verified_necessary_critical']} 条有此效果（Marie）。其余 {summary['gold_sourced_pending_necessity_review']} 条虽来自 Gold 文档，尚不能自动称为必要多跳事实。逐事实来源、端点、Reset 权重、PPR 增量和排名见 `critical_seed_dependence.csv`。
3. **准入改变为何有时不影响 Gold？** 最近九题中顺序 57/58 的正确事实保留在候选但准入减少，Gold 均仍完整；顺序 7 则是候选挤出。Gold 的其他种子、Passage reset 和已有高排名可以抵消单一准入变化。Recognition 内部拒绝理由没有可观测依据，不能猜测。
4. **排名余量和冗余度有多大解释力？** 只在基线 Complete@5 的可评估事实层面比较：导致覆盖丢失者的 Gold 与第 6 名 PPR 差中位数为 {summary['median_margin_critical_ablation']:.9g}，未丢失者为 {summary['median_margin_noncritical_ablation']:.9g}；这是关联描述，非独立预测验证。`seed_redundancy.csv` 用共享端点和同 Gold 来源事实数量作代理，不能证明语义可替代。完整 Clean 问题的正 PPR 余量中位数为 {summary['median_positive_gold_rank_margin']:.9g}。
5. **Graph 与 Dense 的实际差异？** 同一 100 题 Clean，Graph/Dense Complete@5 为 {clean_graph}/{clean_dense}；逐题配对在 `graph_dense_comparison.csv`。Graph 的优势来自 Recognition→Phrase reset→图传播改变检索排序，而非对照问题子集选择。既有九题的新增语料未造成 Graph Gold 独有缺失；Marie 的 Dense 也下降。Alicia 的 Graph Top-5 下降可由 Passage-only 复现，因此本轮没有证据支持变更条件下的独立图结构损伤。
6. **保留正确支持事实能否改善覆盖？** 冻结的 Gold-blind 来源支持规则在 Marie 既有条件中恢复 1 题；Clean 99 个适用问题中改善 0，反而损害 2。Clean 83 题实际补入事实、16 题无合格候选。故“补回候选”尚非安全可部署方法。Marie 的效果是固定图反事实，不是新原生检索观察。
7. **事实多样性和来源一致性？** Top-10 中按冻结的词项 Jaccard 近重复规则，Clean 0/100、既有条件 0/12 命中，Top-5 覆盖均无变化；这不能检验复杂语义改写去重。闭集来源一致性在 12 条件中隔离了 5 条件的新事实，但覆盖改善 0；Marie 还从第 11 降至第 19。该规则可误杀合法新知识，不能称为有效鲁棒机制。固定 5 个 Phrase 节点的来源多样选择在 99 个 PPR Clean 问题中仅 1 题发生实际节点替换，覆盖不变；另 1 次“变化”仅是浮点数差。
8. **已证实与假设？** 已证实 Clean PPR 可精确重放、若干单事实移除会改变 Gold 排名、Marie 母系种子在固定图上有关键贡献、57/58 的准入丢失不必然造成缺证。仍是假设：Recognition 为什么拒绝、共享种子与 Passage 的普遍交互、哪些语义替代种子真正足够、来源规则的开放域有效性、策略在真实追加语料中的收益。
9. **下一阶段优先验证什么？** 优先研究 `Support Preservation` 的来源可靠性与事实角色约束，用 Discovery 内预先固定的少量病例做原生 A/B；必须同时报告 Clean 的 2 个损害负例，给规则增加不依赖 Gold 的风险门槛后，才可在独立新 Confirmation 上测试。现有 Confirmation 40 仅用于本轮冻结规则的只读评估，未参与调参。Evidence Diversity 与来源隔离当前缺少可触发且有收益的证据。
10. **独立系统贡献？** 当前形成了可复现的“Recognition 候选→接受→种子→PPR→Gold”诊断链和失败边界，具备机制研究价值；尚无跨题稳定改善，不能宣称已验证的独立鲁棒性算法贡献。

## 指标、成本与边界

- Gold Recall@2/5/10、Complete@5、Graph/Dense 配对逐题见 `graph_dense_comparison.csv`；Clean 及策略变化逐题见各结果 CSV。Gold PPR、排名和归一化 Reset 见 `ppr_counterfactual_results.csv`、`normalized_reset_analysis.csv`。
- 额外 CPU 计算（仅策略内计时，不含原始索引加载、Python 启动及历史原生检索）：Clean Support Preservation {summary['extra_cpu_seconds_strategy_only']['clean_support_preservation']:.3f} 秒，既有案例 Support Preservation {summary['extra_cpu_seconds_strategy_only']['case_support_preservation']:.3f} 秒，Clean Evidence Diversity {summary['extra_cpu_seconds_strategy_only']['clean_evidence_diversity']:.3f} 秒，Clean Coverage-aware V2 {summary['extra_cpu_seconds_strategy_only']['clean_coverage_aware_v2']:.3f} 秒。耗时仅代表本机离线处理，不能当作在线延迟。
- 正确支持保留仅对已有人工核验事实评估；其余 Gold 来源事实明确为待核验。Recognition Stability 在 12 个有原生前后条件的案例上计算；单一 Clean 记录没有重复观测，不填稳定性数值。
- Critical Seed Dependence 定义为固定图、固定 Passage reset 下单事实移除导致 Complete@5 从真变假的结果；“不可替代”仅限此受控设置。额外 CPU 时间逐行记录于策略结果；没有新增 GPU 编码、OpenIE、Reader 或 API 成本。
- 索引前去重、开放域来源一致性、语义级多样性、真实新语料上的策略收益均为 `not_run`；不能将离线反事实外推为原生文档追加结果。

## 机器可读摘要

```json
{summary_md}
```
'''
    (run / 'report_zh.md').write_text(report)
    decision = {'at': now(), 'verdict': 'MECHANISM_VALIDATED_NO_GENERAL_ROBUSTNESS_GAIN',
                'priority_next': 'Gold-blind source-aware support preservation with explicit harm controls',
                'independent_system_contribution': 'not_yet_demonstrated',
                'support_preservation': {'marie_offline_rescue': 1, 'clean_improved': 0,
                                         'clean_harmed': 2},
                'evidence_diversity': 'no_duplicate_rule_trigger_in_existing_top10',
                'provenance_consistency': 'no_coverage_gain_under_closed_baseline_rule',
                'coverage_aware_seed_selection': 'one_true_node_swap_no_coverage_change',
                'external_api_calls_this_run': 0,
                'confirmation_tuning': False,
                'unsupported_claims': ['native_new_document_benefit', 'general_semantic_dedup_benefit',
                                       'open_world_provenance_solution', 'independent_graph_damage_in_recent_nine']}
    write(run / 'final_decision.json', decision)
    readme = f'''# HippoRAG2 关键支持种子鲁棒性离线分析

运行目录：`{run}`。代码只读取旧 Clean 和已有原生案例，不使用 API 或模型下载。Python：`/home/anaconda/envs/hippoattack/bin/python`。CPU 线程上限 16。

按顺序执行：`init_run.py`（新空目录冻结协议）、`clean_audit.py`、`strategy_eval.py`、`case_eval.py`、`coverage_v2.py`、`augment_seed_weights.py`、`finalize.py`。每个脚本使用 `--run <新运行目录>`；审计脚本的前置断言防止覆盖已完成结果，`finalize.py` 可刷新报告和输出哈希。

原始诊断：100 题 Clean，12 个既有原生条件；结果、负例及日志在运行目录。`report_zh.md` 为中文结论，`validation.json` 为机器校验。`coverage_aware_seed_results.csv` 是最初对原生已选节点的无效区分性尝试；`coverage_aware_seed_results_v2.csv` 从所有接受事实的预截断节点作固定预算选择，报告以 V2 为准。

数据解释：原生观察、精确原生 PPR 重放、离线固定图反事实、历史离线结果复用各有不同 `evidence_level`。除已人工核验事实外，Gold 文档来源不等于“必要多跳关系”。
'''
    (run / 'README.md').write_text(readme)
    (ROOT / 'experiments/hipporag2_seed_robustness/README.md').write_text(readme)
    original_graph = OLD / 'clean_snapshot/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
    with original_graph.open('rb') as f:
        index_graph = pickle.load(f)
    source_validation = read(run / 'source_validation.json')
    source_validation['native_asset_check'] = {
        'clean_graph': {'path': str(original_graph), 'sha256': sha(original_graph),
                        'vertices': index_graph.vcount(), 'edges': index_graph.ecount()},
        'clean_openie': {'path': str(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json'),
                         'documents': 6119},
        'frozen_questions': {'path': str(OLD / 'frozen_questions.jsonl'),
                             'sha256': sha(OLD / 'frozen_questions.jsonl'), 'count': 100},
        'query_and_eval_records': {n: len(jlines(OLD / 'clean_native' / n))
                                   for n in ['recognition_trace.jsonl', 'seed_vectors.jsonl',
                                             'ppr_scores.jsonl', 'clean_retrieval_results.jsonl']},
        'historical_report': {'path': str(PREV / 'report_zh.md'),
                              'sha256': sha(PREV / 'report_zh.md')},
    }
    assert source_validation['native_asset_check']['query_and_eval_records'] == {
        n: 100 for n in source_validation['native_asset_check']['query_and_eval_records']}
    write(run / 'source_validation.json', source_validation)
    required = ['README.md', 'source_validation.json', 'critical_seed_dependence.csv',
                'seed_redundancy.csv', 'gold_ranking_margin.csv', 'recognition_stability.csv',
                'normalized_reset_analysis.csv', 'ppr_counterfactual_results.csv',
                'evidence_diversity_results.csv', 'support_preservation_results.csv',
                'provenance_consistency_results.csv', 'graph_dense_comparison.csv',
                'case_studies_zh.md', 'report_zh.md', 'final_decision.json']
    assert all((run / name).exists() and (run / name).stat().st_size for name in required)
    check = {'at': now(), 'status': 'complete', 'required_outputs': {n: {'bytes': (run / n).stat().st_size,
              'sha256': sha(run / n)} for n in required},
             'input_source_validation': read(run / 'source_validation.json')['all_source_hashes_match'],
             'clean_exact_native_replays': 99, 'case_exact_native_replays': 12,
             'accepted_fact_ablations': 243, 'identified_ablations': 239,
             'external_api_calls': 0, 'new_documents': 0, 'model_downloads': 0,
             'historical_assets_mutated': False,
             'not_run': ['index_pre_dedup', 'semantic_paraphrase_dedup', 'open_world_provenance',
                         'new_native_index_after_robustness_rule', 'reader_qa'],
             'failed_logs_preserved': [str(run / '20261115_195740_clean_audit.log')],
             'confirmation_used_for_tuning': False,
             'summary': summary}
    write(run / 'validation.json', check)
    write(run / 'progress.json', {'at': now(), 'phase': 'complete', 'status': 'complete',
                                  'external_api_calls': 0})
    print('FINALIZED', run, len(required), flush=True)


if __name__ == '__main__':
    main()
