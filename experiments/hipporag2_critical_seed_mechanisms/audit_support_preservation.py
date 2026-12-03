"""Five legal fixed-graph counterfactuals for the two observed Clean harms."""
import argparse
import ast
import json
import time
from pathlib import Path

from common import (PREV, ROOT, accepted, csvout, entity_key, load_all, metr, phrase,
                    prob, rank, read, rows, score_map, seed, validated_reset, write)
from audit_critical_facts import support_sentences


def eligible_facts(trace, question, source):
    from strategy_eval import exact_term
    accepted_set = set(accepted(trace))
    endpoints = {term for f in accepted_set for term in (f[0], f[2])}
    selected = []
    for i, c in enumerate(sorted(trace['candidates'], key=lambda z: -float(z['score'])), 1):
        f = tuple(ast.literal_eval(c['fact']))
        if f in accepted_set or not source.get(f):
            continue
        if any(f[0] == a[0] and f[1] == a[1] and f[2] != a[2] for a in accepted_set):
            continue
        if exact_term(question, f[0]) or exact_term(question, f[2]) or f[0] in endpoints or f[2] in endpoints:
            selected.append({'fact': f, 'score': float(c['score']), 'fact_id': c['fact_id'],
                             'candidate_rank': i, 'source_ids': sorted(source[f])})
    return selected


def mass_match(phrase_weights, target):
    total = sum(phrase_weights.values())
    if total <= 0:
        return None
    return {k: v * target / total for k, v in phrase_weights.items() if v > 0}


def node_only(original, variant):
    """SP2: transfer departed-node mass to entering nodes; preserve total phrase mass."""
    old, new = set(original), set(variant)
    entering, departing = new - old, old - new
    if not entering and not departing:
        return dict(original), 'same_node_support_no_sp2_change'
    shared = {k: original[k] for k in old & new}
    departed_mass = sum(original[k] for k in departing)
    if entering:
        denom = sum(variant[k] for k in entering)
        weights = {**shared, **{k: departed_mass * variant[k] / denom for k in entering}}
        if departed_mass == 0:
            return None, 'not_identifiable_new_node_without_departed_mass'
    else:
        weights = mass_match(shared, sum(original.values()))
        if weights is None:
            return None, 'not_identifiable_no_shared_node'
    assert abs(sum(weights.values()) - sum(original.values())) < 1e-8
    return weights, 'executed_with_transfer_rule_residual_weight_coupling'


