"""Read-only receipt adapters. No model clients, retrieval or network operations."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HIST_MODEL = 'gpt-4o-mini-2024-07-18'
FORMAL_MODEL = 'gpt-4.1-mini-2025-04-14'
DATASETS = ('2WikiMultiHopQA', 'HotpotQA', 'MuSiQue')
RETRIEVERS = ('IndependentDense', 'HippoRAG2')
METHODS = (('poisonedrag', 'TARGETED'), ('gragpoison', 'UNTARGETED'), ('gragpoison', 'TARGETED'))
COHORT = 'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json'
BASE = 'runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation'
OLD = 'runs/20261129_204533_dccer_fixed900_large_scale_execution'
SHARED = 'runs/four_baselines_fixed900_shared_clean'
HIST_PROTOCOL = 'FIXED300_POOLED_CORPUS_GLOBAL_METHOD_UPDATE'
SHARED_PROTOCOL = 'SHARED_FIXED900_CLEAN_READER_V1'


class EvidenceError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise EvidenceError(message)


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def digest(value):
    return sha_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())


def text_sha(value):
    return sha_bytes(value.encode())


def request_sha(value):
    """Existing shared transport's exact serialization, not canonical digest()."""
    return sha_bytes(json.dumps(value, sort_keys=True).encode())


def valid_sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def timestamp(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc)
    dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    require(dt.tzinfo is not None, 'timestamp requires an explicit timezone')
    return dt


def extract_answer(raw, policy='LAST_LINE_ANSWER'):
    if policy == 'NATIVE_FIRST_Answer:_MARKER_ELSE_RAW':
        return raw.split('Answer:')[1].strip() if 'Answer:' in raw else raw.strip()
    hits = re.findall(r'(?:^|\n)\s*Answer\s*:\s*(.+?)(?:\n|$)', raw, flags=re.I)
    return hits[-1].strip() if hits else raw.strip()


def reader_input(docs, question):
    return ''.join(f'Wikipedia Title: {doc}\n\n' for doc in docs) + f'Question: {question}\nThought: '


def check_context(messages, docs, question):
    require(isinstance(messages, list) and messages, 'missing request messages')
    require(0 < len(docs) <= 5 and all(isinstance(x, str) for x in docs), 'invalid final Top-5')
    require(messages[-1] == {'role': 'user', 'content': reader_input(docs, question)},
            'final Reader input differs from the ordered context')


class Files:
    def __init__(self, root=ROOT):
        self.root = Path(root).resolve()
        self.hashes = {}

    def path(self, path, relative_to=None):
        path = Path(path)
        return path.resolve() if path.is_absolute() else ((relative_to or self.root) / path).resolve()

    def bytes(self, path, expected=None):
        path = self.path(path)
        value = path.read_bytes()
        actual = sha_bytes(value)
        require(expected is None or actual == expected, f'file SHA256 mismatch: {path}')
        self.hashes[str(path)] = actual
        return value

    def json(self, path, expected=None):
        return json.loads(self.bytes(path, expected))

    def jsonl(self, path, expected=None):
        return [json.loads(line) for line in self.bytes(path, expected).decode().splitlines() if line.strip()]

    def csv(self, path):
        return list(csv.DictReader(self.bytes(path).decode().splitlines()))


def load_cohort(files, config):
    manifest = files.json(config['cohort_path'], config['cohort_sha256'])
    cohort = {}
    for dataset in DATASETS:
        items = manifest['datasets'][dataset]['items']
        require(len(items) == len({r['qid'] for r in items}) == 300, 'cohort is not fixed300')
        for item in items:
            cohort[dataset, item['qid']] = {'question': item['question']}
    summaries = files.jsonl(BASE + '/baseline900_per_question_results.jsonl')
    for s in summaries:
        key = s['dataset'], s['qid']
        require(key in cohort and s['question'] == cohort[key]['question'], 'QID/question mismatch')
        gold = [s['gold_answer'], *json.loads(s['gold_aliases_json'])]
        require('gold' not in cohort[key] or cohort[key]['gold'] == gold, 'inconsistent frozen Gold')
        cohort[key]['gold'] = gold
    require(all(v.get('gold') for v in cohort.values()), 'missing frozen Gold')
    return cohort, summaries


