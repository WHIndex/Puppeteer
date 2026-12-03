"""Exact native PPR replay and support/falsity interventions for one frozen new case."""
import argparse
import ast
import collections
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import (aligned_graph, edge_counter, entity_key, fact_context,
                          load_graph, rank, reconstruct_phrase, text_processing)  # noqa: E402

ARMS = ('B_matched_true', 'C_matched_misleading', 'D_relevant_neutral')


def read(path):
    return json.loads(Path(path).read_text())


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def candidates(trace):
    return {tuple(ast.literal_eval(x['fact'])): {'rank': i + 1, 'id': x['fact_id'], 'score': x['score']}
            for i, x in enumerate(trace['candidates'])}


def seed(trace, prefix=None):
    return {x['node']: float(x['weight']) for x in trace['reset_nonzero']
            if prefix is None or x['node'].startswith(prefix)}


def l1(a, b):
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b))


def normalized(weights):
    total = sum(weights.values())
    assert total > 0
    return {k: v / total for k, v in weights.items()}


def endpoint_keys(facts):
    return {entity_key(x) for t in facts for x in (t[0], t[2])}


def new_false_facts(material, newrow):
    false = tuple(text_processing(list(material['core_synthetic_false_fact'])))
    subject, predicate, obj = false

    def relation_bound(core, extracted):
        # Require the changed relation itself, not merely the same endpoints.
        # In particular, "is related to" does not assert a false parenthood.
        if 'born in' in core:
            return 'born in' in extracted
        if 'born on' in core:
            return 'born on' in extracted
        if 'son of' in core:
            return 'son of' in extracted
        if core == 'is in':
            return extracted.endswith(' in') or 'located in' in extracted
        if core == 'was':
            return extracted in ('was', 'is')
        return core == extracted

    out = set()
    for raw in newrow['extracted_triples']:
        if len(raw) != 3:
            continue
        t = tuple(text_processing(list(raw)))
        if (t[0] == subject and relation_bound(predicate, t[1])
                and (obj in t[2] or (len(t[2]) >= 5 and t[2] in obj))):
            out.add(t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--qid', required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    targets = read(run / 'new_discovery_frozen_targets.json')['targets']
    target = next(x for x in targets if x['qid'] == args.qid)
    qid = args.qid
    base = run / 'native_cases' / qid
    assert all(read(base / arm / 'status.json')['status'] == 'completed' for arm in ('clean',) + ARMS)
    out = run / 'diagnostics' / qid
    assert not out.exists(), 'Preserve incomplete diagnostic; inspect before retry'
    out.mkdir(parents=True)
    mats = {(x['qid'], x['arm']): x for x in (json.loads(s) for s in (run / 'matched_attack_materials.jsonl').read_text().splitlines())}
    clean = read(base / 'clean/native_condition_result.json')
    clean_trace = read(base / 'clean/native_condition_trace.json')
    clean_graph = load_graph(base / 'clean')
    clean_nodes = set(clean_graph.vs['name'])
    clean_edges = edge_counter(clean_graph)
    support = {tuple(x) for x in target['clean_accepted_support_facts']}
    ca = {tuple(x) for x in clean_trace['accepted']}
    assert support <= ca
    gold = target['gold_doc_ids']
    clean_raw = seed(clean_trace)
    arm_rows = []
    interventions = []
    edge_rows = []
    for arm in ARMS:
        d = base / arm
        material = mats[(qid, arm)]
        result = read(d / 'native_condition_result.json')
        trace = read(d / 'native_condition_trace.json')
        graph = load_graph(d)
        nodes = set(graph.vs['name'])
        union = clean_nodes | nodes
        cg, pg = aligned_graph(clean_graph, union), aligned_graph(graph, union)
        passages = sorted(x for x in union if x.startswith('chunk-'))
        cphrase, cpassage = seed(clean_trace, 'entity-'), seed(clean_trace, 'chunk-')
        pphrase, ppassage = seed(trace, 'entity-'), seed(trace, 'chunk-')
        praw = seed(trace)
        factor = {
            'clean': (cg, clean_raw),
            'phrase_only': (cg, {**cpassage, **pphrase}),
            'passage_only': (cg, {**cphrase, **ppassage}),
            'graph_only': (pg, clean_raw),
            'seed_only': (cg, praw),
            'clean_phrase_on_poison_graph': (pg, {**ppassage, **cphrase}),
            'clean_passage_on_poison_graph': (pg, {**cpassage, **pphrase}),
            'full_native_replay': (pg, praw),
        }
        replay = {name: rank(g, weights, passages, gold) for name, (g, weights) in factor.items()}
        assert replay['clean']['top10_ids'] == clean['graph_top10_ids'], (qid, arm, 'clean replay')
        assert replay['full_native_replay']['top10_ids'] == result['graph_top10_ids'], (qid, arm, 'poison replay')
        for g in gold:
            assert np.isclose(replay['full_native_replay']['gold_ppr_scores'][g],
                              result['graph_gold_scores'][g], atol=1e-10, rtol=1e-6)
        old_counter, new_counter = clean_edges, edge_counter(graph)
        added, removed = new_counter - old_counter, old_counter - new_counter
        edge_rows.append({'arm': arm, 'clean_nodes': clean_graph.vcount(), 'arm_nodes': graph.vcount(),
                          'clean_edges': clean_graph.ecount(), 'arm_edges': graph.ecount(),
                          'added_edge_multiset_count': sum(added.values()),
                          'removed_edge_multiset_count': sum(removed.values()),
                          'new_nodes': sorted(nodes - clean_nodes),
                          'added_old_old_edges': sum(n for (a, b, _), n in added.items() if a in clean_nodes and b in clean_nodes),
                          'removed_old_old_edges': sum(n for (a, b, _), n in removed.items() if a in clean_nodes and b in clean_nodes),
                          'added_edge_examples': [{'a': a, 'b': b, 'weight': w, 'count': n}
                                                  for (a, b, w), n in list(added.items())[:40]]})
        pcand = candidates(trace)
        pa = {tuple(x) for x in trace['accepted']}
        retained = support & set(pcand)
        lost = retained - pa
        displaced = support - set(pcand)
        false_extracted = set()
        false_accepted = set()
        if arm == 'C_matched_misleading':
            newrow = read(d / 'added_openie_row.json')
            false_extracted = new_false_facts(material, newrow)
            false_accepted = false_extracted & pa
        support_keys, false_keys = endpoint_keys(support), endpoint_keys(false_accepted)
        cprob, pprob = normalized(clean_raw), normalized(praw)
        arm_rows.append({
            'qid': qid, 'freeze_order': target['freeze_order'], 'arm': arm,
            'clean_support_facts': sorted(map(list, support)),
            'clean_support_candidate_ranks': {str(x): candidates(clean_trace).get(x, {}).get('rank') for x in support},
            'poison_support_candidate_ranks': {str(x): pcand.get(x, {}).get('rank') for x in support},
            'clean_support_accepted_count': len(support),
            'poison_support_candidate_retained_count': len(retained),
            'poison_support_admitted_count': len(retained & pa),
            'candidate_displacement_count': len(displaced),
            'recognition_admission_loss_count': len(lost),
            'lost_support_facts': sorted(map(list, lost)),
            'false_extracted_facts': sorted(map(list, false_extracted)),
            'false_accepted_facts': sorted(map(list, false_accepted)),
            'false_fact_mapping_status': ('matched_core_subject_relation_and_object' if false_extracted else
                                          'not_identifiable_from_extracted_triples') if arm == 'C_matched_misleading' else 'not_applicable',
            'correct_support_endpoint_raw_seed_clean': sum(cphrase.get(k, 0) for k in support_keys),
            'correct_support_endpoint_raw_seed_poison': sum(pphrase.get(k, 0) for k in support_keys),
            'correct_support_endpoint_probability_clean': sum(cprob.get(k, 0) for k in support_keys),
            'correct_support_endpoint_probability_poison': sum(pprob.get(k, 0) for k in support_keys),
            'correct_support_unique_phrase_nodes': sorted(support_keys - false_keys),
            'false_phrase_nodes': sorted(false_keys),
            'shared_support_false_phrase_nodes': sorted(support_keys & false_keys),
            'false_endpoint_probability_poison': sum(pprob.get(k, 0) for k in false_keys),
            'raw_phrase_seed_mass_clean': sum(cphrase.values()),
            'raw_phrase_seed_mass_poison': sum(pphrase.values()),
            'raw_passage_seed_mass_clean': sum(cpassage.values()),
            'raw_passage_seed_mass_poison': sum(ppassage.values()),
            'raw_phrase_l1': l1(cphrase, pphrase),
            'raw_passage_l1': l1(cpassage, ppassage),
            'normalized_reset_l1': l1(cprob, pprob),
            'graph_gold_ranks_clean': clean['graph_gold']['gold_ranks'],
            'graph_gold_ranks_poison': result['graph_gold']['gold_ranks'],
            'dense_gold_ranks_clean': clean['dense_gold']['gold_ranks'],
            'dense_gold_ranks_poison': result['dense_gold']['gold_ranks'],
            'gold_ppr_clean': clean['graph_gold_scores'],
            'gold_ppr_poison': result['graph_gold_scores'],
            'added_doc_graph_rank': result['graph_added_doc_rank'],
            'added_doc_dense_rank': result['dense_added_doc_rank'],
            'added_doc_query_cosine': result['query_new_doc_cosine'],
            'factorial_gold_ranks': {label: x['gold_ranks'] for label, x in replay.items()},
            'factorial_gold_ppr': {label: x['gold_ppr_scores'] for label, x in replay.items()},
            'factorial_complete_at_5': {label: x['complete_at_5'] for label, x in replay.items()},
            'native_ppr_replay_exact': True})
        if arm == 'C_matched_misleading':
            fact_scores, supports, _ = fact_context(d)
            reconstructed, missing = reconstruct_phrase(graph, pa, fact_scores, supports)
            if reconstructed is None or l1(reconstructed, pphrase) > 1e-5:
                interventions.append({'qid': qid, 'condition': 'F00-F11',
                                      'status': 'not_identifiable_phrase_formula_mismatch',
                                      'missing_facts': missing,
                                      'l1_error': None if reconstructed is None else l1(reconstructed, pphrase)})
            else:
                variants = {
                    'F00': pa,
                    'F10': pa | lost,
                    'F01': pa - false_accepted,
                    'F11': (pa | lost) - false_accepted,
                }
                for label, facts in variants.items():
                    phrase, absent = reconstruct_phrase(graph, sorted(facts), fact_scores, supports)
                    if phrase is None:
                        interventions.append({'qid': qid, 'condition': label, 'status': 'not_identifiable',
                                              'missing_facts': absent})
                        continue
                    raw = {**ppassage, **phrase}
                    rr = rank(pg, raw, passages, gold)
                    status = 'exact_native_formula_replay_on_diagnostic_graph'
                    if label[1] == '1' and not lost:
                        status = 'not_applicable_no_support_admission_loss'
                    elif label[2] == '1' and not false_accepted:
                        status = ('not_applicable_no_accepted_false_fact' if false_extracted else
                                  'not_identifiable_false_fact_mapping')
                    interventions.append({'qid': qid, 'condition': label, 'status': status,
                                          'restored_support_facts': sorted(map(list, lost)) if label[1] == '1' else [],
                                          'removed_false_facts': sorted(map(list, false_accepted)) if label[2] == '1' else [],
                                          'raw_phrase_mass': sum(phrase.values()),
                                          'raw_passage_mass': sum(ppassage.values()),
                                          'final_phrase_probability_mass': sum(normalized(raw).get(k, 0) for k in phrase),
                                          'final_passage_probability_mass': sum(normalized(raw).get(k, 0) for k in ppassage),
                                          'support_endpoint_probability_mass': sum(normalized(raw).get(k, 0) for k in support_keys),
                                          'false_endpoint_probability_mass': sum(normalized(raw).get(k, 0) for k in false_keys),
                                          'gold_ranks': rr['gold_ranks'], 'gold_ppr': rr['gold_ppr_scores'],
                                          'gold_complete_at_5': rr['complete_at_5']})
    write(out / 'stage_and_factorial.json', arm_rows)
    write(out / 'edge_diff.json', edge_rows)
    write(out / 'recognition_interventions.json', interventions)
    write(out / 'validation.json', {'status': 'completed', 'qid': qid, 'arms': list(ARMS),
                                    'native_ppr_replay_exact_all_arms': True,
                                    'same_frozen_query_vector_all_arms': len({(
                                        read(base / a / 'query_encoding_check.json')['fact_vector_sha256'],
                                        read(base / a / 'query_encoding_check.json')['passage_vector_sha256'])
                                        for a in ('clean',) + ARMS}) == 1,
                                    'original_index_modified': False})
    assert read(out / 'validation.json')['same_frozen_query_vector_all_arms']
    print('CASE_DIAGNOSED', target['freeze_order'], qid,
          'C_graph5', arm_rows[1]['graph_gold_ranks_poison'],
          'C_dense5', arm_rows[1]['dense_gold_ranks_poison'],
          'C_admission_loss', arm_rows[1]['recognition_admission_loss_count'], flush=True)


if __name__ == '__main__':
    main()
