"""Summarize frozen offline results without changing any experimental cell."""
import argparse
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from common import MECH, ROOT, csvout, read, rows, write


def j(value):
    return json.loads(value) if value else None


def yes(value):
    return value in (True, 'True', 'true', '1', 1)


def mean(values):
    return statistics.mean(values) if values else None


def median(values):
    return statistics.median(values) if values else None


def corr(a, b):
    if len(a) < 3 or len(set(a)) < 2 or len(set(b)) < 2:
        return None
    return statistics.correlation(a, b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert read(run / 'phase_c_validation.json')['status'] == 'complete'
    boundary = rows(run / 'phrase_top5_boundary.csv')
    native = rows(run / 'native_phrase_selection_audit.csv')
    passage = rows(run / 'passage_gold_margin.csv')
    joint = rows(run / 'dual_budget_interaction.csv')
    budget = rows(run / 'phrase_budget_sensitivity.csv')
    grid = rows(run / 'phrase_passage_budget_grid.csv')
    policies = rows(run / 'policy_comparison.csv')
    detector = rows(run / 'budget_conflict_detector_results.csv')
    costs = rows(run / 'runtime_costs.csv')
    by_qid = {x['qid']: x for x in native}
    cases = [47, 87, 78]
    qid_order = {int(x['freeze_order']): x['qid'] for x in native}
    paired = [(float(x['phrase_margin']), float(x['passage_gold_margin'])) for x in joint
              if x['phrase_margin'] and x['passage_gold_margin']]
    margins = [x[0] for x in paired]
    gold_margins = [x[1] for x in paired]
    phrase_count = Counter(int(x['phrase_candidate_count']) for x in boundary)
    c_stats = Counter(x['stratum'] for x in joint)
    critical = defaultdict(lambda: Counter())
    for x in boundary:
        group = 'sixth_exists' if x['phrase_boundary_margin'] else 'no_sixth'
        critical[group]['questions'] += 1
        critical[group]['single_critical'] += yes(x['critical_single_fact_qid_label_posthoc'])
        critical[group]['joint_loss'] += yes(x['joint_fact_loss_qid_label_posthoc'])
    summary = {
        'scope': '99 native PPR plus 1 native dense fallback; historical 100 questions reused retrospectively',
        'counts': {'questions': len(native), 'native_ppr': sum(yes(x['graph_used_ppr']) for x in native),
                   'dense_fallback': sum(not yes(x['graph_used_ppr']) for x in native),
                   'phrase_candidates': dict(sorted(phrase_count.items())),
                   'at_least_six_candidates': sum(int(x['phrase_candidate_count']) >= 6 for x in boundary),
                   'exact_ties': sum(yes(x['exact_boundary_tie']) for x in boundary),
                   'near_ties': sum(yes(x['near_boundary_tie']) for x in boundary),
                   'discovery_small_gap_trigger': sum(bool(x['split'] == 'discovery' and x['phrase_boundary_margin'] and
                        float(x['phrase_boundary_margin']) <= read(run / 'discovery_rule_freeze.json')['discovery_phrase_margin_25pct']) for x in boundary)},
        'two_budget': {'joint_strata': dict(c_stats), 'paired_n': len(paired),
                       'pearson_phrase_vs_gold_margin': corr(margins, gold_margins),
                       'phrase_margin_median': median(margins),
                       'gold_margin_median': median(gold_margins),
                       'historical_single_fact_sensitivity_by_phrase_boundary': dict(critical)},
        'phrase_budget': {}, 'passage_grid': {}, 'clean_policy': {}, 'prospective_policy': {},
        'detector': {}, 'costs': {}, 'case_orders': cases,
    }
    base = {x['qid']: x for x in budget if x['phrase_budget'] == '5' and
            x['status'] == 'offline_fixed_graph_phrase_budget_counterfactual'}
    for k in (5, 6, 8, 10):
        b = [x for x in budget if x['phrase_budget'] == str(k) and x['qid'] in base and
             x['status'] == 'offline_fixed_graph_phrase_budget_counterfactual']
        valid = {x['qid']: x for x in b}
        changed = [x for x in b if set(j(x['selected_phrase_nodes'])) != set(j(base[x['qid']]['selected_phrase_nodes']))]
        summary['phrase_budget'][str(k)] = {
            'n': len(b), 'complete_at_5': sum(yes(x['gold_complete_at_5']) for x in b),
            'mean_gold_recall_at_5': mean([float(x['gold_recall_at_5']) for x in b]),
            'improved_qids': sorted(x['qid'] for x in b if not yes(base[x['qid']]['gold_complete_at_5']) and yes(x['gold_complete_at_5'])),
            'harmed_qids': sorted(x['qid'] for x in b if yes(base[x['qid']]['gold_complete_at_5']) and not yes(x['gold_complete_at_5'])),
            'changed_phrase_sets': len(changed),
            'mean_delta_min_gold_ppr': mean([float(x['min_gold_ppr']) - float(base[x['qid']]['min_gold_ppr']) for x in b]),
            'mean_ppr_seconds': mean([float(x['ppr_seconds']) for x in b]),
            'median_ppr_seconds': median([float(x['ppr_seconds']) for x in b]),
            'mean_phrase_reset_mass': mean([float(x['normalized_phrase_mass']) for x in b]),
        }
        for passage_k in (3, 5, 7, 10):
            cells = [x for x in grid if x['phrase_budget'] == str(k) and x['passage_budget'] == str(passage_k) and x['status'] == 'executed']
            summary['passage_grid'][f'{k}x{passage_k}'] = {'n': len(cells), 'complete': sum(yes(x['gold_complete']) for x in cells),
                 'mean_recall': mean([float(x['gold_recall']) for x in cells])}
    clean = defaultdict(list)
    prospective = defaultdict(list)
    for row in policies:
        if row['status'] not in ('executed', 'offline_fixed_graph_phrase_budget_counterfactual'):
            continue
        if row['condition'] == 'Clean':
            clean[row['policy']].append(row)
        else:
            prospective[row['policy']].append(row)
    for target, group in ((summary['clean_policy'], clean), (summary['prospective_policy'], prospective)):
        for name, group_rows in group.items():
            target[name] = {'n': len(group_rows), 'complete_at_5': sum(yes(x['gold_complete_at_5']) for x in group_rows),
                 'mean_recall_at_5': mean([float(x['gold_recall_at_5']) for x in group_rows]),
                 'mean_min_gold_ppr': mean([float(x['min_gold_ppr']) for x in group_rows]),
                 'improved_vs_native': sum(not yes(x['baseline_complete_at_5']) and yes(x['gold_complete_at_5']) for x in group_rows),
                 'harmed_vs_native': sum(yes(x['baseline_complete_at_5']) and not yes(x['gold_complete_at_5']) for x in group_rows),
                 'mean_extra_ppr_seconds': mean([float(x['ppr_seconds']) for x in group_rows if x.get('ppr_seconds')])}
    eval_rows = [x for x in detector if x['status'] == 'evaluated_prospective_candidate']
    tp = sum(yes(x['flag']) and yes(x['offline_gold_harm_label_posthoc']) for x in eval_rows)
    fp = sum(yes(x['flag']) and not yes(x['offline_gold_harm_label_posthoc']) for x in eval_rows)
    fn = sum(not yes(x['flag']) and yes(x['offline_gold_harm_label_posthoc']) for x in eval_rows)
    tn = len(eval_rows) - tp - fp - fn
    summary['detector'] = {'evaluated': len(eval_rows), 'flagged': tp + fp,
                           'tp_posthoc_offline_harm': tp, 'fp_posthoc_offline_harm': fp,
                           'fn_posthoc_offline_harm': fn, 'tn_posthoc_offline_harm': tn,
                           'not_natural_update_outcome': True}
    grouped_costs = defaultdict(list)
    for x in costs:
        if x.get('ppr_seconds'):
            grouped_costs[(x['phase'], x['condition'])].append(float(x['ppr_seconds']))
    summary['costs'] = {f'{a}/{b}': {'n': len(v), 'mean_ppr_seconds': mean(v)}
                        for (a, b), v in grouped_costs.items()}
    write(run / 'analysis_summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