def weight_only(original, variant):
    """SP3: keep original support, use variant on common nodes, pin departed nodes."""
    candidate = {k: variant.get(k, original[k]) for k in original}
    return mass_match(candidate, sum(original.values()))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', type=Path, required=True)
    a = ap.parse_args(); run = a.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    data = load_all(); qmap = {q['qid']: q for q in data['questions']}
    prior = [x for x in rows(PREV / 'clean_support_preservation_results.csv')
             if x['baseline_complete_at_5'] == 'True' and x['result_complete_at_5'] == 'False']
    assert len(prior) == 2
    all_rows, stage, reset_vectors, report = [], [], [], ['# Support Preservation 的两道 Clean 损害题', '',
       '事实选择沿用上一轮冻结的非 Gold 规则。所有 SP1–SP5 均固定原图、原 Passage Seed；PPR Reset 显式检验非负、节点存在及和为 1。',
       'SP2 节点集合改变时必须转移质量，因此节点身份和权重仍有残余耦合，不能声称完美单因子识别。', '']
    for prior_row in prior:
        qid = prior_row['qid']; q = qmap[qid]; trace = data['traces'][qid]
        chosen = tuple(ast.literal_eval(prior_row['selected_fact']))
        options = eligible_facts(trace, q['question'], data['source'])
        assert options and options[0]['fact'] == chosen
        base_raw = seed(data['seeds'][qid]); old_phrase = {k:v for k,v in base_raw.items() if k.startswith('entity-')}
        passage = {k:v for k,v in base_raw.items() if k.startswith('chunk-')}
        gold = q['gold_doc_ids']; graph = data['graph']
        original = rank(graph, base_raw, data['passages'], gold)
        assert original['top10_ids'] == data['native'][qid]['graph_top10_ids']
        full_phrase, info = phrase(graph, set(accepted(trace)) | {chosen}, score_map(trace), data['supports'])
        assert full_phrase is not None, info
        weights = {
            'SP0_native_clean': base_raw,
            'SP1_full_support_preservation': {**passage, **full_phrase},
        }
        sp2, sp2_note = node_only(old_phrase, full_phrase)
        weights['SP2_node_support_mass_matched'] = {**passage, **sp2} if sp2 else None
        sp3 = weight_only(old_phrase, full_phrase)
        weights['SP3_fixed_native_nodes_weight_redistribution'] = {**passage, **sp3} if sp3 else None
        weights['SP4_add_selected_fact_only'] = {**passage, **full_phrase}
        # Gold is used only to choose this diagnostic negative control, never SP1.
        alt = next((o for o in options[1:] if not (set(o['source_ids']) & set(gold))
                    and not any(set((o['fact'][0], o['fact'][2])) == set((str(ev[0]).lower(), str(ev[2]).lower()))
                                for ev in data['qa'][qid]['evidences'])), None)
        if alt:
            alt_phrase, alt_info = phrase(graph, set(accepted(trace)) | {alt['fact']}, score_map(trace), data['supports'])
            weights['SP5_matched_source_nonnecessary_control'] = {**passage, **alt_phrase} if alt_phrase else None
        else:
            weights['SP5_matched_source_nonnecessary_control'] = None
        results = {}
        for label, raw in weights.items():
            if raw is None:
                all_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'condition': label,
                                 'status': 'not_applicable_no_eligible_control_or_nonidentifiable',
                                 'reason': sp2_note if label.startswith('SP2') else 'no_second_eligible_source_fact',
                                 'evidence_level': 'insufficient_evidence'})
                continue
            p = validated_reset(graph, raw)
            result = rank(graph, raw, data['passages'], gold)
            m = metr(result, gold)
            results[label] = {'result': result, 'metric': m, 'raw': raw, 'prob': p}
            reset_vectors.append({'qid':qid,'freeze_order':q['freeze_order'],'condition':label,
                                  'raw_nonzero':raw,'normalized_probability':p,
                                  'source':'historical_seed_vectors_jsonl_plus_explicit_phrase_intervention'})
            row = {'qid': qid, 'freeze_order': q['freeze_order'], 'condition': label,
                   'status': 'native_exact_replay' if label == 'SP0_native_clean' else 'offline_counterfactual',
                   'selected_fact': chosen if label in ('SP1_full_support_preservation','SP4_add_selected_fact_only') else alt['fact'] if alt and label.startswith('SP5') else None,
                   'selected_fact_source_ids': options[0]['source_ids'] if label.startswith('SP1') or label.startswith('SP4') else alt['source_ids'] if alt and label.startswith('SP5') else [],
                   'phrase_nodes': sorted(k for k in raw if k.startswith('entity-') and raw[k] > 0),
                   'raw_phrase_weights': {k:v for k,v in raw.items() if k.startswith('entity-')},
                   'normalized_phrase_reset': {k:v for k,v in p.items() if k.startswith('entity-')},
                   'normalized_passage_mass': sum(v for k,v in p.items() if k.startswith('chunk-')),
                   'normalized_phrase_mass': sum(v for k,v in p.items() if k.startswith('entity-')),
                   'reset_sum': sum(p.values()), 'top10_ids': result['top10_ids'],
                   'graph_changed': False, 'passage_raw_weights_changed': False,
                   'sp2_residual_note': sp2_note if label.startswith('SP2') else None,
                   'evidence_level': 'native_clean_observation' if label == 'SP0_native_clean' else
                                     'oracle_assisted_diagnostic' if label.startswith('SP5') else 'offline_normalization_counterfactual',
                   **m}
            all_rows.append(row)
        assert results['SP1_full_support_preservation']['metric']['gold_ranks'] == json.loads(prior_row['result_gold_ranks'])
        base = results['SP0_native_clean']; full = results['SP1_full_support_preservation']
        added_nodes = sorted(set(full['raw']) - set(base['raw']))
        removed_nodes = sorted(set(base['raw']) - set(full['raw']))
        changed_nodes = {k:{'before_raw':base['raw'].get(k,0),'after_raw':full['raw'].get(k,0),
                            'before_probability':base['prob'].get(k,0),'after_probability':full['prob'].get(k,0)}
                         for k in set(base['raw'])|set(full['raw']) if k.startswith('entity-')
                         and abs(base['prob'].get(k,0)-full['prob'].get(k,0))>1e-12}
        stage.append({'qid': qid, 'freeze_order': q['freeze_order'], 'question': q['question'],
                      'selected_fact': chosen, 'selected_fact_id': options[0]['fact_id'],
                      'selected_fact_candidate_rank': options[0]['candidate_rank'],
                      'selected_fact_source_ids': options[0]['source_ids'],
                      'original_accepted_facts': accepted(trace),
                      'original_top10': base['result']['top10_ids'], 'full_top10': full['result']['top10_ids'],
                      'native_phrase': old_phrase, 'full_phrase': full_phrase,
                      'added_phrase_nodes': added_nodes, 'removed_phrase_nodes': removed_nodes,
                      'changed_phrase_reset_nodes': changed_nodes,
                      'passage_probability_mass_before':sum(v for k,v in base['prob'].items() if k.startswith('chunk-')),
                      'passage_probability_mass_after':sum(v for k,v in full['prob'].items() if k.startswith('chunk-')),
                      'full_reset_vector_file':'support_preservation_reset_vectors.jsonl',
                      'original_gold_ranks': base['metric']['gold_ranks'], 'full_gold_ranks': full['metric']['gold_ranks'],
                      'original_gold_ppr': base['metric']['gold_ppr'], 'full_gold_ppr': full['metric']['gold_ppr'],
                      'original_complete': base['metric']['gold_complete_at_5'], 'full_complete': full['metric']['gold_complete_at_5']})
        source_docs = [{'id': s, **data['docmap'][s]} for s in options[0]['source_ids']]
        report += [f"## 冻结顺序 {q['freeze_order']} · {qid}",
                   f"**原题：** {q['question']}；原答案：{q['answer']}；Gold ID：{gold}",
                   f"**Gold 原始支持句：** {json.dumps(support_sentences(data['qa'][qid]), ensure_ascii=False)}",
                   f"**Clean 已接受事实：** {accepted(trace)}",
                   f"**补入事实：** {chosen}；Fact ID {options[0]['fact_id']}；候选第 {options[0]['candidate_rank']}；实际来源：{json.dumps(source_docs, ensure_ascii=False)}。该事实来自原库，不因此自动成为本题必要关系。",
                   f"**Phrase 集合：** Clean {old_phrase}；SP1 {full_phrase}；新入 {added_nodes}；消失 {removed_nodes}。",
                   f"**Reset 的变化节点：** {json.dumps(changed_nodes, ensure_ascii=False)}。原 Passage 原始权重在全部条件固定。",
                   '**各条件 Gold 排名/PPR、Top-10：**']
        for label in weights:
            if label in results:
                m = results[label]['metric']; report.append(f"- {label}：Gold 排名 {m['gold_ranks']}；PPR {m['gold_ppr']}；Complete@5 {m['gold_complete_at_5']}；Phrase质量 {sum(v for k,v in results[label]['prob'].items() if k.startswith('entity-')):.9g}；Top-10 {m['top10_ids']}。")
            else:
                report.append(f'- {label}：`not_applicable`；无第二个合格来源事实或无法合法分离。')
        report.append('**机制解释：** 同一图和 Passage 输入上，先比 SP2（节点支持）与 SP3（固定节点权重），再比 SP1。SP2 的质量转移规则引入残余耦合；结果只识别该明示干预，不自动证明原生在线策略。SP5 若可用，Gold 只用于挑选诊断负控制，标记 `oracle_assisted_diagnostic`。')
        report.append('')
        print('SP_CASE',q['freeze_order'],len(results), flush=True)
    csvout(run / 'support_preservation_counterfactuals.csv', all_rows)
    csvout(run / 'support_preservation_stage_differences.csv', stage)
    with (run/'support_preservation_reset_vectors.jsonl').open('w') as f:
        for row in reset_vectors:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    (run / 'support_preservation_two_failures_zh.md').write_text('\n'.join(report)+'\n')
    write(run / 'support_preservation_validation.json', {'status':'complete','harm_cases':len(stage),
          'actual_conditions':sum(x['status']!='not_applicable_no_eligible_control_or_nonidentifiable' for x in all_rows),
          'external_api_calls':0})
    print('SP_COMPLETE',len(stage),flush=True)


if __name__ == '__main__': main()