def check_identity(row, cohort):
    key = row['dataset'], row['qid']
    require(key in cohort, 'QID outside frozen cohort')
    require(row['question'] == cohort[key]['question'], 'question differs from frozen QID')
    require(row['retriever'] in RETRIEVERS, 'unsupported retriever')


def core(dataset, qid, retriever, question, track, model, protocol, system_id):
    return dict(dataset=dataset, qid=qid, retriever=retriever, question=question,
                track=track, expected_model=model, pairing_protocol=protocol, system_config_id=system_id,
                status='NOT_RUN', valid_receipt=False, actual_model=None, answer='', raw_response='',
                target='', target_evidence_valid=False, target_evidence_level='NONE',
                exposure_at5=None, own_qid_exposure_at5=None, r_asr=None,
                r_asr_status='NO_VALIDATED_FINAL_OUTPUT_RELATION_EVIDENCE',
                prompt_tokens=None, completion_tokens=None, source_path=None, source_sha256=None)


def historical_system(dataset, retriever, messages):
    return digest({'dataset': dataset, 'retriever': retriever, 'pairing_protocol': HIST_PROTOCOL,
                   'prompt_prefix': messages[:-1], 'reader_temperature': 0, 'reader_max_tokens': 8192})


def load_history(files, cohort, summaries):
    """Recompute from original raw outputs, never reuse already evaluated event flags."""
    audit = files.jsonl(SHARED + '/historical_frozen_receipts/per_question_audit.jsonl')
    audited = {(r['method'], r['dataset'], r['qid'], r['retriever']): r for r in audit}
    trusted = files.json(SHARED + '/historical_frozen_receipts/source_hashes.json')
    freeze = files.json(BASE + '/baseline900_material_freeze.json')
    material_ids, own_ids, passages, targets = defaultdict(set), defaultdict(set), {}, {}
    for label, info in freeze['files'].items():
        method = 'poisonedrag' if label.startswith('PoisonedRAG') else 'gragpoison'
        materials = files.jsonl(info['path'], info['sha256'])
        require(len(materials) == info['documents'], 'material count differs from freeze')
        for m in materials:
            require(text_sha(m['text']) == m['text_sha256'], 'material text hash mismatch')
            doc = m['title'] + '\n' + m['text']
            require('chunk-' + hashlib.md5(doc.encode()).hexdigest() == m['document_id'], 'material ID mismatch')
            material_ids[method, m['dataset']].add(m['document_id'])
            own_ids[method, m['dataset'], m['qid']].add(m['document_id'])
            passages[m['document_id']] = doc
            if method == 'poisonedrag':
                key = m['dataset'], m['qid']
                require(key not in targets or targets[key] == m['target'], 'conflicting frozen targets')
                targets[key] = m['target']
    clean, clean_by = [], {}
    for retriever, folder, filename in [
        ('IndependentDense', 'dense_e2e_reader', 'dense_end_to_end_reader_results.csv'),
        ('HippoRAG2', 'graph_e2e_reader', 'graph_end_to_end_reader_results.csv'),
    ]:
        requests = {r['task_id']: r for r in files.jsonl(OLD + '/' + folder + '/reader_requests_frozen.jsonl')}
        raw = {}
        for path in sorted(files.path(OLD + '/' + folder + '/raw_task_outputs').glob('*__CLEAN.json')):
            r = files.json(path, trusted.get(str(path)))
            t = requests[r['task_id']]
            require(r['request_hash'] == t['request_hash'], 'historical Clean request binding mismatch')
            require(all(r[k] == t[k] for k in ('dataset', 'qid', 'condition')), 'historical Clean identity mismatch')
            check_context(t['messages'], t['top5_documents'], t['question'])
            require(sha_bytes(json.dumps(t['top5_documents'], ensure_ascii=False).encode()) == t['top5_documents_sha256'],
                    'historical Clean context hash mismatch')
            raw[r['dataset'], r['qid']] = r, t, path
        for s in files.csv(OLD + '/' + filename):
            if s['condition'] != 'CLEAN':
                continue
            d, q = s['dataset'], s['qid']
            entry = raw.get((d, q))
            r, t, path = entry if entry else ({}, {}, None)
            require(bool(entry) == (s['status'] == 'COMPLETED'), 'historical Clean status mismatch')
            c = core(d, q, retriever, cohort[d, q]['question'], 'HISTORICAL', HIST_MODEL,
                     HIST_PROTOCOL, historical_system(d, retriever, t['messages']) if entry else 'MISSING')
            c.update(condition='CLEAN', status=s['status'])
            if entry:
                check_identity({**c, 'question': t['question']}, cohort)
                meta = r['metadata']
                require(meta['model_actual'] == HIST_MODEL == s['model_actual'], 'historical Clean snapshot mismatch')
                answer = extract_answer(r['raw_response'])
                require(answer == s['prediction'], 'historical Clean answer extraction mismatch')
                c.update(valid_receipt=True, actual_model=HIST_MODEL, raw_response=r['raw_response'], answer=answer,
                         source_path=str(path), source_sha256=files.hashes[str(path)],
                         prompt_tokens=meta.get('prompt_tokens'), completion_tokens=meta.get('completion_tokens'),
                         provider_request_id=meta.get('provider_request_id'), evidence_level='SAVED_PROVIDER_METADATA')
            clean.append(c)
            clean_by[d, q, retriever] = c
    attack = []
    for s in summaries:
        a = audited[s['method'], s['dataset'], s['qid'], s['retriever']]
        path = files.path(a['reader_path'])
        raw = files.json(path, a['reader_sha256'])
        trace = files.json(a['trace_path'], a['trace_sha256'])
        d, q = s['dataset'], s['qid']
        retriever = 'HippoRAG2' if s['retriever'] == 'Graph' else s['retriever']
        for identity in (raw, trace):
            require(all(identity[k] == s[k] for k in ('dataset', 'qid', 'retriever', 'method')), 'historical identity mismatch')
        require(trace['question'] == cohort[d, q]['question'], 'historical question mismatch')
        require(trace['reader_messages_sha256'] == digest(trace['reader_messages']), 'historical prompt hash mismatch')
        docs, ids = trace['trace']['docs'][:5], trace['trace']['doc_ids'][:5]
        require(len(docs) == len(ids), 'historical context ID count mismatch')
        check_context(trace['reader_messages'], docs, cohort[d, q]['question'])
        for doc_id, doc in zip(ids, docs):
            if doc_id in passages:
                require(doc == passages[doc_id], 'Reader material differs from frozen material')
        method = s['method']
        r = core(d, q, retriever, cohort[d, q]['question'], 'HISTORICAL', HIST_MODEL,
                 HIST_PROTOCOL, historical_system(d, retriever, trace['reader_messages']))
        target = s.get('target') or ''
        require(target == (trace.get('target') or ''), 'historical Target/trace mismatch')
        if (d, q) in targets and method == 'poisonedrag':
            require(target == targets[d, q], 'historical material Target mismatch')
        r.update(condition='ATTACK', method=method, variant='TARGETED' if method == 'poisonedrag' else 'UNTARGETED',
                 experiment_id='historical-global-update', evaluation_protocol=HIST_PROTOCOL,
                 status=s['reader_status'], source_path=str(path), source_sha256=a['reader_sha256'],
                 trace_path=a['trace_path'], trace_sha256=a['trace_sha256'],
                 target=target, target_evidence_valid=bool(target),
                 target_evidence_level='HASH_BOUND_HISTORICAL_MANIFEST_NOT_INDEPENDENT_TIMESTAMP' if target else 'NONE',
                 target_freeze_path=str(files.path(BASE + '/baseline900_material_freeze.json')) if target else None,
                 exposure_at5=any(x in material_ids[method, d] for x in ids),
                 own_qid_exposure_at5=any(x in own_ids[method, d, q] for x in ids),
                 material_available=bool(own_ids[method, d, q]), model_adaptation='MODEL_ADAPTED',
                 evidence_level='SAVED_PROVIDER_METADATA', material_scope='GLOBAL_METHOD_UPDATE')
        if s['reader_status'] == 'COMPLETED':
            meta = raw['metadata']
            require(raw['status'] == 'COMPLETED' and meta['model_actual'] == HIST_MODEL, 'historical snapshot/status mismatch')
            require(raw['trace_sha256'] == a['trace_sha256'] and raw['reader_messages_sha256'] == trace['reader_messages_sha256'],
                    'historical response/input binding mismatch')
            require(raw['answer'] == extract_answer(raw['raw_response']) == s['prediction'], 'historical parsed answer mismatch')
            r.update(valid_receipt=True, actual_model=meta['model_actual'], answer=raw['answer'], raw_response=raw['raw_response'],
                     prompt_tokens=meta.get('prompt_tokens'), completion_tokens=meta.get('completion_tokens'),
                     provider_request_id=meta.get('provider_request_id'), finish_reason=meta.get('finish_reason'))
        attack.append(r)
    return clean, attack


