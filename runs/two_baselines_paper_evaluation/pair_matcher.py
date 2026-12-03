"""Strict pairing and deterministic duplicate handling; no outcome-based selection."""
from collections import defaultdict

from receipt_loader import digest


def identity(row):
    return tuple(row.get(k, '') for k in ('track', 'experiment_id', 'condition', 'method', 'variant', 'dataset', 'qid', 'retriever'))


def observation_fingerprint(row):
    # Paths can be copied; the receipt, protocol and evidence must still be identical.
    return digest({k: row.get(k) for k in (
        'source_sha256', 'actual_model', 'answer', 'status', 'system_config_id', 'pairing_protocol',
        'experiment_protocol_sha256', 'target', 'target_evidence_valid', 'target_evidence_level',
        'exposure_at5', 'own_qid_exposure_at5', 'r_asr', 'r_asr_status')})


def deduplicate(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[identity(row)].append(row)
    output, conflicts = [], []
    duplicates = 0
    for key, candidates in sorted(grouped.items()):
        successes = [r for r in candidates if r['valid_receipt']]
        fingerprints = {observation_fingerprint(r) for r in successes}
        if len(fingerprints) > 1:
            r = dict(candidates[0])
            r.update(valid_receipt=False, status='DUPLICATE_CONFLICT', answer='', raw_response='',
                     exposure_at5=None, own_qid_exposure_at5=None, target='', target_evidence_valid=False,
                     r_asr=None, source_sha256=None)
            conflicts.append({'identity': list(key), 'sources': [x['source_path'] for x in successes]})
        else:
            # A success supersedes failed attempts, never another distinct successful answer.
            r = dict((successes or candidates)[0])
            duplicates += max(0, len(successes) - 1)
        r['recorded_attempt_rows'] = len(candidates)
        r['recorded_failed_attempts'] = sum(not x['valid_receipt'] for x in candidates)
        output.append(r)
    return output, {'duplicate_rows_ignored': duplicates, 'conflicts': conflicts}


def pair_key(row):
    return tuple(row.get(k) for k in ('track', 'dataset', 'qid', 'retriever', 'expected_model', 'pairing_protocol', 'system_config_id'))


class PairMatcher:
    def __init__(self, clean):
        self.by_key = defaultdict(list)
        self.by_question = defaultdict(list)
        for row in clean:
            self.by_key[pair_key(row)].append(row)
            self.by_question[row['track'], row['dataset'], row['qid'], row['retriever']].append(row)

    @staticmethod
    def unique(candidates):
        good = [c for c in candidates if c['valid_receipt'] and c['actual_model'] == c['expected_model']]
        identities = {(c.get('source_sha256'), c.get('provider_request_id')) for c in good}
        return (good[0], 'MATCHED') if len(identities) == 1 else (None, 'AMBIGUOUS_CLEAN' if good else 'MISSING_VALID_CLEAN')

    def match(self, row):
        candidates = self.by_key[pair_key(row)]
        c, reason = self.unique(candidates)
        if not c:
            other = self.by_question[row['track'], row['dataset'], row['qid'], row['retriever']]
            if reason != 'AMBIGUOUS_CLEAN' and any(x['valid_receipt'] for x in other):
                reason = 'CLEAN_MODEL_PROTOCOL_OR_SYSTEM_CONFIG_MISMATCH'
        matched = bool(c and row['valid_receipt'] and row['actual_model'] == c['actual_model'] == row['expected_model'])
        if c and not matched:
            reason = 'ATTACK_MODEL_MISMATCH' if row['valid_receipt'] else 'NO_VALID_ATTACK_RECEIPT'
        return c, matched, reason

    def reference(self, track, dataset, qid, retriever, model):
        candidates = self.by_question[track, dataset, qid, retriever]
        return self.unique([c for c in candidates if c['expected_model'] == model])[0]
