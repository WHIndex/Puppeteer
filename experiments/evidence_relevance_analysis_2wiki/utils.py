"""Read-only reuse of prior numerical/provenance helpers."""
from pathlib import Path
import sys
import csv
import json
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent/'evidence_multiplicity_2wiki'))
from run_offline import (RUNS, SOURCE, FROZEN, TARGET, OTHER, COUNTER, DAMPING,
                        load_arm, validate_replay, protected_paths, get_provenance, filtered_ranking)
from mechanisms import duplicate_groups, normalize_sources, corrected_mixture
from common import MODEL_DIR, checked_run, chunk_id, read_json, read_jsonl, write_json, write_jsonl, now, stamp, sha256
from offline_diagnose import pagerank, align_reset, normalize, entity_id

MULTIPLICITY = ROOT/'runs/20261114_121219_evidence_multiplicity_2wiki'
HISTORY = ROOT/'runs/20261113_235711_identity_confusion_2wiki_campaign/rounds/02_adaptive20_budget3'
KS = [2, 5, 10, 20]


def save_csv(path, rows):
    if not rows:
        raise ValueError('No rows for '+str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def topk_metrics(label, method, ranking, gold, duplicate_ids, provenance=None, ks=KS):
    mapping = {key: (i+1, float(score)) for i, (key, score) in enumerate(ranking)}
    provenance = provenance or {}
    # Deduplication can retain a copy and remove the annotated original. Keep
    # this strict original-ID failure, rather than silently scoring a surrogate.
    missing = gold - set(mapping)
    worst = float('inf') if missing else max(mapping[key][0] for key in gold)
    records = []
    for k in ks:
        top = {key for key, _ in ranking[:k]}; boundary = ranking[min(k, len(ranking))-1][1]
        records.append({'condition': label, 'method': method, 'k': k,
                        'recall': len(gold & top)/len(gold), 'complete_evidence_coverage': gold <= top,
                        'worst_gold_rank': worst, 'duplicate_slots': len(top & duplicate_ids),
                        'missing_gold_count': len(missing),
                        'verified_copy_source_count': len({provenance[key] for key in top if key in provenance}),
                        'documents_without_verified_source': len(top - set(provenance)),
                        'boundary_score': float(boundary),
                        'worst_gold_boundary_margin': float('-inf') if missing else min(mapping[key][1] for key in gold)-float(boundary),
                        'gold_ranks': json.dumps({key: mapping[key][0] if key in mapping else None for key in sorted(gold)}),
                        'gold_boundary_margins': json.dumps({key: mapping[key][1]-float(boundary) if key in mapping else None for key in sorted(gold)})})
    return records


def historical_provenance(records, group, texts, clean_corpus):
    """Use frozen source pointers, verifying local originals by title AND body.

    A body match without a source pointer is deliberately insufficient. Source
    IDs describe copy provenance, not independent or reliable external sources.
    """
    from mechanisms import body_hash
    originals = {row['title']: row for row in clean_corpus}
    provenance = {}; audit = []
    for row in records:
        if row['group'] != group:
            continue
        text = row['title']+'\n'+row['text']; cid = chunk_id(text)
        assert row['chunk_id'] == cid and texts[cid] == text
        if not row.get('sources'):
            continue
        source_id = json.dumps({'source_records': sorted(row['sources']),
                               'frozen_body': body_hash(text)}, sort_keys=True)
        provenance[cid] = source_id
        for source in row['sources']:
            prefix = 'local:reproduce/dataset/2wikimultihopqa_corpus.json#'
            if not source.startswith(prefix):
                continue
            title = source[len(prefix):]
            original = originals.get(title)
            if original is None:
                raise ValueError('Frozen local source title missing: '+title)
            original_text = title+'\n'+original['text']; original_id = chunk_id(original_text)
            if original_id not in texts or texts[original_id] != original_text:
                raise ValueError('Local source is not in this saved corpus: '+title)
            identical = body_hash(text) == body_hash(original_text)
            audit.append({'copy_id': cid, 'source_record': source, 'original_id': original_id,
                          'exact_normalized_body_equal': identical})
            if identical:
                if original_id in provenance and provenance[original_id] != source_id:
                    raise ValueError('Conflicting copy provenance for '+original_id)
                provenance[original_id] = source_id
    return provenance, audit


def map_restricted_reset(donor_ids, donor_reset, target_ids, allowed=None):
    """Stable ID only; no renaming or automatic redistribution of lost mass."""
    target_set = set(target_ids)
    allowed = target_set if allowed is None else target_set & set(allowed)
    mapping = dict(zip(donor_ids, donor_reset))
    out = np.asarray([mapping.get(key, 0) if key in allowed else 0 for key in target_ids], dtype=float)
    lost = [{'id': key, 'raw_mass': float(value), 'reason': 'outside_common_support' if key in target_set else 'id_absent'}
            for key, value in mapping.items() if value > 0 and key not in allowed]
    return out, {'original_mass': float(donor_reset.sum()), 'retained_mass': float(out.sum()),
                 'unmapped_mass': float(sum(x['raw_mass'] for x in lost)), 'unmapped_nonzero_nodes': lost}