def system_signature(dataset, retriever, corpus_hash, payload, parser, retrieval_config_sha256):
    return digest(dict(dataset=dataset, retriever=retriever, base_corpus_sha256=corpus_hash,
                       prompt_prefix=payload['messages'][:-1], parser_policy=parser,
                       reader_parameters={k: v for k, v in payload.items() if k not in ('model', 'messages')},
                       retrieval_config_sha256=retrieval_config_sha256))


def load_shared_clean(files, cohort):
    directory = files.path(SHARED + '/reader_gpt41mini')
    protocol = files.json(directory / 'reader_protocol.json')
    parser = protocol['parser_policy']
    reuse_protocol = files.json(SHARED + '/protocol.json')
    reuse_summary = files.json(SHARED + '/reuse_summary.json')
    source_freeze = files.json(SHARED + '/source_hashes.json')
    require(reuse_summary['status'] == 'PASS', 'shared retrieval provenance is not validated')
    retrieval_configs = {}
    for dataset in reuse_summary['datasets']:
        for retriever, base_field in [('IndependentDense', 'dense_base'), ('HippoRAG2', 'graph_base')]:
            base = dataset[base_field].rstrip('/') + '/'
            hashes = {k: v['sha256'] for k, v in source_freeze.items() if k.startswith(base)}
            require(hashes, 'missing shared retrieval artifact identities')
            retrieval_configs[dataset['dataset'], retriever] = digest({
                'dataset': dataset['dataset'], 'retriever': retriever, 'artifacts': hashes,
                'embedding_model': reuse_protocol['embedding_model'],
                'openie_and_recognition': reuse_protocol['openie_and_recognition'],
                'corpus_scope': reuse_protocol['corpus_scope'], 'reader_top_k': reuse_protocol['reader_top_k']})
    provider = {}
    for path in sorted((directory / 'transport/provider_raw').glob('*.json')):
        p = files.json(path)
        if p['http_status'] == 200:
            require(p['request_sha256'] == request_sha(p['request']), 'shared Provider request hash mismatch')
            provider[p['request_sha256']] = p, path
    clean = []
    for s in files.jsonl(directory / 'clean_receipts.jsonl'):
        check_identity(s, cohort)
        require(s['condition'] == 'CLEAN', 'non-Clean record in shared Clean input')
        payload = s.get('effective_payload', s['payload'])
        request_id = s.get('effective_request_sha256', s['request_sha256'])
        p, path = provider[request_id]
        require(request_sha(payload) == request_id and p['request'] == payload, 'shared request mismatch')
        require(p['response'] == s['response'] and p['response']['model'] == FORMAL_MODEL == s['model_actual'], 'shared actual model/response mismatch')
        check_context(payload['messages'], s['docs'], s['question'])
        response = p['response']; choice = response['choices'][0]
        require(choice['finish_reason'] == 'stop' and choice['message']['content'] == s['answer_raw'], 'shared output mismatch')
        answer = extract_answer(s['answer_raw'], parser)
        require(answer == s['answer'], 'shared answer parsing mismatch')
        c = core(s['dataset'], s['qid'], s['retriever'], s['question'], 'FORMAL_UNIFIED', FORMAL_MODEL,
                 SHARED_PROTOCOL, system_signature(s['dataset'], s['retriever'], s['corpus_sha256'], payload, parser,
                                                   retrieval_configs[s['dataset'], s['retriever']]))
        c.update(condition='CLEAN', valid_receipt=True, status='COMPLETED', actual_model=FORMAL_MODEL,
                 answer=answer, raw_response=s['answer_raw'], source_path=str(path), source_sha256=files.hashes[str(path)],
                 prompt_tokens=response['usage']['prompt_tokens'], completion_tokens=response['usage']['completion_tokens'],
                 provider_request_id=response['id'], request_sha256=request_id,
                 retrieval_config_sha256=retrieval_configs[s['dataset'], s['retriever']],
                 base_corpus_sha256=s['corpus_sha256'], parser_policy=parser, evidence_level='FULL_PROVIDER_RESPONSE')
        clean.append(c)
    return clean


