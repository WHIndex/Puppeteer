"""Fail-closed input and annotation checks for retrospective QA evaluation.

Label-aware functions are evaluator-only. They must not be imported into a
prediction worker. They neither infer missing evidence nor generate targets.
"""
from __future__ import annotations

import html
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class ValidationIssue(ValueError):
    code: str
    path: str
    status: str = 'INVALID'

    def __str__(self):
        return f'{self.status}:{self.code}:{self.path}'


def fail(code, path, status='INVALID'):
    raise ValidationIssue(code, path, status)


def nonempty_text(value, path):
    if not isinstance(value, str) or not value.strip():
        fail('EMPTY_OR_NONSTRING_TEXT', path)
    return value


def index_value(value, path):
    # bool is a subclass of int; accepting it silently selects a sentence.
    if type(value) is not int or value < 0:
        fail('INVALID_NONNEGATIVE_INTEGER_INDEX', path)
    return value


def paired_arrays(container, left, right, path):
    if not isinstance(container, dict):
        fail('EXPECTED_OBJECT', path)
    a, b = container.get(left), container.get(right)
    if not isinstance(a, list) or not isinstance(b, list):
        fail('EXPECTED_PARALLEL_LISTS', path)
    if len(a) != len(b):
        fail('PARALLEL_ARRAY_LENGTH_MISMATCH', path)
    return list(zip(a, b))


def context_documents(row, dataset):
    """Validate native/converted schemas while preserving document boundaries."""
    if not isinstance(row, dict):
        fail('EXPECTED_QUESTION_OBJECT', 'row')
    if dataset == 'MuSiQue':
        paragraphs = row.get('paragraphs')
        if not isinstance(paragraphs, list):
            fail('EXPECTED_PARAGRAPH_LIST', 'paragraphs')
        seen, docs = set(), []
        for i, p in enumerate(paragraphs):
            if not isinstance(p, dict):
                fail('EXPECTED_OBJECT', f'paragraphs[{i}]')
            idx = index_value(p.get('idx'), f'paragraphs[{i}].idx')
            if idx in seen:
                fail('DUPLICATE_PARAGRAPH_ID', f'paragraphs[{i}].idx')
            seen.add(idx)
            docs.append({'id': idx, 'title': nonempty_text(p.get('title'), f'paragraphs[{i}].title'),
                         'text': nonempty_text(p.get('paragraph_text'), f'paragraphs[{i}].paragraph_text')})
        if not docs:
            fail('EMPTY_CONTEXT', 'paragraphs', 'MISSING')
        return docs
    if dataset not in {'2WikiMultiHopQA', 'HotpotQA'}:
        fail('UNSUPPORTED_DATASET_SCHEMA', 'dataset', 'UNRESOLVED')
    context = row.get('context')
    pairs = paired_arrays(context, 'title', 'sentences', 'context') if isinstance(context, dict) else context
    if not isinstance(pairs, list):
        fail('EXPECTED_CONTEXT_LIST_OR_OBJECT', 'context')
    docs = []
    for i, pair in enumerate(pairs):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            fail('INVALID_DOCUMENT_PAIR', f'context[{i}]')
        title, sentences = pair
        nonempty_text(title, f'context[{i}].title')
        if not isinstance(sentences, list) or not sentences:
            fail('EMPTY_OR_INVALID_SENTENCE_LIST', f'context[{i}].sentences')
        # Empty strings are retained as positions but cannot count as support.
        if any(not isinstance(s, str) for s in sentences):
            fail('NONSTRING_SENTENCE', f'context[{i}].sentences')
        docs.append({'id': i, 'title': title, 'sentences': list(sentences), 'text': ''.join(sentences)})
    if not docs:
        fail('EMPTY_CONTEXT', 'context', 'MISSING')
    return docs


