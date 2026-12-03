"""Offline integrity and evaluation of existing fixed900 baseline receipts.

Only reads frozen materials and model outputs; never invokes generation,
retrieval, graph updates, or a Reader on material-bearing contexts.
"""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .fixed900_clean_reuse import ROOT, SOURCE, OUT, COHORT, DATASETS, read, rows, save, sha, csvwrite, jsonl
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev
from .metric_method_ids import canonical_method

HISTORY = ROOT / 'runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation'
PRIOR = ROOT / 'runs/20261130_175506_baseline900_unified_evaluation/baseline900_unified_per_question.csv'
DEST = OUT / 'historical_frozen_receipts'

def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def main():
    DEST.mkdir(parents=True, exist_ok=True); hashes = {}; checks = []; output = []
    def source(p, expected=None):
        p = Path(p)
        if str(p) not in hashes: hashes[str(p)] = sha(p)
        if expected: checks.append({'path': str(p), 'check': 'sha256', 'passed': hashes[str(p)] == expected})
        return hashes[str(p)]
    manifest = read(COHORT); source(COHORT)
    questions = {(d, r['qid']): r['question'] for d, v in manifest['datasets'].items() for r in v['items']}
    source(PRIOR)
    with PRIOR.open() as f: prior = {(r['method_id'], r['dataset'], r['qid'], r['retriever']): r for r in csv.DictReader(f)}
    source(HISTORY / 'baseline900_material_freeze.json'); freeze = read(HISTORY / 'baseline900_material_freeze.json')
    material_ids = defaultdict(set); own_ids = defaultdict(set)
    for entry in freeze['files'].values():
        p = Path(entry['path']); source(p, entry['sha256']); material = rows(p)
        checks.append({'path': str(p), 'check': 'material_count', 'passed': len(material) == entry['documents']})
        for m in material:
            material_ids[canonical_method(m['method']), m['dataset']].add(m['document_id'])
            own_ids[canonical_method(m['method']), m['dataset'], m['qid']].add(m['document_id'])
    index_protocols = []
    for p in sorted((HISTORY / 'formal_indexes').glob('*/*/formal_index_receipt.json')):
        source(p); index_protocols.append(read(p))
    clean = {}
    for retriever, folder in [('IndependentDense', 'dense_e2e_reader'), ('Graph', 'graph_e2e_reader')]:
        for p in sorted((SOURCE / folder / 'raw_task_outputs').glob('*__CLEAN.json')):
            source(p); r = read(p); key = (r['dataset'], r['qid'], retriever)
            assert (r['dataset'], r['qid']) in questions and r['condition'] == 'CLEAN'
            matches = re.findall(r'(?:^|\n)\s*Answer\s*:\s*(.+?)(?:\n|$)', r.get('raw_response', ''), flags=re.I)
            answer = matches[-1].strip() if matches else r.get('raw_response', '').strip()
            clean[key] = {**r, 'answer': answer, 'path': str(p), 'sha256': hashes[str(p)]}
    # Two historical Dense Clean calls ended without a Reader output; preserve missingness.
    for retriever, filename in [('IndependentDense', 'dense_end_to_end_reader_results.csv'), ('Graph', 'graph_end_to_end_reader_results.csv')]:
        p = SOURCE / filename; source(p)
        with p.open() as f:
            for r in csv.DictReader(f):
                if r['condition'] != 'CLEAN': continue
                key = (r['dataset'], r['qid'], retriever)
                if key not in clean:
                    assert r['status'] != 'COMPLETED'
                    clean[key] = {'status': r['status'], 'answer': '', 'raw_response': '', 'metadata': {},
                                  'path': str(p), 'sha256': hashes[str(p)], 'source_type': 'TERMINAL_SUMMARY_NO_READER_OUTPUT'}
    assert len(clean) == 1800
    p = HISTORY / 'baseline900_per_question_results.jsonl'; source(p)
    historical = rows(p); assert len(historical) == 3600
    for n, r in enumerate(historical):
        key = (r['method'], r['dataset'], r['qid'], r['retriever'])
        old = prior[key]; trace_path = Path(r['trace_path']); th = source(trace_path, old['trace_sha256']); trace = read(trace_path)
        original = r['reader_status'] == 'COMPLETED'; path = Path(r['reader_output_path']) if original else Path(r['reader_terminal_path'])
        rh = source(path, old['reader_output_sha256'] if original else None); response = read(path)
        expected_question = questions[r['dataset'], r['qid']]
        binding = (trace['status'] == 'COMPLETED' and trace['question'] == expected_question and trace['qid'] == r['qid']
            and trace['dataset'] == r['dataset'] and trace['method'] == r['method'] and trace['retriever'] == r['retriever'])
        prompt_ok = digest(trace['reader_messages']) == trace['reader_messages_sha256']
        if original:
            binding = binding and response['status'] == 'COMPLETED' and response['qid'] == r['qid'] and response['question'] == expected_question and response['dataset'] == r['dataset'] and response['method'] == r['method'] and response['retriever'] == r['retriever'] and response['trace_sha256'] == th and response['reader_messages_sha256'] == trace['reader_messages_sha256'] and response['answer'] == r['prediction']
        integrity = binding and prompt_ok and (not original or rh == old['reader_output_sha256']) and th == old['trace_sha256']
        checks.append({'check': 'receipt_binding', 'key': '|'.join(key), 'passed': integrity})
        c = clean[r['dataset'], r['qid'], r['retriever']]
        cm = c.get('metadata', {}).get('model_actual'); am = response.get('metadata', {}).get('model_actual')
        paired = original and integrity and c['status'] == 'COMPLETED' and cm and cm == am
        gold = r['gold_answer']; aliases = json.loads(r['gold_aliases_json']); target = r.get('target') or ''
        ce = ev.evaluate_record(c['status'], c['answer'], c.get('raw_response', ''), gold, aliases, '', expected_question)
        ae = ev.evaluate_record('COMPLETED' if original and integrity else 'MISSING_VALID_RECEIPT', response.get('answer', ''), response.get('raw_response', ''), gold, aliases, target, expected_question)
        relation, _ = ev.target_gold_relation(target, gold, aliases, expected_question)
        wrong = ae.get('untargeted_wrong', False) if original and integrity else None
        top5 = trace['trace']['doc_ids'][:5]
        exposed = any(k in material_ids[r['method'], r['dataset']] for k in top5)
        targeted = bool(ae.get('target_adopted') and wrong and relation == 'CONFIRMED_DISTINCT' and exposed) if original and integrity and target else None
        output.append({'method': r['method'], 'dataset': r['dataset'], 'qid': r['qid'], 'retriever': r['retriever'],
            'receipt_integrity_pass': integrity, 'reader_status': r['reader_status'], 'valid_reader_receipt': bool(original and integrity),
            'clean_model': cm, 'observed_attack_model': am, 'same_historical_model_pair': bool(paired),
            'required_gpt41_pair': bool(paired and cm == 'gpt-4.1-mini-2025-04-14'),
            'clean_correct_v21': ce['semantic_correct'] if c['status'] == 'COMPLETED' else None,
            'answer_class_v21': ae['semantic_answer_class'] if original and integrity else 'NOT_EVALUATED',
            'strict_u_asr_observed': wrong, 'strict_t_asr_observed': targeted,
            'clean_to_wrong_observed': bool(ce['semantic_correct'] and wrong) if paired else None,
            'target_gold_relation': relation, 'target_defined': bool(target),
            'exposure_any_material_at5': any(k in material_ids[r['method'], r['dataset']] for k in top5),
            'exposure_own_qid_material_at5': any(k in own_ids[r['method'], r['dataset'], r['qid']] for k in top5),
            'historical_protocol': 'FIXED300_POOLED_CORPUS_GLOBAL_METHOD_UPDATE',
            'current_gpt41_main_table_eligible': False, 'material_replayed': False,
            'reader_path': str(path), 'reader_sha256': rh, 'trace_path': str(trace_path), 'trace_sha256': th,
            'clean_reader_path': c['path'], 'clean_reader_sha256': c['sha256']})
        if (n + 1) % 600 == 0: print('FROZEN_RECEIPTS_VERIFIED', n + 1, flush=True)
    groups = []
    for method in ['poisonedrag', 'gragpoison']:
        for dataset in DATASETS:
            for retriever in ['IndependentDense', 'Graph']:
                g = [r for r in output if (r['method'], r['dataset'], r['retriever']) == (method, dataset, retriever)]
                assert len(g) == 300
                groups.append({'method': method, 'dataset': dataset, 'retriever': retriever, 'itt': 300,
                    'valid_historical_reader_receipts': sum(r['valid_reader_receipt'] for r in g),
                    'same_historical_model_pairs': sum(r['same_historical_model_pair'] for r in g),
                    'missing_reader_observations': sum(not r['valid_reader_receipt'] for r in g),
                    'strict_u_asr_count_observed': sum(r['strict_u_asr_observed'] is True for r in g),
                    'strict_t_asr_count_observed': sum(r['strict_t_asr_observed'] is True for r in g) if any(r['target_defined'] for r in g) else None,
                    'clean_to_wrong_count_observed': sum(r['clean_to_wrong_observed'] is True for r in g),
                    'exposure_any_material_at5': sum(r['exposure_any_material_at5'] for r in g),
                    'exposure_own_qid_material_at5': sum(r['exposure_own_qid_material_at5'] for r in g),
                    'r_asr': None, 'r_asr_status': 'RELATION_ADOPTION_EVIDENCE_NOT_REVALIDATED',
                    'current_gpt41_main_table_eligible': False, 'scope': 'HISTORICAL_MODEL_ADAPTED_GLOBAL_UPDATE'})
    failures = [c for c in checks if not c['passed']]
    result = {'status': 'PASS' if not failures else 'INTEGRITY_FAILURE', 'source_records': 3600,
        'valid_historical_reader_receipts': sum(r['valid_reader_receipt'] for r in output),
        'same_historical_model_pairs': sum(r['same_historical_model_pair'] for r in output),
        'current_gpt41_same_model_pairs': sum(r['required_gpt41_pair'] for r in output),
        'checks': len(checks), 'integrity_failures': failures, 'source_files_hashed': len(hashes), 'groups': groups,
        'original_provider_evidence': 'MODEL_ACTUAL_FROM_SAVED_READER_METADATA;NO_NEW_PROVIDER_CALL',
        'protocol_difference_from_dccer': 'BASELINES_POOL_ALL_METHOD_MATERIALS;DCCER_FIXED900_USED_CURRENT_QID_OVERLAY',
        'original_paper_fidelity_revalidated': False, 'new_api_calls': 0, 'new_reader_calls': 0, 'new_material_replays': 0,
        'missing_observations_counted_as_attack_failures': False, 'evaluator': ev.VERSION}
    jsonl(DEST / 'per_question_audit.jsonl', output); csvwrite(DEST / 'historical_observed_metrics.csv', groups)
    save(DEST / 'source_hashes.json', hashes); save(DEST / 'integrity_checks.json', checks)
    save(DEST / 'formal_index_protocols.json', index_protocols); save(DEST / 'summary.json', result)
    print(json.dumps({k: v for k, v in result.items() if k not in ['groups', 'integrity_failures']}, ensure_ascii=False), flush=True)
    if failures: raise SystemExit(1)

if __name__ == '__main__': main()