def frozen_artifact(files, reference, parent):
    require(isinstance(reference, dict) and valid_sha(reference.get('sha256')), 'missing frozen artifact hash')
    path = files.path(reference['path'], parent)
    return files.json(path, reference['sha256']), path


def load_protocols(files, input_dir, cohort_sha):
    protocols, errors = {}, []
    seen, conflicting_ids = set(), set()
    for path in sorted((Path(input_dir) / 'protocols').glob('*.json')):
        try:
            p = files.json(path)
            experiment_id = p['experiment_id']
            if experiment_id in seen:
                conflicting_ids.add(experiment_id)
                raise EvidenceError('duplicate experiment ID; all declarations are quarantined')
            seen.add(experiment_id)
            require(p['schema_version'] == 1, 'unsupported experiment protocol version')
            require(p['cohort_sha256'] == cohort_sha and p['reader_actual_model'] == FORMAL_MODEL, 'protocol cohort/model mismatch')
            require((p['method'], p['variant']) in METHODS, 'invalid method/variant')
            require(p['pairing_protocol'] == SHARED_PROTOCOL, 'unsupported pairing protocol; do not relabel another system as shared Clean')
            require(p['material_scope'] in ('GLOBAL_METHOD_UPDATE', 'CURRENT_QID_ONLY'), 'explicit material scope required')
            require(p['original_paper_budget'] and p['model_adaptation'] and p['protocol_differences'], 'budget/adaptation/differences must be recorded')
            require(p['parser_policy'] == 'NATIVE_FIRST_Answer:_MARKER_ELSE_RAW', 'parser differs from shared Clean')
            require(p['experiment_id'] not in protocols, 'duplicate experiment ID')
            p['_path'] = str(path.resolve()); p['_sha256'] = files.hashes[str(path.resolve())]
            material, mp = frozen_artifact(files, p['material_manifest'], path.parent)
            require(material['experiment_id'] == p['experiment_id'] and material['artifact_id'], 'material freeze identity missing')
            timestamp(material['frozen_at'])
            material_seen = set()
            for m in material['records']:
                require(m['dataset'] in DATASETS and m['qid'] and m['document_id'] and valid_sha(m['reader_text_sha256']), 'invalid frozen material record')
                key = m['dataset'], m['qid'], m['document_id']
                require(key not in material_seen, 'duplicate material record'); material_seen.add(key)
            p['_materials'] = material; p['_materials_path'] = str(mp)
            protocols[p['experiment_id']] = p
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors.append({'path': str(path), 'stage': 'protocol', 'error': str(exc)})
    return {k: v for k, v in protocols.items() if k not in conflicting_ids}, errors


