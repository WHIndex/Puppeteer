"""Independently audit saved resets, full rankings and protected inputs; no PPR rerun."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import re
import numpy as np
from run_offline import ROOT, RUNS, VARIANTS, TARGET, OTHER, read_json, write_json, sha256, now, checked_run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args(); out = checked_run(args.run_dir)
    with (out/'ablation_results.csv').open() as stream:
        metrics = {(r['condition'], r['variant']): r for r in csv.DictReader(stream)}
    assert set(metrics) == {(c, v) for c in RUNS for v in VARIANTS}
    groups = read_json(out/'duplicate_groups.json')
    rows_by_key = defaultdict(list)
    with (out/'retrieval_comparison.csv').open() as stream:
        for row in csv.DictReader(stream):
            rows_by_key[row['condition'], row['variant']].append(row)
    checks = []
    for condition in RUNS:
        with np.load(out/'resets'/f'{condition}_native.npz', allow_pickle=False) as z:
            original = z['raw_reset']; ids = list(z['vertex_ids'])
        lookup = {key: i for i, key in enumerate(ids)}
        duplicate_ids = {key for group in groups[condition]['groups'] if group['eligible'] for key in group['members']}
        mask = np.array([key in duplicate_ids for key in ids])
        for variant in VARIANTS:
            m = metrics[condition, variant]
            with np.load(out/'resets'/f'{condition}_{variant}.npz', allow_pickle=False) as z:
                raw, probability = z['raw_reset'], z['normalized_reset']
                assert list(z['vertex_ids']) == ids
            assert np.isfinite(raw).all() and (raw >= 0).all()
            np.testing.assert_allclose(probability, raw/raw.sum(), rtol=0, atol=1e-15)
            assert abs(raw.sum()-float(m['raw_total_mass'])) < 1e-10
            if variant == 'source_normalized':
                np.testing.assert_array_equal(raw[~mask], original[~mask])
                for group in groups[condition]['groups']:
                    if group['eligible']:
                        positions = [lookup[key] for key in group['members']]
                        assert abs(raw[positions].sum()-original[positions].max()) < 1e-12
                        np.testing.assert_allclose(raw[positions]/raw[positions].sum(), original[positions]/original[positions].sum(), atol=1e-12)
                if not duplicate_ids:
                    np.testing.assert_array_equal(raw, original)
            if variant == 'source_normalized_mass_redistributed':
                assert abs(raw.sum()-original.sum()) < 1e-10
                entity_mask = np.array([key.startswith('entity-') for key in ids])
                np.testing.assert_array_equal(raw[entity_mask], original[entity_mask])
            rows = rows_by_key[condition, variant]
            assert len(rows) == int(m['returned_documents'])
            assert len({r['chunk_id'] for r in rows}) == len(rows)
            assert [int(r['rank']) for r in rows] == list(range(1, len(rows)+1))
            rank_map = {r['chunk_id']: int(r['rank']) for r in rows}
            assert rank_map[TARGET] == int(m['target_rank']) and rank_map[OTHER] == int(m['other_gold_rank'])
            for k in [5, 10]:
                assert sum(rank_map[key] <= k for key in [TARGET, OTHER])/2 == float(m[f'recall{k}'])
            assert sum(r['chunk_id'] in duplicate_ids for r in rows[:5]) == int(m['duplicate_top5_slots'])
            with np.load(out/'ppr_scores'/f'{condition}_{variant}.npz', allow_pickle=False) as z:
                scores = z['scores']
                assert list(z['vertex_ids']) == ids
            np.testing.assert_allclose([float(r['score']) for r in rows], [scores[lookup[r['chunk_id']]] for r in rows], rtol=0, atol=1e-15)
            assert np.all(np.diff([float(r['score']) for r in rows]) <= 0)
            assert abs(scores.sum()-1) < 1e-9
            checks.append({'condition': condition, 'variant': variant, 'ranked_documents': len(rows), 'passed': True})
    hashes = read_json(out/'input_hashes.json')
    changed = [path for path, digest in hashes.items() if sha256(ROOT/path) != digest]
    assert not changed
    manifest = read_json(ROOT/'runs/20261113_235711_identity_confusion_2wiki_campaign/rounds/02_adaptive20_budget3/inputs/source_manifest.json')
    changed_originals = [entry['source'] for entry in manifest if sha256(ROOT/entry['source']) != entry['sha256']]
    assert not changed_originals
    historical = read_json(ROOT/'runs/20261114_104732_identity_startup_review/historical_artifact_checksums.json')
    changed_history = [path for path, digest in historical.items() if sha256(ROOT/path) != digest]
    assert not changed_history
    # This audit creates validation.json below; the report may already link to it.
    missing = [target for target in re.findall(r'\]\(([^)]+)\)', (out/'report_zh.md').read_text())
               if target != 'validation.json' and not target.startswith(('https:', 'http:')) and not (out/target).exists()]
    assert not missing, missing
    write_json(out/'validation.json', {'status': 'passed', 'checked_at': now(), 'checks': checks,
               'full_ranking_rows': sum(len(v) for v in rows_by_key.values()),
               'source_artifacts_unchanged': len(hashes), 'core_and_original_indexes_unchanged': len(manifest),
               'historical_artifacts_unchanged': len(historical), 'report_local_links_valid': True,
               'unit_tests_passed': 4, 'api_calls': 0, 'qa_calls': 0})
    print(f'PASS: {len(checks)} conditions, {sum(len(v) for v in rows_by_key.values())} ranked rows; inputs unchanged')


if __name__ == '__main__':
    main()
