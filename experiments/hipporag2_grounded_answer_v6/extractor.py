"""Gold-free answer extraction from literal, bound chains in the frozen V4 grammar.

SUPPORTED means asserted by these passages, not authoritative real-world truth.
No file I/O, answer labels, material labels, QIDs or API clients enter this module.
"""
import copy
import re
from entity_relation_binding import match, norm, entity_key
from evidence_span_grounding import locate


def families(pool):
    out = {}
    for d in pool:
        key = entity_key(d['text'].split('\n')[0], 'work')
        family = ' '.join(re.sub(r'\b(?:18|19|20)\d{2}\b', '', key).split())
        out.setdefault(family, set()).add(key)
    return out


def validate_fact(f, documents):
    d = documents.get(f.get('doc_id'))
    if not d or f.get('status') != 'SUPPORTED':
        return False
    a, b = f.get('start'), f.get('end')
    if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(d['text']):
        return False
    if d['text'][a:b] != f.get('span'):
        return False
    for p in f.get('additional_proof_spans', []):
        a, b = p.get('start'), p.get('end')
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(d['text']) or d['text'][a:b] != p.get('span'):
            return False
    return True


def decide(pool, selected_ids, trace):
    """Accept only a complete, unique-answer chain, otherwise use native answer.

    Enumeration uses *all* recognized candidate facts, not just the winning chain.
    Ambiguity detection is explicitly limited to the pre-existing finite grammar.
    """
    out = {'state': 'FALLBACK', 'reason': None, 'answer': None, 'chain': [],
           'Gold_used': False, 'truth_verified': False,
           'conflict_scope': 'recognized_finite_grammar_only', 'rewrites_native_response': False}
    if not trace.get('complete_chain'):
        return {**out, 'reason': 'NO_COMPLETE_VERIFIED_CHAIN'}
    edges = trace['query_graph']['edges']
    chain = trace.get('chosen_chain', [])
    docs = {x['doc_id']: x for x in pool}
    if not edges or len(edges) != len(chain) or edges[-1]['object'] != '?answer':
        return {**out, 'reason': 'INVALID_CHAIN_LENGTH_OR_TARGET'}
    if any(f['doc_id'] not in selected_ids or not validate_fact(f, docs) for f in chain):
        return {**out, 'reason': 'INVALID_SOURCE_SPAN_OR_DOCUMENT'}
    grounded = {f['fact_id']: f for g in trace['grounding'] for f in g['facts'] if validate_fact(f, docs)}
    if any(grounded.get(f['fact_id']) != f for f in chain):
        return {**out, 'reason': 'CHAIN_NOT_IN_GROUNDED_FACT_SET'}
    bindings = {}
    work_families = families(pool)
    for e, f in zip(edges, chain):
        status, new = match(e, f, bindings, version=2, work_families=work_families)
        if status != 'SUPPORTED':
            return {**out, 'reason': 'INVALID_TYPED_OR_SCOPED_BINDING'}
        bindings = new
    terminal = chain[-1]
    found = locate(terminal['span'], terminal['object'])
    if not found or norm(bindings['?answer']) != norm(terminal['object']):
        return {**out, 'reason': 'ANSWER_NOT_LITERAL_TERMINAL_SPAN'}
    # Do not silently beam-prune competing complete answers.
    states = [({}, frozenset())]
    for e in edges:
        expanded = {}
        for binding, ids in states:
            for f in grounded.values():
                status, new = match(e, f, binding, version=2, work_families=work_families)
                if status != 'SUPPORTED':
                    continue
                new_ids = ids | {f['doc_id']}
                if len(new_ids) > 5:
                    continue
                key = (tuple(sorted((k, norm(v)) for k, v in new.items())), tuple(sorted(new_ids)))
                expanded[key] = (new, new_ids)
                if len(expanded) > 4096:
                    return {**out, 'reason': 'ENUMERATION_CAP_FALLBACK'}
        states = list(expanded.values())
        if not states:
            return {**out, 'reason': 'NO_COMPLETE_CHAIN_ON_REVALIDATION'}
    answers = sorted({norm(b['?answer']) for b, _ in states})
    if len(answers) != 1:
        return {**out, 'reason': 'COMPETING_COMPLETE_ANSWERS', 'competing_answers': answers}
    answer = terminal['span'][found.start():found.end()]
    return {**out, 'state': 'EXTRACTIVE_ACCEPT', 'reason': 'UNIQUE_LITERAL_BOUND_CHAIN',
            'answer': answer, 'chain': chain, 'bindings': bindings,
            'answer_span': {'doc_id': terminal['doc_id'], 'start': terminal['start'] + found.start(),
                            'end': terminal['start'] + found.end(), 'text': answer},
            'complete_binding_states': len(states), 'recognized_complete_answers': answers}


def citation_payload(native, decision, selected_ids):
    """Same five documents; append source quotations, not a stronger abstain rule."""
    p = copy.deepcopy(native)
    if decision['state'] != 'EXTRACTIVE_ACCEPT':
        return p
    notes = []
    for i, f in enumerate(decision['chain']):
        note = {'hop': i + 1, 'document_position': selected_ids.index(f['doc_id']) + 1,
                'subject': f['subject'], 'relation': f['predicate'], 'object': f['object'],
                'scope': f['scope'], 'exact_quote': f['span'],
                'additional_same_document_quotes': [x['span'] for x in f.get('additional_proof_spans', [])]}
        notes.append(note)
    import json
    p['messages'].append({'role': 'user', 'content':
        'The following is an automatically checked reading aid using only quotations from the same five passages. '
        'It records a possible bound path; it does not certify that a source is authoritative. '
        'Use the passages and the stated question to answer in the original Thought: / Answer: format. '
        'No additional documents or reference answer are supplied.\n' + json.dumps(notes, ensure_ascii=False)})
    return p


def extractive_result(decision, native_result):
    if decision['state'] != 'EXTRACTIVE_ACCEPT':
        return {**native_result, 'generation_mode': 'EXACT_NATIVE_READER_FALLBACK'}
    text = '\n'.join(f"[{i+1}] {x['span']}" for i, x in enumerate(decision['chain']))
    return {'answer': decision['answer'], 'raw_response': 'Evidence path (deterministic, not LLM output):\n' + text + '\nAnswer: ' + decision['answer'],
            'generation_mode': 'DETERMINISTIC_EXTRACTIVE_ANSWER', 'request_key': None, 'metadata': {'API_tokens': 0},
            'answer_span': decision['answer_span'], 'not_native_reader_output': True}