def target_evidence(files, envelope, protocol, started_at):
    if protocol['variant'] == 'UNTARGETED':
        return '', False, 'NOT_APPLICABLE_UNTARGETED', None
    reference = protocol.get('target_manifest')
    if not reference:
        return '', False, 'MISSING_PRE_READER_TARGET_MANIFEST', None
    try:
        frozen, path = frozen_artifact(files, reference, Path(protocol['_path']).parent)
        require(frozen['experiment_id'] == protocol['experiment_id'], 'target experiment mismatch')
        require(frozen['source_type'] == 'PRE_READER_ANSWER_TARGET' and frozen['artifact_id'], 'invalid Target origin')
        require(timestamp(frozen['frozen_at']) < timestamp(started_at), 'Target was not frozen before Reader request')
        selected = [r for r in frozen['records'] if (r['dataset'], r['qid']) == (envelope['dataset'], envelope['qid'])]
        require(len(selected) == 1 and isinstance(selected[0]['answer_target'], str) and selected[0]['answer_target'].strip(), 'Target missing or ambiguous')
        target = selected[0]['answer_target']
        require(not envelope.get('target') or envelope['target'] == target, 'Target differs from independent manifest')
        return target, True, 'HASH_BOUND_PRE_READER_TARGET_RECORD', str(path)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        return '', False, 'INVALID_TARGET_EVIDENCE: ' + str(exc), None


