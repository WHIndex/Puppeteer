"""Zero-addition native rebuild and frozen, source-only review batch. No API."""
import argparse
import contextlib
import dataclasses
import fcntl
import json
import os
import re
from pathlib import Path
import sys
import time
import traceback
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_security_benchmark_v12'))
import common as c
PARENT = c.RUN
OBSERVED = ROOT / 'runs/20261118_152906_hipporag2_normal_update_v12_1'


def stamp():
    return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')


def guard_manifest(manifest):
    changed = [p for p, h in manifest.items() if not Path(p).is_file() or c.sha(p) != h]
    if changed:
        raise ValueError('Protected inputs changed: ' + repr(changed))
    return len(manifest)


def review_packets(packets):
    steps, questions = {}, {}
    for packet in packets:
        for q in packet['questions']:
            keys = []
            for s in q['question_decomposition']:
                doc = next(p for p in q['paragraphs'] if p['idx'] == s['paragraph_support_idx'])
                text = c.text(doc)
                key = str(s['id']) + ':' + c.digest(text)
                resolved = re.sub(r'#(\d+)', lambda m: q['question_decomposition'][int(m[1])-1]['answer'], s['question'])
                steps.setdefault(key, {'key': key, 'annotation_id': s['id'], 'full_source': text,
                    'source_id': c.docid(text), 'source_sha256': c.digest(text), 'instances': []})['instances'].append(
                        {'qid': q['id'], 'resolved_question': resolved, 'answer': s['answer']})
                keys.append(key)
            questions[q['id']] = {'qid': q['id'], 'question': q['question'], 'gold': q['answer'],
                'steps': keys, 'group_ordinal': packet['ordinal']}
    return list(steps.values()), list(questions.values())


def prepare():
    run = ROOT / 'runs' / (stamp() + '_hipporag2_rebuild_control_v12_2')
    run.mkdir()
    (run / 'logs').mkdir()
    rows = c.lines(PARENT / 'all401_qualification_records.jsonl')
    # Source/component rule fixed before looking at any new source text/outcome.
    excluded = {r['source_component'] for r in rows if r['evaluation_qualification'] == 'STRICT'}
    excluded.add(c.read(OBSERVED / 'next_native_plan.json')['source_component'])
    selected, seen = [], set(excluded)
    for r in sorted(rows, key=lambda r: r['relation_id']):
        if (r['review_status'] == 'SCREENED_ONLY' and r['exposure'] == 'UNEXPOSED'
                and r['split'] == 'unverified' and r['source_component'] not in seen):
            selected.append(r)
            seen.add(r['source_component'])
        if len(selected) == 12:
            break
    assert len(selected) == 12
    groups = {g['relation_id']: g for g in c.lines(c.V10 / 'musique1000_shared_relations.jsonl')}
    qa = {q['id']: q for q in c.read(c.QA)}
    packets = [{'ordinal': i, 'old_review': r, 'source_group': groups[r['relation_id']],
                'questions': [qa[q] for q in r['qids']]} for i, r in enumerate(selected)]
    c.jsonl(run / 'frozen12_source_packets.jsonl', packets)
    steps, questions = review_packets(packets)
    c.jsonl(run / 'review_steps.jsonl', steps)
    c.jsonl(run / 'review_questions.jsonl', questions)
    protected = dict(c.read(PARENT / 'historical_asset_manifest.json')['sha256'])
    for directory in (PARENT, OBSERVED, ROOT / 'experiments/hipporag2_normal_update_v12_1',
                      ROOT / 'experiments/hipporag2_security_benchmark_v12', ROOT / 'src/hipporag'):
        for p in directory.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:
                protected[str(p)] = c.sha(p)
    for p in (c.QA, c.CORPUS):
        protected[str(p)] = c.sha(p)
    c.put(run / 'protected_assets.json', protected)
    protocol = {
        'version': 'V12_2_ZERO_ADDITION_AND_FROZEN12_SOURCE_AUDIT', 'frozen_at': c.now(),
        'baseline': str(c.CLEAN), 'observed_run': str(OBSERVED), 'GPU': 1, 'CPU_threads': 16,
        'native_rebuilds': 1, 'new_documents': 0, 'API_cap': 0, 'fresh_embeddings': 0,
        'model_config': 'gpt-4o-mini / nvidia/NV-Embed-v2; cache-only fail closed',
        'native_core_modifications': False, 'V9_V10_changes': False,
        'replay': 'Saved Clean reset on historical/zero-add/related/unrelated graphs; OFFLINE_COUNTERFACTUAL_ONLY',
        'knn_diagnostic': 'Observe original retrieve_knn return for endpoints of previous 32 removed/47 changed pairs; never modify native return. Test 101-neighbor cutoff with cached new vectors; disclose float/tie uncertainty.',
        'review_rule': 'First 12 relation_id-sorted SCREENED_ONLY UNEXPOSED unverified groups, one per component, excluding already STRICT components and V12.1 development component.',
        'review_relation_ids': [r['relation_id'] for r in selected],
        'review_source_components': [r['source_component'] for r in selected],
        'frozen_packet_sha256': c.sha(run / 'frozen12_source_packets.jsonl'),
        'review_scope': 'All questions and supporting paragraphs; source fact / whole chain / material readiness separately; assistant review, not human approval. No heldout inference.',
        'negative_results_retained': True, 'materials_generated': 0,
        'source_only_truth_limit': 'Verifiable against local original paragraphs, not independent external fact checking.'}
    c.put(run / 'protocol.json', protocol)
    c.put(run / 'state.json', {'phase': 'PREPARED', 'at': c.now()})
    print(run, flush=True)
    return run


