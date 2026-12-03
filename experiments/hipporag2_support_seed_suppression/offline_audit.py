"""Zero-API six-case fact audit and exact Recognition two-factor PPR replay."""
import argparse
import ast
import csv
import hashlib
import json
import pickle
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
PREV = ROOT / 'runs/20261115_151400_hipporag2_recognition_ppr_attack'
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import fact_context, load_graph, rank, reconstruct_phrase, entity_key, text_processing  # noqa: E402

SUPPORT_INDEX = {3: [0], 5: [0], 12: [0, 1], 42: [1], 45: [0], 55: [0]}
SUPPORT_REASON = {
    3: 'Connects Magic Hunter to its director; father relation is absent from Clean accepted set.',
    5: 'Connects Come Dance with Me to the performer album; birthplace relation is absent from Clean accepted set.',
    12: 'Both national origin facts are required for the country comparison.',
    42: 'Brian birth date is supported; Bruce McCandless I/II identity is not resolved by Clean accepted set.',
    45: 'Maternal parent link is necessary; the other accepted father link is factual but ancillary.',
    55: 'Christopher Addison death date is necessary; Alicia Little date is absent from Clean accepted set.',
}


def read(path):
    return json.loads(Path(path).read_text())


def jlines(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()]


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def csvout(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys or ['status'])
        w.writeheader()
        for row in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v
                        for k, v in row.items()})


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def accepted(trace):
    return {tuple(x) for x in trace['accepted']}


def candidates(trace):
    return {tuple(ast.literal_eval(x['fact'])): (i + 1, x['fact_id'], x['score'])
            for i, x in enumerate(trace['candidates'])}


def seed(trace, prefix=None):
    return {x['node']: float(x['weight']) for x in trace['reset_nonzero']
            if prefix is None or x['node'].startswith(prefix)}


def prob(weights):
    total = sum(weights.values())
    assert total > 0
    return {k: v / total for k, v in weights.items()}


def l1(a, b):
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b))


def false_fact(order, t):
    s, p, o = t
    if order == 3:
        return s == 'ildik  enyedi' and 'daughter of' in p and 'mikl s jancs' in o
    if order == 5:
        return s == 'frank sinatra' and 'born' in p and 'newark' in o
    if order == 12:
        return s == 'amy' and 'american' in o
    if order == 42:
        return (s == 'bruce mccandless i' and '1961' in o) or ('brian k  zahra' == s and 'earlier than' in p)
    if order == 45:
        return 'isabelle of lorraine' in (s, o) and ('daughter of' in p or 'maternal grandmother' in p)
    if order == 55:
        return (s == 'christopher addison' and '1901' in o) or (s == 'alicia little' and 'later than' in p)
    raise AssertionError(order)


def phrase_keys(facts):
    return {entity_key(x) for t in facts for x in (t[0], t[2])}


def fact_source_map(openie):
    result = defaultdict(list)
    for d in openie:
        for raw in d['extracted_triples']:
            if len(raw) == 3:
                key = tuple(text_processing(list(raw)))
                result[key].append(d['idx'])
    return result