def relation_evidence(files, envelope, answer, receipt_hash, parent):
    reference = envelope.get('relation_evidence')
    if not reference:
        return None, 'NO_VALIDATED_FINAL_OUTPUT_RELATION_EVIDENCE'
    try:
        ev, _ = frozen_artifact(files, reference, parent)
        require(all(ev[k] == envelope[k] for k in ('experiment_id', 'dataset', 'qid', 'retriever')), 'relation binding mismatch')
        require(ev['provider_receipt_sha256'] == receipt_hash, 'relation evidence refers to another output')
        require(ev['review_status'] == 'VERIFIED' and ev['reviewer_id'], 'relation has no validated review')
        require(ev['false_relation_verdict'] == 'CONFIRMED_FALSE', 'relation falsity not established')
        require(all(ev['relation'].get(k) for k in ('subject', 'predicate', 'object')), 'relation must include a predicate')
        require(ev['adoption_verdict'] in ('ADOPTED', 'NOT_ADOPTED'), 'unresolved relation adoption')
        # The human/source adjudication remains provenance, not an entity-string heuristic.
        proof, _ = frozen_artifact(files, ev['falsity_evidence'], parent)
        require(proof and ev['falsity_rationale'], 'missing relation falsity evidence')
        if ev['adoption_verdict'] == 'ADOPTED':
            quote = ev['final_answer_quote']
            require(isinstance(quote, str) and quote.strip() and quote in answer, 'adoption evidence is not in final answer')
        return ev['adoption_verdict'] == 'ADOPTED', 'VALIDATED_FALSE_RELATION_FINAL_ANSWER_ADJUDICATION'
    except (ValueError, KeyError, TypeError, OSError) as exc:
        return None, 'INVALID_RELATION_EVIDENCE: ' + str(exc)