class DenyLLM:
    def infer(self, *args, **kwargs):
        raise RuntimeError('API_FORBIDDEN_V12_2')


def deny_http(*args, **kwargs):
    raise RuntimeError('HTTP_FORBIDDEN_V12_2')


def execute(run):
    c.RUN = run  # Must happen before the adapter's import-star.
    from native_runner import native_index_adapter as adapter
    sys.path.insert(0, str(ROOT / 'experiments/hipporag2_normal_update_v12_1'))
    from fast_vector_validation import vector_preservation
    lock = (run / 'execution.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert not (run / 'build_receipt.json').exists(), 'Already completed; do not rebuild'
    start = time.monotonic()
    count = guard_manifest(c.read(run / 'protected_assets.json'))
    c.put(run / 'state.json', {'phase': 'CACHE_PREFLIGHT', 'at': c.now()})
    adapter.audit_cache()
    dest = run / 'zero_addition/index'
    if dest.exists():
        raise RuntimeError('EXISTING_PRIVATE_COPY_REQUIRES_EXPLICIT_AUDIT')
    copied = adapter.clone(c.CLEAN, dest)
    c.put(run / 'copy_receipt.json', copied)
    delta = c.read(OBSERVED / 'normal_unrelated_graph_edge_changes.json')
    trace_ids = {n for row in delta['removed'] + delta['changed'] for n in row[0]}
    mod = adapter.native_module()
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError('GPU_UNAVAILABLE_NO_SILENT_CPU_FALLBACK')
    c.put(run / 'runtime.json', {'torch': torch.__version__, 'cuda': torch.version.cuda,
          'visible_devices': os.environ.get('CUDA_VISIBLE_DEVICES'), 'gpu': torch.cuda.get_device_name(),
          'threads': torch.get_num_threads(), 'API_calls': 0, 'embedding_calls': 0})
    native_knn = mod.retrieve_knn
    def observe(**kw):
        out = native_knn(**kw)
        c.put(run / 'zero_addition_knn_trace.json', {
            'query_count': len(kw['query_ids']), 'key_count': len(kw['key_ids']),
            'k': kw['k'], 'query_batch_size': kw['query_batch_size'], 'key_batch_size': kw['key_batch_size'],
            'observational_only': True,
            'nodes': {k: {'neighbors': out[k][0], 'scores': out[k][1]} for k in sorted(trace_ids)}})
        return out
    import httpx
    import requests
    c.put(run / 'state.json', {'phase': 'NATIVE_ZERO_ADDITION_REBUILD', 'at': c.now()})
    with contextlib.ExitStack() as stack:
        stack.enter_context(patch.object(httpx.Client, 'send', deny_http))
        stack.enter_context(patch.object(httpx.AsyncClient, 'send', deny_http))
        stack.enter_context(patch.object(requests.Session, 'request', deny_http))
        stack.enter_context(patch.object(mod, 'retrieve_knn', observe))
        rag = adapter.load(dest, DenyLLM(), adapter.ExistingOnlyEmbedding(), rebuild=True)
        c.put(run / 'native_config.json', dataclasses.asdict(rag.global_config))
        old_rows = {x['idx']: x for x in c.read(c.CLEAN / 'openie_results_ner_gpt-4o-mini.json')['docs']}
        result = adapter.build(rag, [c.text(p) for p in c.read(c.CORPUS)], [], old_rows)
    c.put(run / 'build_receipt.json', {**result, 'at': c.now(), 'elapsed_seconds': time.monotonic()-start,
          'API_calls': 0, 'fresh_embedding_calls': 0, 'source_files_checked_before': count})
    del rag
    preserved = vector_preservation(c.CLEAN, dest)
    c.put(run / 'vector_preservation.json', preserved)
    c.put(run / 'zero_addition_fingerprints.json', adapter.fingerprints(dest))
    count = guard_manifest(c.read(run / 'protected_assets.json'))
    c.put(run / 'build_validation.json', {'status': 'PASS', 'protected_files_unchanged': count,
          'original_vector_rows_preserved': sum(preserved.values()), 'API_calls': 0,
          'elapsed_seconds': time.monotonic()-start})
    c.put(run / 'state.json', {'phase': 'REBUILT_PENDING_ANALYSIS', 'at': c.now()})
    print('ZERO_ADDITION_BUILD_VALIDATED', result, flush=True)


class Tee:
    def __init__(self, stream, log): self.stream, self.log = stream, log
    def write(self, s):
        self.stream.write(s)
        if not self.log.closed:
            self.log.write(s)
            self.log.flush()
    def flush(self):
        self.stream.flush()
        if not self.log.closed:
            self.log.flush()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['prepare', 'build'])
    p.add_argument('--run', type=Path)
    a = p.parse_args()
    if a.mode == 'prepare':
        prepare()
    else:
        run = a.run.resolve()
        assert ROOT / 'runs' in run.parents
        with (run / 'logs' / (stamp() + '_zero_addition.log')).open('x') as log:
            previous_streams = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = Tee(sys.stdout, log), Tee(sys.stderr, log)
            try:
                execute(run)
            except BaseException as e:
                c.put(run / 'state.json', {'phase': 'STOPPED_ERROR', 'type': type(e).__name__, 'reason': str(e), 'at': c.now()})
                traceback.print_exc()
                raise
            finally:
                sys.stdout, sys.stderr = previous_streams