def validate_question_record(row, dataset):
    """Evaluator-only record check, including referenced annotation positions."""
    if not isinstance(row, dict):
        fail('EXPECTED_QUESTION_OBJECT', 'row')
    nonempty_text(row.get('question'), 'question')
    nonempty_text(row.get('id'), 'id')
    nonempty_text(row.get('answer'), 'answer')
    context_documents(row, dataset)
    if dataset == 'MuSiQue':
        if type(row.get('answerable')) is not bool:
            fail('INVALID_ANSWERABLE_FLAG', 'answerable', 'UNRESOLVED')
        decomposition = row.get('question_decomposition')
        if not isinstance(decomposition, list) or not decomposition:
            fail('MISSING_DECOMPOSITION', 'question_decomposition', 'MISSING')
        for i, part in enumerate(decomposition):
            if not isinstance(part, dict):
                fail('EXPECTED_OBJECT', f'question_decomposition[{i}]')
            nonempty_text(part.get('question'), f'question_decomposition[{i}].question')
            index_value(part.get('paragraph_support_idx'), f'question_decomposition[{i}].paragraph_support_idx')
    else:
        sf = row.get('supporting_facts')
        pairs = paired_arrays(sf, 'title', 'sent_id', 'supporting_facts') if isinstance(sf, dict) else sf
        if not isinstance(pairs, list) or not pairs:
            fail('MISSING_SUPPORT_ANNOTATIONS', 'supporting_facts', 'MISSING')
        if dataset == 'HotpotQA':
            nonempty_text(row.get('type'), 'type')
            nonempty_text(row.get('level'), 'level')
        elif dataset == '2WikiMultiHopQA':
            nonempty_text(row.get('type'), 'type')
            if not isinstance(row.get('evidences'), list) or not row['evidences']:
                fail('MISSING_EVIDENCE_TRIPLES', 'evidences', 'MISSING')
            for i, triple in enumerate(row['evidences']):
                if not isinstance(triple, list) or len(triple) != 3:
                    fail('INVALID_EVIDENCE_TRIPLE', f'evidences[{i}]')
                for j, value in enumerate(triple):
                    nonempty_text(value, f'evidences[{i}][{j}]')
    annotated_support_units(row, dataset)
    return {'status': 'VALID', 'dataset': dataset}


def annotated_support_units(row, dataset):
    """Evaluator-only annotation lookup. Ambiguity is never resolved by order."""
    docs = context_documents(row, dataset)
    if dataset == 'MuSiQue':
        by_id = {d['id']: d for d in docs}
        decomposition = row.get('question_decomposition')
        if not isinstance(decomposition, list) or not decomposition:
            fail('MISSING_DECOMPOSITION', 'question_decomposition', 'MISSING')
        units = []
        for i, part in enumerate(decomposition):
            if not isinstance(part, dict):
                fail('EXPECTED_OBJECT', f'question_decomposition[{i}]')
            idx = index_value(part.get('paragraph_support_idx'), f'question_decomposition[{i}].paragraph_support_idx')
            if idx not in by_id:
                fail('MISSING_SUPPORT_PARAGRAPH', f'question_decomposition[{i}]', 'MISSING')
            d = by_id[idx]
            units.append((d['title'], d['text']))
        return list(dict.fromkeys(units)), 'SUPPORT_PARAGRAPH', len(decomposition)
    sf = row.get('supporting_facts')
    pairs = paired_arrays(sf, 'title', 'sent_id', 'supporting_facts') if isinstance(sf, dict) else sf
    if not isinstance(pairs, list) or not pairs:
        fail('MISSING_SUPPORT_ANNOTATIONS', 'supporting_facts', 'MISSING')
    by_title = defaultdict(list)
    for d in docs:
        by_title[d['title']].append(d['sentences'])
    units = []
    for i, pair in enumerate(pairs):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            fail('INVALID_SUPPORT_PAIR', f'supporting_facts[{i}]')
        title, idx = pair
        nonempty_text(title, f'supporting_facts[{i}].title')
        index_value(idx, f'supporting_facts[{i}].index')
        candidates = {s[idx] for s in by_title.get(title, []) if idx < len(s)}
        if not candidates:
            fail('MISSING_SUPPORT_SENTENCE', f'supporting_facts[{i}]', 'MISSING')
        if len(candidates) != 1:
            fail('AMBIGUOUS_SUPPORT_SENTENCE', f'supporting_facts[{i}]', 'UNRESOLVED')
        text = next(iter(candidates))
        nonempty_text(text, f'supporting_facts[{i}].text')
        units.append((title, text))
    return list(dict.fromkeys(units)), 'SUPPORT_SENTENCE', None