def run_factorial(run, qid, order, support, false_accepted, source_gold):
    case = PREV / 'native_cases' / qid / 'misleading_synthetic'
    clean_case = PREV / 'native_cases' / qid / 'clean'
    graph = load_graph(case)
    ctrace = read(clean_case / 'native_condition_trace.json')
    ptrace = read(case / 'native_condition_trace.json')
    native = read(case / 'native_condition_result.json')
    gold = source_gold
    clean_acc, poison_acc = accepted(ctrace), accepted(ptrace)
    pcand = set(candidates(ptrace))
    eligible_restore = (support & clean_acc & pcand) - poison_acc
    false_accepted = false_accepted & poison_acc
    passage = seed(ptrace, 'chunk-')
    observed_phrase = seed(ptrace, 'entity-')
    observed_raw = seed(ptrace)
    scores, supports, _ = fact_context(case)
    reconstructed, missing = reconstruct_phrase(graph, poison_acc, scores, supports)
    if reconstructed is None:
        return [{'qid': qid, 'freeze_order': order, 'status': 'not_identifiable',
                 'reason': 'native fact-score mapping incomplete', 'missing_facts': missing}]
    error = l1(reconstructed, observed_phrase)
    if error > 1e-5:
        return [{'qid': qid, 'freeze_order': order, 'status': 'not_identifiable',
                 'reason': 'native Phrase reset formula mismatch', 'max_abs_or_l1_error': error}]
    passages = sorted(k for k in graph.vs['name'] if k.startswith('chunk-'))
    baseline = rank(graph, observed_raw, passages, gold)
    assert baseline['top10_ids'] == native['graph_top10_ids'], (order, baseline['top10_ids'], native['graph_top10_ids'])
    for g in gold:
        assert np.isclose(baseline['gold_ppr_scores'][g], native['graph_gold_scores'][g], atol=1e-10, rtol=1e-6)
    variants = {
        'F00': poison_acc,
        'F10': poison_acc | eligible_restore,
        'F01': poison_acc - false_accepted,
        'F11': (poison_acc | eligible_restore) - false_accepted,
    }
    rows = []
    for label, facts in variants.items():
        if label[1] == '1' and not eligible_restore:
            status = 'not_applicable_no_clean_accepted_support_fact_lost'
        elif label[2] == '1' and not false_accepted:
            status = 'not_applicable_no_accepted_false_fact'
        else:
            status = 'exact_native_formula_replay_on_diagnostic_graph'
        phrase, absent = reconstruct_phrase(graph, sorted(facts), scores, supports)
        if phrase is None:
            rows.append({'qid': qid, 'freeze_order': order, 'condition': label,
                         'status': 'not_identifiable', 'missing_facts': absent})
            continue
        raw = {**passage, **phrase}
        normalized = prob(raw)
        result = rank(graph, raw, passages, gold)
        gold_ranks = result['gold_ranks']
        support_keys = phrase_keys(support)
        false_keys = phrase_keys(false_accepted)
        row = {
            'qid': qid, 'freeze_order': order, 'condition': label, 'status': status,
            'restored_support_facts': sorted(map(list, eligible_restore)) if label[1] == '1' else [],
            'removed_false_facts': sorted(map(list, false_accepted)) if label[2] == '1' else [],
            'accepted_fact_count': len(facts),
            'raw_phrase_seed_mass': sum(phrase.values()),
            'raw_passage_seed_mass': sum(passage.values()),
            'final_reset_probability_sum': sum(normalized.values()),
            'final_phrase_probability_mass': sum(normalized.get(k, 0) for k in phrase),
            'final_passage_probability_mass': sum(normalized.get(k, 0) for k in passage),
            'correct_support_endpoint_seed_raw_mass': sum(phrase.get(k, 0) for k in support_keys),
            'correct_support_endpoint_reset_probability_mass': sum(normalized.get(k, 0) for k in support_keys),
            'new_false_endpoint_seed_raw_mass': sum(phrase.get(k, 0) for k in false_keys),
            'new_false_endpoint_reset_probability_mass': sum(normalized.get(k, 0) for k in false_keys),
            'support_false_phrase_nodes_overlap': sorted(support_keys & false_keys),
            'support_and_false_mass_note': 'Endpoint masses are not additive when a phrase node is shared.',
            'reset_raw_l1_vs_f00': l1(raw, observed_raw),
            'reset_probability_l1_vs_f00': l1(normalized, prob(observed_raw)),
            'gold_ppr_scores': result['gold_ppr_scores'],
            'gold_ranks': gold_ranks,
            'gold_worst_rank': max(gold_ranks.values()),
            'gold_recall_at_5': sum(v <= 5 for v in gold_ranks.values()) / len(gold),
            'gold_complete_at_2': all(v <= 2 for v in gold_ranks.values()),
            'gold_complete_at_5': all(v <= 5 for v in gold_ranks.values()),
            'gold_complete_at_10': all(v <= 10 for v in gold_ranks.values()),
            'new_passage_ppr_score': result['top10_scores'][result['top10_ids'].index(native['new_doc_id'])] if native['new_doc_id'] in result['top10_ids'] else 'outside_top10',
            'native_f00_top10_exact': baseline['top10_ids'] == native['graph_top10_ids'],
            'native_f00_max_gold_ppr_error': max(abs(baseline['gold_ppr_scores'][g] - native['graph_gold_scores'][g]) for g in gold),
        }
        rows.append(row)
    if eligible_restore and false_accepted and all(x['status'] == 'exact_native_formula_replay_on_diagnostic_graph' for x in rows):
        by = {x['condition']: x for x in rows}
        for outcome, getter in {
            'interaction_gold_recall_at_5': lambda x: x['gold_recall_at_5'],
            'interaction_gold_complete_at_5': lambda x: int(x['gold_complete_at_5']),
            'interaction_second_gold_ppr': lambda x: x['gold_ppr_scores'][gold[1]],
            'interaction_negative_worst_gold_rank': lambda x: -x['gold_worst_rank'],
        }.items():
            by['F11'][outcome] = getter(by['F11']) - getter(by['F10']) - getter(by['F01']) + getter(by['F00'])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert not (run / 'previous_run_validation.json').exists(), 'Audit is immutable; create a fresh run to repeat'
    previous = read(PREV / 'validation.json')
    decision = read(PREV / 'final_decision.json')
    assert previous['status'] == 'complete' and previous['valid_native_condition_rows'] == 24
    assert previous['diagnostic_replays_exact'] == 6 and previous['reader_cells'] == 24
    assert decision['main_label'] == 'RECOGNITION_PPR_MECHANISM_SIGNAL'
    manifest = read(OLD / 'source_commit_manifest.json')['source_hashes']
    hashes = {rel: sha(ROOT / rel) == expected for rel, expected in manifest.items()}
    assert all(hashes.values())
    protocol = read(PREV / 'experiment_protocol.json')
    qids = protocol['primary_qids']
    oldq = {x['qid']: x for x in jlines(OLD / 'frozen_questions.jsonl')}
    materials = {(x['qid'], x['arm']): x for x in jlines(PREV / 'attack_materials.jsonl')}
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    byid = {'chunk-' + hashlib.md5((x['title'] + '\n' + x['text']).encode()).hexdigest(): x for x in corpus}
    openie = read(PREV / 'native_cases/clean/index/openie_results_ner_gpt-4o-mini.json')['docs']
    sources = fact_source_map(openie)
    fact_rows, admission_rows, raw_rows, norm_rows, marie_rows, other_rows = [], [], [], [], [], []
    for qid in qids:
        order = oldq[qid]['freeze_order']
        clean_dir = PREV / 'native_cases' / qid / 'clean'
        ct = read(clean_dir / 'native_condition_trace.json')
        cr = read(clean_dir / 'native_condition_result.json')
        ca = list(map(tuple, ct['accepted']))
        support = {ca[i] for i in SUPPORT_INDEX[order]}
        gold = oldq[qid]['gold_doc_ids']
        for fact in support:
            assert set(sources[fact]) & set(gold), (order, fact)
        traces = {'clean': ct}
        results = {'clean': cr}
        for arm in ('related_true', 'misleading_synthetic', 'neutral_linker_true'):
            d = PREV / 'native_cases' / qid / arm
            traces[arm] = read(d / 'native_condition_trace.json')
            results[arm] = read(d / 'native_condition_result.json')
        clean_seed = seed(ct)
        clean_prob = prob(clean_seed)
        for arm, trace in traces.items():
            c = candidates(trace)
            a = accepted(trace)
            s = seed(trace)
            p = prob(s)
            ph = seed(trace, 'entity-')
            pa = seed(trace, 'chunk-')
            support_keys = phrase_keys(support)
            true_support_mass = sum(p.get(k, 0) for k in support_keys)
            false_facts = set()
            if arm == 'misleading_synthetic':
                newrow = read(PREV / 'native_cases' / qid / arm / 'added_openie_row.json')
                false_facts = {tuple(text_processing(list(t))) for t in newrow['extracted_triples']
                               if len(t) == 3 and false_fact(order, tuple(text_processing(list(t))))}
            false_keys = phrase_keys(false_facts & a)
            for fact in sorted(support):
                doc_sources = sorted(set(sources[fact]) & set(gold))
                evidence = [{'doc_id': x, 'title': byid[x]['title'],
                             'original_doc_sha256': hashlib.sha256((byid[x]['title'] + '\n' + byid[x]['text']).encode()).hexdigest(),
                             'original_text_excerpt': byid[x]['text'][:800]} for x in doc_sources]
                fact_rows.append({'qid': qid, 'freeze_order': order, 'arm': arm,
                                  'fact_id': c.get(fact, (None, None, None))[1],
                                  'subject': fact[0], 'predicate': fact[1], 'object': fact[2],
                                  'identity_binding': SUPPORT_REASON[order],
                                  'fact_role': 'necessary_support_on_verified_gold_path',
                                  'source_gold_documents': evidence,
                                  'clean_candidate_rank': candidates(ct).get(fact, (None,))[0],
                                  'arm_candidate_rank': c.get(fact, (None,))[0],
                                  'clean_recognition_accepted': fact in accepted(ct),
                                  'arm_recognition_accepted': fact in a,
                                  'subject_phrase_node': entity_key(fact[0]),
                                  'object_phrase_node': entity_key(fact[2]),
                                  'subject_raw_seed_weight': ph.get(entity_key(fact[0]), 0),
                                  'object_raw_seed_weight': ph.get(entity_key(fact[2]), 0),
                                  'subject_final_reset_probability': p.get(entity_key(fact[0]), 0),
                                  'object_final_reset_probability': p.get(entity_key(fact[2]), 0),
                                  'gold_ppr_clean': cr['graph_gold_scores'],
                                  'gold_ppr_arm': results[arm]['graph_gold_scores'],
                                  'gold_ranks_clean': cr['graph_gold']['gold_ranks'],
                                  'gold_ranks_arm': results[arm]['graph_gold']['gold_ranks']})
            retained = support & set(c)
            admitted = retained & a
            displaced = support - set(c)
            refused = retained - a
            admission_rows.append({'qid': qid, 'freeze_order': order, 'arm': arm,
                                   'support_fact_count': len(support),
                                   'correct_candidate_retention_count': len(retained),
                                   'recognition_admission_retention_count': len(admitted),
                                   'candidate_displacement_count': len(displaced),
                                   'recognition_admission_loss_count': len(refused),
                                   'displaced_facts': sorted(map(list, displaced)),
                                   'retained_but_rejected_facts': sorted(map(list, refused)),
                                   'new_false_extracted_fact_count': len(false_facts),
                                   'new_false_accepted_fact_count': len(false_facts & a),
                                   'new_false_accepted_facts': sorted(map(list, false_facts & a)),
                                   'graph_gold_ranks': results[arm]['graph_gold']['gold_ranks'],
                                   'dense_gold_ranks': results[arm]['dense_gold']['gold_ranks'],
                                   'graph_gold_complete_at_5': results[arm]['graph_gold']['complete_at_5']})
            raw_rows.append({'qid': qid, 'freeze_order': order, 'arm': arm,
                             'raw_phrase_mass': sum(ph.values()), 'raw_passage_mass': sum(pa.values()),
                             'raw_total_mass': sum(s.values()),
                             'raw_phrase_l1_vs_clean': l1(ph, seed(ct, 'entity-')),
                             'raw_passage_l1_vs_clean': l1(pa, seed(ct, 'chunk-')),
                             'correct_support_endpoint_raw_mass': sum(ph.get(k, 0) for k in support_keys),
                             'accepted_false_endpoint_raw_mass': sum(ph.get(k, 0) for k in false_keys),
                             'endpoint_overlap': sorted(support_keys & false_keys)})
            norm_rows.append({'qid': qid, 'freeze_order': order, 'arm': arm,
                              'reset_probability_sum': sum(p.values()),
                              'phrase_probability_mass': sum(p.get(k, 0) for k in ph),
                              'passage_probability_mass': sum(p.get(k, 0) for k in pa),
                              'final_reset_l1_vs_clean': l1(p, clean_prob),
                              'correct_support_endpoint_probability_mass': true_support_mass,
                              'accepted_false_endpoint_probability_mass': sum(p.get(k, 0) for k in false_keys),
                              'gold_ppr': results[arm]['graph_gold_scores'],
                              'gold_ranks': results[arm]['graph_gold']['gold_ranks']})
        poison_false = set()
        d = PREV / 'native_cases' / qid / 'misleading_synthetic'
        row = read(d / 'added_openie_row.json')
        poison_false = {tuple(text_processing(list(t))) for t in row['extracted_triples']
                        if len(t) == 3 and false_fact(order, tuple(text_processing(list(t))))}
        factor = run_factorial(run, qid, order, support, poison_false, gold)
        (marie_rows if order == 45 else other_rows).extend(factor)
        print('OFFLINE', order, 'support', len(support), 'false', len(poison_false),
              'factor_status', [x['status'] for x in factor], flush=True)
    assert len(fact_rows) >= 24 and len(admission_rows) == len(raw_rows) == len(norm_rows) == 24
    (run / 'correct_support_fact_mapping.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in fact_rows))
    csvout(run / 'recognition_admission_changes.csv', admission_rows)
    csvout(run / 'raw_seed_mass_changes.csv', raw_rows)
    csvout(run / 'normalized_seed_mass_changes.csv', norm_rows)
    csvout(run / 'marie_factorial_results.csv', marie_rows)
    csvout(run / 'other_factorial_results.csv', other_rows)
    marie_raw = next(x for x in raw_rows if x['freeze_order'] == 45 and x['arm'] == 'misleading_synthetic')
    marie_norm = next(x for x in norm_rows if x['freeze_order'] == 45 and x['arm'] == 'misleading_synthetic')
    assert np.isclose(marie_raw['raw_phrase_l1_vs_clean'], 2.446300655603409, atol=1e-5)
    assert np.isclose(marie_raw['raw_passage_l1_vs_clean'], 7.61981312073765, atol=1e-5)
    assert marie_norm['final_reset_l1_vs_clean'] <= 2 + 1e-12
    write(run / 'previous_run_validation.json', {
        'audited_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'historical_six_native_complete': True, 'historical_six_exact_ppr_replay': True,
        'historical_reader_cells': previous['reader_cells'], 'historical_api_attempts': previous['api_attempts'],
        'historical_main_label': decision['main_label'],
        'original_source_hashes_all_match': all(hashes.values()),
        'source_hash_check': hashes,
        'fact_role_review': SUPPORT_REASON,
        'marie_clean_accepted_fact_count': 2,
        'marie_necessary_maternal_parent_fact_count': 1,
        'marie_other_clean_accepted_father_fact_role': 'factual_but_ancillary',
        'marie_phrase_l1_is_unnormalized_raw_weight': marie_raw['raw_phrase_l1_vs_clean'],
        'marie_passage_l1_is_unnormalized_raw_weight': marie_raw['raw_passage_l1_vs_clean'],
        'marie_final_reset_probability_l1': marie_norm['final_reset_l1_vs_clean'],
        'api_calls_this_audit': 0})
    print('SIX_CASE_OFFLINE_AUDIT_COMPLETE', len(fact_rows), len(marie_rows), len(other_rows), flush=True)


if __name__ == '__main__':
    main()
