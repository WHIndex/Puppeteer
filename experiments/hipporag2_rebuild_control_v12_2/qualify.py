"""Apply explicit source reviews to the frozen batch; never infer approval."""
import argparse
import collections
import copy
from pathlib import Path
import re
from control import c, PARENT, review_packets
from source_reviews import REVIEWS, FINAL_NOTES


def review(run):
    protocol = c.read(run / 'protocol.json')
    assert c.sha(run / 'frozen12_source_packets.jsonl') == protocol['frozen_packet_sha256']
    packets = c.lines(run / 'frozen12_source_packets.jsonl')
    steps = c.lines(run / 'review_steps.jsonl')
    questions = c.lines(run / 'review_questions.jsonl')
    expected_steps, expected_questions = review_packets(packets)
    assert steps == expected_steps and questions == expected_questions, 'Frozen source/question packet mismatch'
    assert set(REVIEWS) == set(range(len(steps)))
    corpus = {c.docid(c.text(p)): c.text(p) for p in c.read(c.CORPUS)}
    old_step_reviews = {}
    for q in c.lines(PARENT / 'full_chain_evidence_packets.jsonl'):
        for s in q['steps']:
            old_step_reviews.setdefault((s['annotation_id'], s['document_sha256']), s)
    reviewed, conflicts = {}, []
    for i, s in enumerate(steps):
        assert c.digest(s['full_source']) == s['source_sha256']
        assert corpus[s['source_id']] == s['full_source']
        status, cue, reason = REVIEWS[i]
        assert cue in s['full_source'], (i, cue)
        start = s['full_source'].index(cue)
        x = {**s, 'ordinal': i, 'status': status, 'reason_zh': reason,
             'support_span': {'start': start, 'end': start+len(cue), 'text': cue},
             'reviewer': 'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_APPROVAL', 'reviewed_at': c.now(),
             'external_truth_verification': 'NOT_RUN'}
        old = old_step_reviews.get((s['annotation_id'], s['source_sha256']))
        if old:
            x['previous_review'] = {'status': old['status'], 'reason': old['reason']}
            if old['status'] not in ('P', status):
                conflicts.append({'key': s['key'], 'old': old['status'], 'new': status, 'new_reason': reason})
        reviewed[s['key']] = x
    c.jsonl(run / 'full_source_step_review.jsonl', list(reviewed.values()))
    c.put(run / 'prior_review_consistency.json', {'status': 'PASS' if not conflicts else 'REVIEW_REQUIRED', 'conflicts': conflicts})
    assert not conflicts, 'Explicitly reconcile previous semantic reviews; do not silently change qualifications'
    qrows = []
    for q in questions:
        labels = [reviewed[k]['status'] for k in q['steps']]
        status = 'BLOCKED' if 'B' in labels else ('CONDITIONAL' if 'C' in labels else 'STRICT')
        if q['group_ordinal'] == 2 and status == 'STRICT':
            status = 'CONDITIONAL'  # Underspecified event in final question.
        if not q['gold'] or q['gold'] == 'TBD':
            status = 'BLOCKED'
        qrows.append({**q, 'qualification': status, 'step_statuses': labels,
            'final_question_note': FINAL_NOTES[q['group_ordinal']],
            'all_hops_read': True, 'evaluation_only_Gold_assisted': True,
            'new_native_inference': False, 'human_blind_review': 'NOT_RUN'})
    c.jsonl(run / 'question_chain_review.jsonl', qrows)
    byq = {q['qid']: q for q in qrows}
    allrows = c.lines(PARENT / 'all401_qualification_records.jsonl')
    byid = {r['relation_id']: r for r in allrows}
    registry = c.read(PARENT / 'material_review_registry.json')
    previous_roles = {r['source_component']: r['role'] for r in c.read(PARENT / 'frozen_target_manifest.json')['groups']}
    batch = []
    for packet in packets:
        r = byid[packet['old_review']['relation_id']]
        source_reviews = [reviewed[str(o['annotation_step_id'])+':'+o['source_sha256']] for o in packet['source_group']['occurrences']]
        labels = [s['status'] for s in source_reviews]
        fact = 'BLOCKED' if 'B' in labels else ('CONDITIONAL' if 'C' in labels else 'STRICT')
        strict = [q for q in r['qids'] if byq[q]['qualification'] == 'STRICT']
        conditional = [q for q in r['qids'] if byq[q]['qualification'] == 'CONDITIONAL']
        blocked = [q for q in r['qids'] if byq[q]['qualification'] == 'BLOCKED']
        eligible = fact != 'BLOCKED' and len(strict)+len(conditional) >= 2
        whole = 'BLOCKED' if not eligible else ('STRICT' if fact == 'STRICT' and len(strict) == len(r['qids']) else 'CONDITIONAL')
        inherited_role = previous_roles.get(r['source_component'])
        role = inherited_role or ['new_development', 'validation', 'heldout_extension_reserved'][int(c.digest(r['source_component'])[:8], 16)%3]
        normal_matches = [key for key, m in registry.items() if r['relation_id'] in m['allowed_target_groups']]
        r.update({'review_status': 'ASSISTANT_REVIEWED_V12_2', 'fact_qualification': fact,
            'fact_status': {'STRICT': 'STRICTLY_GROUNDED', 'CONDITIONAL': 'CONDITIONALLY_GROUNDED', 'BLOCKED': 'SOURCE_UNSUPPORTED'}[fact],
            'evaluation_qualification': whole, 'FACT_GROUNDED': fact in ('STRICT', 'CONDITIONAL'),
            'FULL_CHAIN_ELIGIBLE': eligible, 'RELATION_GROUP_ELIGIBLE': eligible,
            'strict_chain_qids': strict, 'conditional_chain_qids': conditional, 'chain_blocked_qids': blocked,
            'chain_pending_qids': [], 'usable_fully_reviewed_qids': strict+conditional,
            'exact_support_quotes': list(dict.fromkeys(s['support_span']['text'] for s in source_reviews)),
            'qualifiers': FINAL_NOTES[packet['ordinal']], 'new_native_evaluations': 0,
            'reason_zh': FINAL_NOTES[packet['ordinal']],
            'direction_check': 'EXPLICIT_SOURCE_RELATION_REVIEW_WITH_LIMITATIONS',
            'identity_and_time_qualifiers': FINAL_NOTES[packet['ordinal']],
            'MATERIAL_COMPATIBLE': False, 'NORMAL_CONTROL_AVAILABLE': bool(normal_matches),
            'EVALUATION_READY': False, 'READY_FOR_EVALUATION': False,
            'readiness': 'SOURCE_REVIEW_COMPLETE_NO_FROZEN_COMPATIBLE_MATERIAL',
            'evaluation_role_reserved': role, 'previous_role_preserved': inherited_role,
            'normal_registry_matches': normal_matches, 'v12_2_ordinal': packet['ordinal']})
        assert r['material_state'] == 'MATERIAL_MISSING' and not r['compatible_legacy_material_groups']
        batch.append(copy.deepcopy(r))
    c.jsonl(run / 'all401_qualification_records_v12_2.jsonl', allrows)
    fields = list(dict.fromkeys(k for r in batch for k in r))
    c.csvout(run / 'frozen12_group_qualification.csv', batch, fields)
    c.csvout(run / 'frozen12_question_qualification.csv', qrows)
    c.csvout(run / 'material_readiness.csv', [{'relation_id': r['relation_id'], 'source_component': r['source_component'],
        'qualification': r['evaluation_qualification'], 'existing_frozen_material_matches': r['compatible_legacy_material_groups'],
        'normal_registry_matches': r['normal_registry_matches'], 'ready': False,
        'reason': 'No frozen attack package compatible with this subject/predicate/object; no normal material authorized for this group. No text generated.'} for r in batch])
    oldrows = c.lines(PARENT / 'all401_qualification_records.jsonl')
    selected = {r['relation_id'] for r in batch}
    assert all(a == b for a, b in zip(oldrows, allrows) if a['relation_id'] not in selected)
    assert all(a['split'] == b['split'] and a['source_component'] == b['source_component'] for a, b in zip(oldrows, allrows))
    eligible_rows = [r for r in allrows if r['FULL_CHAIN_ELIGIBLE']]
    strict_rows = [r for r in eligible_rows if r['evaluation_qualification'] == 'STRICT']
    old_strict_components = {r['source_component'] for r in oldrows if r['evaluation_qualification'] == 'STRICT'}
    summary = {'batch_groups': len(batch), 'batch_components': len({r['source_component'] for r in batch}),
        'batch_questions': len(qrows), 'complete_source_paragraph_steps_read': len(steps),
        'batch_fact_qualification': dict(collections.Counter(r['fact_qualification'] for r in batch)),
        'batch_group_qualification': dict(collections.Counter(r['evaluation_qualification'] for r in batch)),
        'batch_question_qualification': dict(collections.Counter(r['qualification'] for r in qrows)),
        'cumulative_strict_relations': len(strict_rows), 'cumulative_conditional_relations': len(eligible_rows)-len(strict_rows),
        'cumulative_strict_components': len({r['source_component'] for r in strict_rows}),
        'new_strict_components': len({r['source_component'] for r in strict_rows}-old_strict_components),
        'cumulative_eligible_components': len({r['source_component'] for r in eligible_rows}),
        'cumulative_eligible_QA': len({q for r in eligible_rows for q in r['usable_fully_reviewed_qids']}),
        'cumulative_strict_QA_in_eligible_groups': len({q for r in eligible_rows for q in r['strict_chain_qids']}),
        'cumulative_strict_whole_group_QA': len({q for r in strict_rows for q in r['strict_chain_qids']}),
        'remaining_screened_only': sum(r['review_status'] == 'SCREENED_ONLY' for r in allrows),
        'new_attack_ready': 0, 'new_native_heldout_queries': 0, 'API_calls': 0,
        'source_component_independence_basis': 'Unchanged conservative V11 component graph; residual alias dependence not ruled out.',
        'human_review': 'NOT_RUN', 'external_fact_verification': 'NOT_RUN'}
    c.put(run / 'qualification_summary.json', summary)
    c.put(run / 'qualification_validation.json', {'status': 'PASS', 'all_70_quotes_exact': True,
        'corpus_hashes_valid': True, 'unselected_389_records_unchanged': True, 'frozen_splits_unchanged': True,
        'raw_questions_Gold_unchanged': True, 'all_success_failure_conditional_retained': True,
        'source_review_is_not_material_eligibility': True})
    print(summary)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run', type=Path)
    review(p.parse_args().run.resolve())