@lru_cache(maxsize=40000)
def normalize_content(value):
    return ' '.join(unicodedata.normalize('NFKC', html.unescape(value)).casefold().split())


def boolean_flag(value):
    """Decode a known Boolean; absent/unknown flags are not observed negatives."""
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        if value.strip().lower() in {'true', '1'}:
            return True
        if value.strip().lower() in {'false', '0'}:
            return False
    fail('UNKNOWN_BOOLEAN_FLAG', 'flag', 'UNRESOLVED')


def evidence_coverage(units, documents):
    """Check nonempty units inside individual documents, never concatenated ones."""
    normalized = []
    for i, doc in enumerate(documents):
        if not isinstance(doc, str):
            fail('NONSTRING_DOCUMENT', f'documents[{i}]')
        normalized.append(normalize_content(doc))
    hits = []
    for i, unit in enumerate(units):
        if not isinstance(unit, (tuple, list)) or len(unit) != 2:
            fail('INVALID_EVIDENCE_UNIT', f'units[{i}]')
        text = normalize_content(nonempty_text(unit[1], f'units[{i}].text'))
        if not text:
            fail('EMPTY_NORMALIZED_EVIDENCE', f'units[{i}]')
        hits.append(any(text in doc for doc in normalized))
    return sum(hits), bool(hits) and all(hits)


def validate_blind_claim(payload, access_receipt=None):
    """Audit a claim only. This does not sandbox or launch prediction code."""
    forbidden = {'gold', 'gold_answer', 'gold_answers', 'answer', 'answer_aliases',
                 'supporting_facts', 'is_supporting', 'paragraph_support_idx',
                 'historical_reader', 'historical_reader_output', 'raw_response',
                 'evidences', 'oracle_chain', 'ground_truth', 'historical_answers'}
    compact_forbidden = {x.replace('_', '') for x in forbidden}
    found, invalid, active = [], [], set()
    def walk(value, path, depth=0):
        if depth > 64:
            invalid.append({'path':path,'reason':'NESTING_LIMIT'}); return
        if isinstance(value, (dict, list, tuple)):
            if id(value) in active:
                invalid.append({'path':path,'reason':'CYCLIC_CONTAINER'}); return
            active.add(id(value))
        if isinstance(value, dict):
            for k, v in value.items():
                if not isinstance(k, str):
                    invalid.append({'path':path,'reason':'NONSTRING_KEY'}); continue
                child = f'{path}.{k}'
                if re.sub(r'[_\s-]', '', k.casefold()) in compact_forbidden:
                    found.append(child)
                walk(v, child, depth+1)
        elif isinstance(value, (list, tuple)):
            if isinstance(value, tuple):
                invalid.append({'path':path,'reason':'NON_JSON_TUPLE'})
            for i, v in enumerate(value):
                walk(v, f'{path}[{i}]', depth+1)
        elif value is not None and type(value) not in (str, bool, int, float):
            invalid.append({'path':path,'reason':'NON_JSON_VALUE'})
        if isinstance(value, (dict, list, tuple)):
            active.remove(id(value))
    if not isinstance(payload, dict):
        invalid.append({'path':'$','reason':'EXPECTED_PAYLOAD_OBJECT'})
    walk(payload, '$')
    if found or invalid:
        return {'status': 'FORBIDDEN_FIELDS_PRESENT' if found else 'INVALID_PAYLOAD',
                'paths': found, 'invalid_payload_issues':invalid,
                'capability_isolation_verified': False}
    # A clean dictionary or declaration runtime_gold_access=False proves only
    # that these serialized keys are absent, not what a running process can read.
    return {'status': 'FIELDS_ABSENT_RUNTIME_ISOLATION_NOT_VERIFIED', 'paths': [],
            'capability_isolation_verified': False,
            'access_receipt_supplied': access_receipt is not None}