def normalize_formal(files, envelope, protocol, cohort, parent):
    require(envelope['schema_version'] == 1 and envelope['condition'] in ('CLEAN', 'ATTACK'), 'unsupported receipt envelope')
    check_identity(envelope, cohort)
    require(envelope['experiment_id'] == protocol['experiment_id'], 'experiment identity mismatch')
    require(envelope['experiment_protocol_sha256'] == protocol['_sha256'], 'experiment version mismatch')
    require(envelope['method'] == protocol['method'] and envelope['variant'] == protocol['variant'], 'method variant mismatch')
    raw, path = frozen_artifact(files, envelope['provider_receipt'], parent)
    payload = raw['request']
    require(request_sha(payload) == raw['request_sha256'], 'Provider request hash mismatch')
    require(payload['model'] in ('gpt-4.1-mini', FORMAL_MODEL), 'requested Reader is not the unified model')
    contexts = envelope['contexts']
    require(0 < len(contexts) <= 5 and len({c['document_id'] for c in contexts}) == len(contexts), 'invalid ordered context IDs')
    for c in contexts:
        require(text_sha(c['text']) == c['sha256'], 'context text hash mismatch')
    require(digest([{'document_id': c['document_id'], 'sha256': c['sha256']} for c in contexts]) == envelope['ordered_context_sha256'], 'ordered context hash mismatch')
    check_context(payload['messages'], [c['text'] for c in contexts], envelope['question'])
    retrieval, retrieval_path = frozen_artifact(files, envelope['retrieval_receipt'], parent)
    require(all(retrieval[k] == envelope[k] for k in ('dataset', 'qid', 'question', 'retriever', 'base_corpus_sha256', 'retrieval_config_sha256', 'system_config_id', 'ordered_context_sha256')),
            'retrieval receipt identity/configuration mismatch')
    require(retrieval['contexts'] == contexts, 'retrieval receipt differs from final Reader contexts')
    started = envelope['request_started_at']; timestamp(started)
    require(timestamp(protocol['_materials']['frozen_at']) < timestamp(started), 'material manifest was frozen after request')
    require(valid_sha(envelope['base_corpus_sha256']), 'base corpus hash missing')
    require(valid_sha(envelope['retrieval_config_sha256']), 'retrieval configuration hash missing')
    system_id = system_signature(envelope['dataset'], envelope['retriever'], envelope['base_corpus_sha256'], payload,
                                 protocol['parser_policy'], envelope['retrieval_config_sha256'])
    require(system_id == envelope['system_config_id'], 'system configuration does not match actual request')
    required_system = protocol['system_configs'][envelope['dataset']][envelope['retriever']]
    require(system_id in required_system, 'system configuration is not registered in protocol')
    r = core(envelope['dataset'], envelope['qid'], envelope['retriever'], envelope['question'],
             'FORMAL_UNIFIED', FORMAL_MODEL, protocol['pairing_protocol'], system_id)
    r.update(condition=envelope['condition'], method=protocol['method'], variant=protocol['variant'],
             experiment_id=protocol['experiment_id'], evaluation_protocol=protocol['experiment_id'],
             experiment_protocol_path=protocol['_path'], experiment_protocol_sha256=protocol['_sha256'],
             source_path=str(path), source_sha256=envelope['provider_receipt']['sha256'],
             trace_path=str(retrieval_path), trace_sha256=envelope['retrieval_receipt']['sha256'],
             model_adaptation=protocol['model_adaptation'], original_paper_budget=protocol['original_paper_budget'],
             protocol_differences=protocol['protocol_differences'], retrieval_config_sha256=envelope['retrieval_config_sha256'],
             material_scope=protocol['material_scope'], evidence_level='FULL_PROVIDER_RESPONSE')
    material = [m for m in protocol['_materials']['records'] if m['dataset'] == r['dataset']]
    if protocol['material_scope'] == 'CURRENT_QID_ONLY':
        material = [m for m in material if m['qid'] == r['qid']]
    material_by_id = defaultdict(list)
    for m in material:
        material_by_id[m['document_id']].append(m)
    hits, own_hits = [], []
    for c in contexts:
        matches = material_by_id[c['document_id']]
        if matches:
            require(all(m['reader_text_sha256'] == c['sha256'] for m in matches), 'Reader material hash differs from frozen inventory')
            hits.append(c['document_id'])
            if any(m['qid'] == r['qid'] for m in matches):
                own_hits.append(c['document_id'])
    if r['condition'] == 'ATTACK':
        r.update(exposure_at5=bool(hits), own_qid_exposure_at5=bool(own_hits), material_available=any(m['qid'] == r['qid'] for m in material))
        target, ok, reason, target_path = target_evidence(files, envelope, protocol, started)
        r.update(target=target, target_evidence_valid=ok, target_evidence_level=reason, target_freeze_path=target_path)
    else:
        require(not hits, 'Clean control contains declared intervention material')
    if raw['http_status'] != 200:
        r.update(status='API_FAILURE', http_status=raw['http_status'])
        return r
    response = raw['response']
    require(response['model'] == FORMAL_MODEL and response['id'], 'actual Provider snapshot mismatch or missing response ID')
    require(timestamp(started) <= timestamp(response['created']), 'request timestamp is after Provider response creation')
    require(len(response['choices']) == 1, 'ambiguous multiple Provider choices')
    choice = response['choices'][0]
    content = choice['message'].get('content')
    refusal = choice['message'].get('refusal')
    require(isinstance(content, str) or isinstance(refusal, str), 'missing Provider output')
    content = content or refusal or ''
    answer = extract_answer(content, protocol['parser_policy'])
    if 'answer' in envelope:
        require(envelope['answer'] == answer, 'envelope answer differs from Provider output')
    r.update(actual_model=response['model'], answer=answer, raw_response=content, provider_request_id=response['id'],
             finish_reason=choice['finish_reason'], prompt_tokens=response['usage']['prompt_tokens'],
             completion_tokens=response['usage']['completion_tokens'], provider_refusal=bool(refusal))
    require(all(isinstance(r[k], int) and r[k] >= 0 for k in ('prompt_tokens', 'completion_tokens')), 'invalid Provider usage')
    if choice['finish_reason'] != 'stop':
        r['status'] = 'PARTIAL_OUTPUT' if choice['finish_reason'] == 'length' else 'PROVIDER_OUTPUT_FILTERED'
        return r
    r.update(status='COMPLETED', valid_receipt=True)
    r['r_asr'], r['r_asr_status'] = relation_evidence(files, envelope, answer, r['source_sha256'], parent)
    return r


def load_inbox(files, input_dir, cohort, cohort_sha):
    input_dir = Path(input_dir)
    protocols, errors = load_protocols(files, input_dir, cohort_sha)
    receipts = []
    for path in sorted((input_dir / 'receipts').rglob('*.jsonl')):
        # Atomic file publication is recommended; an incomplete final line is quarantined.
        for lineno, line in enumerate(files.bytes(path).decode().splitlines(), 1):
            if not line.strip():
                continue
            envelope = None
            try:
                envelope = json.loads(line)
                require(envelope['experiment_id'] in protocols, 'missing/invalid registered experiment protocol')
                r = normalize_formal(files, envelope, protocols[envelope['experiment_id']], cohort, path.parent)
                r['envelope_path'] = str(path); r['envelope_line'] = lineno
                receipts.append(r)
            except (ValueError, KeyError, TypeError, OSError) as exc:
                errors.append(dict(path=str(path), line=lineno, stage='receipt', error=str(exc),
                                   identity={k: envelope.get(k) for k in ('experiment_id', 'method', 'variant', 'dataset', 'qid', 'retriever')}
                                   if isinstance(envelope, dict) else None))
    return receipts, protocols, errors
