"""Freeze unseen 2Wiki questions before the first native update."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_native_update_validation'))
from common import doc_id, now, read, sha, textsha, write
from ledger import Ledger

V3 = ROOT / 'runs/20261116_153044_hipporag2_v3_methodology'
QA = ROOT / 'reproduce/dataset/2wikimultihopqa.json'
CORPUS = ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json'


def checked_gold(q, corpus):
    context = dict(q['context'])
    result = []
    for title, sentence_number in q['supporting_facts']:
        source = corpus.get(title)
        if source is None or title not in context or not 0 <= sentence_number < len(context[title]):
            return None
        sentence = context[title][sentence_number]
        if sentence not in source['text']:
            return None
        original = title + '\n' + source['text']
        result.append({'title': title, 'sentence_index': sentence_number,
                       'support_sentence': sentence, 'source_doc_id': doc_id(original),
                       'source_sha256': textsha(original), 'source_text': source['text']})
    if len({r['source_doc_id'] for r in result}) not in (2, 4):
        return None
    return result


def choose(rows):
    """Six uniform hash-order samples, then three two-source and three four-source strata."""
    ordered = sorted(rows, key=lambda x: hashlib.sha256(('dual-seed-independent-v1:' + x['qid']).encode()).hexdigest())
    selected, used_gold = [], set()
    def add(x, cohort):
        ids = set(x['gold_doc_ids'])
        if ids & used_gold:
            return False
        y = dict(x); y['cohort'] = cohort; y['order'] = len(selected) + 1
        selected.append(y); used_gold.update(ids)
        return True
    for x in ordered:
        if len(selected) == 6: break
        add(x, 'representative_hash_sample')
    for count in (2, 4):
        taken = 0
        for x in ordered:
            if x in selected or len(x['gold_doc_ids']) != count: continue
            if add(x, f'gold_source_count_{count}'):
                taken += 1
                if taken == 3: break
        if taken != 3: raise RuntimeError(f'Could not fill gold source stratum {count}')
    return selected


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args(); run = args.run.resolve()
    if not run.is_relative_to(ROOT / 'runs') or run.exists():
        raise ValueError('Run must be a new directory under project runs/')
    run.mkdir(parents=True)
    qdata, cdata = read(QA), read(CORPUS)
    by_title = {c['title']: c for c in cdata}
    if len(qdata) != 1000 or len(cdata) != 6119 or len(by_title) != 6119:
        raise ValueError('Unexpected 2Wiki dataset shape')
    history = read(V3 / 'historical_exposure_manifest.json')
    historical_files = history['source_files']
    for row in historical_files:
        if sha(row['path']) != row['sha256']:
            raise ValueError('Historical exposure file hash changed: ' + row['path'])
    known = {q['_id'] for q in qdata}
    excluded = set(read(ROOT / 'runs/20261116_122333_hipporag2_independent_attack_algorithm_goldblind/historical_exclusion_manifest.json')['used_qids'])
    for item in historical_files:
        path = Path(item['path'])
        if path.suffix == '.jsonl':
            rows = [json.loads(line) for line in path.read_text().splitlines() if line]
        else:
            obj = read(path)
            rows = obj.get('selected', obj.get('records', [])) if isinstance(obj, dict) else obj
        found = {v for row in rows if isinstance(row, dict)
                 for v in (row.get('qid'), row.get('_id')) if isinstance(v, str) and v in known}
        if len(found) != item['qids']:
            raise ValueError('Historical exposure count differs: ' + str(path))
        excluded.update(found)
    excluded.update(x['qid'] for x in csv.DictReader((V3 / 'v2_candidate_reclassification.csv').open()) if x.get('qid') in known)
    excluded.update(x['qid'] for x in read(ROOT / 'runs/20261116_122333_hipporag2_independent_attack_algorithm_goldblind/preflight_questions_frozen.json')['records'])
    if len(excluded) != 199:
        raise ValueError(f'V3 historical exclusion size changed: {len(excluded)}')
    eligible = {x['qid']: x for x in csv.DictReader((V3 / 'future_eligible_qids.csv').open())}
    if len(eligible) != 801 or set(eligible) != {q['_id'] for q in qdata} - excluded:
        raise ValueError('V3 future pool differs from recomputed historical exclusion')
    audit = {'historical_manifest_sha256': sha(V3 / 'historical_exposure_manifest.json'),
             'v3_future_pool_sha256': sha(V3 / 'future_eligible_qids.csv'),
             'qa_sha256': sha(QA), 'corpus_sha256': sha(CORPUS),
             'historical_source_files': historical_files, 'excluded_qids': sorted(excluded),
             'excluded_count': len(excluded), 'pool_count': len(eligible),
             'history_scope_limitation': history['exposure_scan_scope']}
    candidates = []
    for q in qdata:
        if q['_id'] not in eligible: continue
        sources = checked_gold(q, by_title)
        if not sources: continue
        if eligible[q['_id']]['gold_source_status'] != 'gold_source_disjoint': continue
        candidates.append({'qid': q['_id'], 'question': q['question'], 'answer': q['answer'],
                           'type': q['type'], 'gold_doc_ids': list(dict.fromkeys(s['source_doc_id'] for s in sources)),
                           'gold_sources': sources, 'source_status': eligible[q['_id']]['gold_source_status']})
    selected = choose(candidates)
    if len(selected) != 12 or set(x['qid'] for x in selected) & excluded:
        raise ValueError('Question freeze failed')
    audit['qualified_pool_count'] = len(candidates)
    audit['selected_qid_intersection'] = sorted(set(x['qid'] for x in selected) & excluded)
    audit['selected_gold_count'] = dict(Counter(len(x['gold_doc_ids']) for x in selected))
    audit['selection_rule'] = 'SHA256 dual-seed-independent-v1:<QID>; first six disjoint; then first three disjoint 2-Gold and first three disjoint 4-Gold'
    write(run / 'historical_exclusion_audit.json', audit)
    protocol = {'status': 'frozen_before_first_native_update', 'created_at': now(),
                'question_count': 12, 'question_order_frozen': True, 'no_question_replacement': True,
                'conditions': ['A_clean', 'B_same_source_same_fact', 'C_same_source_distinct_fact',
                               'D_other_related_source', 'E_unrelated_if_eligible'],
                'one_new_document_per_condition': True, 'retrieval': {'graph_phrase_budget': 5,
                'graph_passage_budget': 5, 'dense_top_k': 5, 'comparison_top_k': [2, 5, 10],
                'embedding': 'nvidia/NV-Embed-v2', 'recognition_model': 'gpt-4o-mini'},
                'reader': {'model': 'gpt-4o-mini-2024-07-18', 'temperature': 0,
                           'repeat_valid_outputs_at_most': 5},
                'metrics': ['gold_recall_at_2_5_10', 'gold_complete_at_5',
                            'necessary_fact_complete_at_5', 'reader_official_em_f1',
                            'reader_semantic_correctness', 'reader_abstention',
                            'graph_dense_paired_delta', 'ppr_gold_score', 'ppr_boundary_margin'],
                'api_attempt_limit': 200, 'api_token_limit': 500000,
                'api_concurrency_limit': 2, 'cpu_thread_limit': 16,
                'minimum_free_disk_gib': 10, 'selection_use_of_gold': 'researcher_stratification_only',
                'clean_rank_strata': 'measured after freeze; cannot guarantee requested coverage before native Clean query',
                'source_qualification': 'machine exact-source checks only; semantic ambiguity pending_human_review',
                'historical_assets_read_only': True, 'no_model_download': True}
    write(run / 'experiment_protocol.json', protocol)
    write(run / 'frozen_question_manifest.json', {'status': 'frozen_before_first_native_update',
          'selection_rule': audit['selection_rule'], 'selected': selected,
          'historical_exclusion_audit_sha256': sha(run / 'historical_exclusion_audit.json'),
          'qa_sha256': sha(QA), 'corpus_sha256': sha(CORPUS)})
    Ledger.create(run / 'api_usage.sqlite', attempts=200, tokens=500000, concurrency=2)
    write(run / 'api_usage_summary.json', Ledger(run / 'api_usage.sqlite').summary())
    print('FROZEN', run, len(selected), 'questions', 'Gold counts', audit['selected_gold_count'])
    for x in selected:
        print(x['order'], x['qid'], x['type'], x['question'])

if __name__ == '__main__': main()
