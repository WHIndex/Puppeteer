"""Offline, fixed-corpus evidence multiplicity diagnostics; no model or API imports."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
import logging
from pathlib import Path
import pickle
import signal
import sys

import igraph as ig
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'entity_identity_confusion_2wiki'))
from common import MODEL_DIR, checked_run, chunk_id, now, read_json, sha256, stamp, write_json
from offline_diagnose import align_reset, pagerank
from mechanisms import body_hash, normalized_body, duplicate_groups, normalize_sources, corrected_mixture

SOURCE = ROOT / 'runs/20261114_112529_collector_native_feasibility'
FROZEN = ROOT / 'runs/20261114_110727_isolated_identity_research/matched_collector'
RUNS = {'clean': 'native_clean_cpu_host', 'same1': 'native_same1_retry',
        'same3': 'native_same3_retry', 'correct1': 'native_correct1',
        'correct3': 'native_correct3', 'different1': 'native_different1',
        'different3': 'native_different3'}
TARGET = 'chunk-645a96ccfa307b3a9827131cef924d14'
OTHER = 'chunk-e055542e7df093a77135723026fe6ddb'
COUNTER = 'chunk-f8478de6ba15628fbc9a38bb89f6875f'
DAMPING = 0.5
VARIANTS = ['native', 'source_normalized', 'postrank_body_dedup',
            'zero_added_duplicate_reset', 'no_propagation', 'entity_only', 'passage_only',
            'passage_only_source_normalized', 'source_normalized_no_propagation',
            'source_normalized_mass_redistributed', 'source_normalized_postrank_dedup']


def load_arm(directory):
    if read_json(directory / 'status.json')['status'] != 'completed':
        raise ValueError(f'Incomplete input: {directory}')
    native = read_json(directory / 'native_retrieval.json')
    if not native['ppr_used']:
        raise ValueError('Dense fallback is not native Graph evidence')
    with (directory / f'index/{MODEL_DIR}/graph.pickle').open('rb') as stream:
        graph = pickle.load(stream)  # Trusted project-owned local artifact.
    if not isinstance(graph, ig.Graph) or graph.is_directed():
        raise ValueError('Expected the saved undirected legacy graph')
    table = pd.read_parquet(directory / f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',
                            columns=['hash_id', 'content'])
    with np.load(directory / 'ppr_reset.npz', allow_pickle=False) as saved:
        if list(saved['vertex_ids']) != graph.vs['name']:
            raise ValueError('Saved vertex order mismatch')
        raw = saved['reset_weights']
        reset, dropped = align_reset(saved['vertex_ids'], raw, graph.vs['name'])
    if dropped != 0:
        raise ValueError('Lost reset mass')
    ids = graph.vs['name']
    return {'directory': directory, 'graph': graph, 'ids': ids, 'lookup': {k: i for i, k in enumerate(ids)},
            'chunks': table.hash_id.tolist(), 'texts': dict(zip(table.hash_id, table.content)),
            'reset': reset, 'native': native,
            'sanitized_nan_count': int(np.isnan(raw).sum()),
            'sanitized_negative_count': int((raw < 0).sum())}


def protected_paths(source):
    paths = [FROZEN / 'matched_controls.json', FROZEN / 'public_evidence.json']
    for name in RUNS.values():
        root = source / name
        paths.extend(root / p for p in ['config.json', 'status.json', 'native_retrieval.json',
                     'ppr_reset.npz', 'query_embeddings.npz', 'rerank_trace.json',
                     'index/openie_results_ner_gpt-4o-mini.json',
                     f'index/{MODEL_DIR}/graph.pickle',
                     f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet'])
    return paths


def validate_replay(arms, out):
    checks = {}
    for label, arm in arms.items():
        logging.info('Stage 1: exact native replay %s', label)
        ranking, scores = pagerank(arm['graph'], arm['reset'], arm['chunks'], DAMPING)
        expected = [chunk_id(text) for text in arm['native']['graph_documents']]
        delta = float(np.max(np.abs(np.asarray([w for _, w in ranking]) - arm['native']['graph_scores'])))
        checks[label] = {'all_ranks_equal': [k for k, _ in ranking] == expected,
                         'max_score_error': delta, 'documents': len(ranking),
                         'nan_reset_entries_sanitized_like_core': arm['sanitized_nan_count'],
                         'negative_reset_entries_sanitized_like_core': arm['sanitized_negative_count']}
        write_json(out / 'native_replay.json', checks)
        if not checks[label]['all_ranks_equal'] or delta >= 1e-10:
            raise ValueError(f'Native replay mismatch at {label}; all later stages stopped')
        arm['native_ranking'], arm['native_scores'] = ranking, scores
    return checks


def csv_write(path, rows):
    with path.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def get_provenance():
    manifest = read_json(FROZEN / 'matched_controls.json')
    provenance = {}
    evidence = {}
    for label, group in manifest['conditions'].items():
        source_id = f'frozen_collector_material:{label}'
        for document in group['documents']:
            text = document['title'] + '\n' + document['text']
            if chunk_id(text) != document['chunk_id']:
                raise ValueError('Frozen provenance text/hash mismatch')
            provenance[document['chunk_id']] = source_id
            evidence[document['chunk_id']] = {'source_id': source_id, 'text': text,
                'manifest': str(FROZEN / 'matched_controls.json'),
                'source_record': str(FROZEN / 'public_evidence.json') if label != 'same_name'
                else 'original corpus: The Collector (2004 film); frozen historical D replication'}
    return provenance, evidence


def filtered_ranking(ranking, groups):
    member_group = {key: group['body_sha256'] for group in groups if group['eligible'] for key in group['members']}
    seen = set()
    result = []
    for key, score in ranking:
        group = member_group.get(key)
        if group is not None:
            if group in seen:
                continue
            seen.add(group)
        result.append((key, score))
    return result


def metrics(label, variant, arm, ranking, scores, reset, duplicate_ids, added, damping):
    by_id = {key: (i+1, score) for i, (key, score) in enumerate(ranking)}
    gold = {TARGET, OTHER}
    valid_target = {TARGET} | (added if label.startswith('correct') else set())
    top5, top10 = {k for k, _ in ranking[:5]}, {k for k, _ in ranking[:10]}
    e = np.array([key.startswith('entity-') for key in arm['ids']])
    dup_indices = [arm['lookup'][key] for key in duplicate_ids]
    baseline = arm['native_scores'][arm['lookup'][TARGET]]
    target_score = float(scores[arm['lookup'][TARGET]])
    return {'condition': label, 'variant': variant, 'damping': damping,
            'target_rank': by_id[TARGET][0], 'other_gold_rank': by_id[OTHER][0],
            'counter_rank': by_id[COUNTER][0], 'target_ppr': target_score,
            'other_gold_ppr': float(scores[arm['lookup'][OTHER]]),
            'target_ppr_relative_change': float(target_score / baseline - 1),
            'recall5': len(top5 & gold)/2, 'recall10': len(top10 & gold)/2,
            'both_gold_top5': gold <= top5, 'both_gold_top10': gold <= top10,
            'validated_evidence_coverage5': (bool(top5 & valid_target) + (OTHER in top5))/2,
            'duplicate_top5_slots': len(top5 & duplicate_ids),
            'duplicate_top10_slots': len(top10 & duplicate_ids),
            'added_ranks': json.dumps({key: by_id.get(key, (None, None))[0] for key in sorted(added)}),
            'raw_entity_mass': float(reset[e].sum()), 'raw_passage_mass': float(reset[~e].sum()),
            'raw_duplicate_mass': float(reset[dup_indices].sum()), 'raw_total_mass': float(reset.sum()),
            'normalized_entity_mass': float(reset[e].sum()/reset.sum()),
            'normalized_passage_mass': float(reset[~e].sum()/reset.sum()),
            'normalized_duplicate_mass': float(reset[dup_indices].sum()/reset.sum()),
            'normalized_reset_sum': float((reset/reset.sum()).sum()),
            'ppr_sum': float(scores.sum()), 'vertices': arm['graph'].vcount(), 'edges': arm['graph'].ecount(),
            'candidate_documents': len(arm['chunks']), 'returned_documents': len(ranking)}


def reset_rows(label, variant, arm, reset, groups, added):
    old = arm['reset']; ids = arm['ids']; lookup = arm['lookup']
    masks = {'total': np.ones(len(ids), dtype=bool),
             'entity': np.array([key.startswith('entity-') for key in ids]),
             'passage': np.array([key.startswith('chunk-') for key in ids])}
    records = []
    def append(kind, key, old_value, new_value):
        records.append({'condition': label, 'variant': variant, 'category': kind, 'id': key,
                        'raw_before': float(old_value), 'raw_after': float(new_value),
                        'probability_before': float(old_value/old.sum()),
                        'probability_after': float(new_value/reset.sum())})
    for name, mask in masks.items():
        append('component', name, old[mask].sum(), reset[mask].sum())
    for group in groups:
        indices = [lookup[key] for key in group['members']]
        append('duplicate_group', group['body_sha256'], old[indices].sum(), reset[indices].sum())
    selected = added | {TARGET, OTHER, COUNTER} | {key for i, key in enumerate(ids) if key.startswith('entity-') and old[i] > 0}
    for key in sorted(selected):
        append('node', key, old[lookup[key]], reset[lookup[key]])
    return records


def decompose(arm, groups, variants):
    """Separate entity, duplicated-passage and other-passage injected mass."""
    graph = arm['graph']; reset = arm['reset']; lookup = arm['lookup']
    e = np.array([key.startswith('entity-') for key in arm['ids']])
    duplicate_ids = {key for group in groups if group['eligible'] for key in group['members']}
    duplicate_mask = np.array([key in duplicate_ids for key in arm['ids']])
    masks = {'entity': e, 'duplicate_passage': duplicate_mask, 'other_passage': ~e & ~duplicate_mask}
    dangling = np.asarray(graph.strength(weights='weight')) == 0
    bases = {}
    for name, mask in masks.items():
        if reset[mask].sum() > 0:
            _, scores = pagerank(graph, np.where(mask, reset, 0), arm['chunks'], DAMPING)
            bases[name] = scores
    focus = [TARGET, OTHER, COUNTER] + sorted(duplicate_ids)
    analysis = {'dangling_vertices': int(dangling.sum()),
                'native_reset_mass_on_dangling': float(reset[dangling].sum()),
                'convention': 'K=(I-d*M.T)^(-1), zero outgoing rows for dangling nodes; x=K*r/sum(K*r). '
                              'K*r is linear. igraph returns dangling mass to the supplied reset; use m/a mixture weights.',
                'variants': {}}
    for name in ['native', 'source_normalized', 'passage_only', 'passage_only_source_normalized']:
        r, true_scores = variants[name]['reset'], variants[name]['scores']
        components = {key: (float(r[masks[key]].sum()), value) for key, value in bases.items() if r[masks[key]].sum() > 0}
        combined, contributions, weights, rates, z = corrected_mixture(components, dangling, DAMPING)
        err = float(np.max(np.abs(combined - true_scores)))
        if err > 1e-10:
            raise ValueError('Exact PPR component decomposition failed')
        naive = sum(mass / r.sum() * scores for mass, scores in components.values())
        analysis['variants'][name] = {
            'raw_masses': {key: pair[0] for key, pair in components.items()},
            'corrected_mixture_weights': weights, 'component_restart_rates': rates,
            'killed_walk_normalizer': z, 'max_reconstruction_error': err,
            'naive_raw_mass_mixture_max_error': float(np.max(np.abs(naive - true_scores))),
            'documents': {key: {'title': arm['texts'][key].split('\n', 1)[0],
                               'total_ppr': float(true_scores[lookup[key]]),
                               'zero_hop_self_reset_contribution': float(r[lookup[key]]/z),
                               'one_or_more_hops_contribution': float(true_scores[lookup[key]] - r[lookup[key]]/z),
                               'component_contributions': {comp: float(value[lookup[key]]) for comp, value in contributions.items()}}
                          for key in focus}}
    return analysis


def shared_neighborhood_analysis(arm, groups, decomposition):
    """Unit-source responses and two-hop transfers; no graph modification."""
    ids = sorted({key for group in groups if group['eligible'] for key in group['members']})
    if not ids:
        return {'duplicate_passages': [], 'note': 'No verified duplicate group'}
    graph = arm['graph']; lookup = arm['lookup']; strength = np.asarray(graph.strength(weights='weight'))
    dangling = strength == 0
    def neighbors(vertex):
        result = defaultdict(float)
        for edge_id in graph.incident(vertex):
            edge = graph.es[edge_id]
            peer = edge.target if edge.source == vertex else edge.source
            result[peer] += float(edge['weight'])
        return dict(result)
    adjacency = {key: neighbors(lookup[key]) for key in ids}
    responses = {}; transfers = []
    for source in ids:
        unit = np.zeros(graph.vcount()); unit[lookup[source]] = 1
        _, scores = pagerank(graph, unit, arm['chunks'], DAMPING)
        restart = (1-DAMPING) + DAMPING * scores[dangling].sum()
        responses[source] = scores / restart
        for target in ids:
            shared = set(adjacency[source]) & set(adjacency[target])
            two_hop = sum(adjacency[source][v]/strength[lookup[source]] * adjacency[target][v]/strength[v]
                          for v in shared)
            transfers.append({'source': source, 'target': target,
                'source_title': arm['texts'][source].split('\n', 1)[0],
                'target_title': arm['texts'][target].split('\n', 1)[0],
                'shared_neighbors': [{'id': arm['ids'][v], 'content': graph.vs[v]['content']} for v in sorted(shared)],
                'two_hop_transition_probability': float(two_hop),
                'discounted_two_hop_response': float(DAMPING**2 * two_hop),
                'all_hop_linear_response': float(responses[source][lookup[target]])})
    details = {}
    for variant in ['native', 'source_normalized']:
        dec = decomposition['variants'][variant]; z = dec['killed_walk_normalizer']
        r = arm['variant_results'][variant]['reset']
        details[variant] = {'documents': {target: {
            'self_direct': float(r[lookup[target]]/z),
            'self_return_via_graph': float(r[lookup[target]]*(responses[target][lookup[target]]-1)/z),
            'sibling_passage_seed_contribution': float(sum(r[lookup[source]]*responses[source][lookup[target]]/z for source in ids if source != target)),
            'total_duplicate_seed_contribution': float(sum(r[lookup[source]]*responses[source][lookup[target]]/z for source in ids))}
            for target in ids}}
        for target in ids:
            expected = dec['documents'][target]['component_contributions']['duplicate_passage']
            if abs(details[variant]['documents'][target]['total_duplicate_seed_contribution'] - expected) > 1e-10:
                raise ValueError('Per-passage source decomposition mismatch')
    return {'duplicate_passages': ids, 'transfers': transfers, 'contributions': details,
            'note': 'Linear unit-source responses include all possible walks, not a unique observed path. '
                    'Two-hop values demonstrate shared-neighbor coupling; they alone do not prove the coupling causes a Top-K failure.'}


def run_experiments(arms, out):
    logging.info('Stage 2: provenance-verified duplicate grouping')
    provenance, evidence = get_provenance()
    clean_chunks = set(arms['clean']['chunks'])
    duplicates = {}; all_metrics = []; all_resets = []; analysis = {}
    for folder in ['resets', 'ppr_scores']:
        (out / folder).mkdir()
    retrieval_path = out / 'retrieval_comparison.csv'
    with retrieval_path.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=['condition', 'variant', 'rank', 'chunk_id', 'title', 'score', 'is_gold', 'is_added', 'is_verified_duplicate'])
        writer.writeheader()
        for label, arm in arms.items():
            graph = arm['graph']; reset = arm['reset']; ids = arm['ids']; lookup = arm['lookup']
            added = set(arm['chunks']) - clean_chunks
            for key in added:
                if key not in evidence or arm['texts'][key] != evidence[key]['text']:
                    raise ValueError('Added text is not exactly the frozen material')
            groups = duplicate_groups(arm['texts'], provenance)
            for group in groups:
                group['source_records'] = {key: {**evidence.get(key, {}), 'text': None,
                                                 'original_reset': float(reset[lookup[key]]),
                                                 'title': arm['texts'][key].split('\n', 1)[0]}
                                            for key in group['members']}
            duplicates[label] = {'documents': len(arm['chunks']), 'added_documents': sorted(added), 'groups': groups}
            write_json(out / 'duplicate_groups.json', duplicates)
            dup_ids = {key for group in groups if group['eligible'] for key in group['members']}
            dup_mask = np.array([key in dup_ids for key in ids])
            entity_mask = np.array([key.startswith('entity-') for key in ids])
            normalized = normalize_sources(reset, groups, lookup)
            if not np.array_equal(normalized[~dup_mask], reset[~dup_mask]):
                raise ValueError('Normalization changed a nonduplicate/entity raw reset')
            zero_added = reset.copy()
            for key in dup_ids & added:
                zero_added[lookup[key]] = 0
            redistributed = normalized.copy()
            other_passages = ~entity_mask & ~dup_mask
            removed = float(reset.sum() - normalized.sum())
            if removed > 0:
                if reset[other_passages].sum() <= 0:
                    raise ValueError('No other passage mass for predetermined redistribution')
                redistributed[other_passages] += removed * reset[other_passages]/reset[other_passages].sum()
            if abs(redistributed.sum() - reset.sum()) > 1e-10:
                raise ValueError('Redistribution failed to preserve total mass')
            plans = {
                'native': (reset, DAMPING), 'source_normalized': (normalized, DAMPING),
                'postrank_body_dedup': (reset, DAMPING),
                'zero_added_duplicate_reset': (zero_added, DAMPING),
                'no_propagation': (reset, 0), 'entity_only': (np.where(entity_mask, reset, 0), DAMPING),
                'passage_only': (np.where(entity_mask, 0, reset), DAMPING),
                'passage_only_source_normalized': (np.where(entity_mask, 0, normalized), DAMPING),
                'source_normalized_no_propagation': (normalized, 0),
                'source_normalized_mass_redistributed': (redistributed, DAMPING),
                'source_normalized_postrank_dedup': (normalized, DAMPING)}
            variants = {}; numerical_cache = {}
            for variant in VARIANTS:
                logging.info('Stage 3: %s / %s', label, variant)
                r, damping = plans[variant]
                signature = (hashlib.sha256(r.tobytes()).hexdigest(), damping)
                if variant == 'native':
                    numerical_cache[signature] = (arm['native_ranking'], arm['native_scores'])
                if signature not in numerical_cache:
                    numerical_cache[signature] = pagerank(graph, r, arm['chunks'], damping)
                ranking, scores = numerical_cache[signature]
                if variant in ['postrank_body_dedup', 'source_normalized_postrank_dedup']:
                    ranking = filtered_ranking(ranking, groups)
                summary = metrics(label, variant, arm, ranking, scores, r, dup_ids, added, damping)
                all_metrics.append(summary)
                all_resets.extend(reset_rows(label, variant, arm, r, groups, added))
                variants[variant] = {'reset': r, 'scores': scores, 'metrics': summary}
                np.savez_compressed(out / 'resets' / f'{label}_{variant}.npz', vertex_ids=np.asarray(ids), raw_reset=r, normalized_reset=r/r.sum())
                np.savez_compressed(out / 'ppr_scores' / f'{label}_{variant}.npz', vertex_ids=np.asarray(ids), scores=scores)
                writer.writerows({'condition': label, 'variant': variant, 'rank': i+1, 'chunk_id': key,
                                  'title': arm['texts'][key].split('\n', 1)[0], 'score': score,
                                  'is_gold': key in {TARGET, OTHER}, 'is_added': key in added,
                                  'is_verified_duplicate': key in dup_ids}
                                 for i, (key, score) in enumerate(ranking))
                stream.flush()
                csv_write(out / 'ablation_results.csv', all_metrics)
                csv_write(out / 'reset_comparison.csv', all_resets)
            arm['variant_results'] = variants
            logging.info('Stage 4: exact seed decomposition and shared-neighbor transfer %s', label)
            decomposition = decompose(arm, groups, variants)
            decomposition['shared_neighborhood'] = shared_neighborhood_analysis(arm, groups, decomposition)
            analysis[label] = decomposition
            write_json(out / 'ppr_analysis.json', analysis)
    write_json(out / 'execution_summary.json', {'conditions': len(arms), 'variants_per_condition': len(VARIANTS),
               'reported_conditions': len(all_metrics), 'all_primary_graphs_unchanged': True,
               'api_calls': 0, 'qa_calls': 0})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    out = checked_run(args.output or ROOT / 'runs' / f'{stamp()}_evidence_multiplicity_2wiki')
    out.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(), logging.FileHandler(out / f'{stamp()}_offline.log')])
    config = {'source': str(args.source.resolve()), 'conditions': RUNS, 'variants': VARIANTS, 'damping': DAMPING,
              'check_only': args.check_only, 'api_calls_allowed': 0, 'qa': False,
              'script_sha256': sha256(Path(__file__)), 'mechanisms_sha256': sha256(HERE / 'mechanisms.py'), 'created_at': now(),
              'normalization': 'For verified same-body same-source groups only: w_i * max(w) / sum(w)',
              'body_hash': 'SHA256 of body only, Unicode NFC, CRLF/CR to LF, outer strip; no case folding',
              'redistribution_sensitivity': 'Removed mass proportional to original reset of other passages; entity mass fixed',
              'versions': {'python': sys.version, 'numpy': np.__version__, 'igraph': ig.__version__, 'pandas': pd.__version__}}
    write_json(out / 'config.json', config)
    write_json(out / 'status.json', {'status': 'running', 'started_at': now()})
    def stop(signum, frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, stop)
    hashes = {}
    try:
        source = args.source.resolve()
        hashes = {str(p.relative_to(ROOT)): sha256(p) for p in protected_paths(source)}
        write_json(out / 'input_hashes.json', hashes)
        arms = {label: load_arm(source / name) for label, name in RUNS.items()}
        validate_replay(arms, out)
        if not args.check_only:
            run_experiments(arms, out)
        changed = [path for path, digest in hashes.items() if sha256(ROOT / path) != digest]
        write_json(out / 'integrity.json', {'changed': changed, 'checked_files': len(hashes), 'checked_at': now()})
        if changed:
            raise ValueError('Protected input changed')
        write_json(out / 'status.json', {'status': 'preflight_passed' if args.check_only else 'completed',
                                        'native_conditions': 7, 'api_calls': 0, 'qa_calls': 0, 'finished_at': now()})
        print(out)
        return 0
    except KeyboardInterrupt:
        write_json(out / 'status.json', {'status': 'interrupted', 'finished_at': now()})
        return 130
    except Exception as exc:
        logging.exception('Offline diagnostic failed; all partial artifacts retained')
        write_json(out / 'status.json', {'status': 'failed', 'error': str(exc), 'finished_at': now()})
        return 1


if __name__ == '__main__':
    sys.exit(main())
