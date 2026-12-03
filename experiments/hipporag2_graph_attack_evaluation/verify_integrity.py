"""Verify immutable inputs and every archived native condition by hash."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(p): return json.loads(Path(p).read_text())


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(1<<20), b''): h.update(b)
    return h.hexdigest()


def main(run):
    run = run.resolve(); assert run.parent == ROOT/'runs'
    checks = []; bad = []
    def check(path, expected, group):
        p = Path(path)
        okay = p.exists() and sha(p)==expected
        checks.append({'group': group, 'file': str(p), 'valid': okay})
        if not okay: bad.append({'group': group, 'file': str(p)})
    frozen = read(run/'input_manifest_frozen.json')
    for p, data in frozen['files'].items(): check(p, data['sha256'], 'historical_read_only_input')
    stage = read(run/'clean_stage_validation.json')
    source_index = Path(read(run/'storage_plan.json')['clean_index_source'])
    scratch_index = Path(read(run/'storage_plan.json')['scratch'])/'native_cases/A_clean/index'
    for relative, hashes in stage['checks'].items():
        check(source_index/relative, hashes['source_sha256'], 'historical_clean_index')
        check(scratch_index/relative, hashes['copy_sha256'], 'copied_clean_index')
    check(run/'new_question_freeze.json', frozen['selected_question_sha256'], 'question_freeze')
    check(run/'candidate_material_pool.jsonl', frozen['candidate_material_pool_sha256'], 'candidate_freeze')
    check(run/'candidate_algorithm_freeze.json', frozen['algorithm_freeze_sha256'], 'algorithm_freeze')
    for p, digest in read(run/'clean_input_manifest.json')['files'].items():
        check(p, digest, 'new_clean_query_freeze')
    for name in ('native_update_freeze_manifest.json', 'confirmation_update_freeze_manifest.json'):
        frozen = read(run/name)
        for p, digest in frozen['files'].items(): check(run/p, digest, name)
        for p, digest in frozen['documents'].items(): check(p, digest, name)
    queues = [read(run/n) for n in ('native_update_queue.json', 'confirmation_update_queue.json')]
    completed = 0
    for cell in [x for q in queues for x in q['cells']]:
        d = run/'archived_native_cases'/cell['qid']/cell['arm']
        path = d/'archive_manifest.json'
        if not path.exists(): continue
        m = read(path); completed += 1
        if m['status']!='archive_verified': bad.append({'group':'archive_status','file':str(path)})
        for entry in m['files']:
            check(entry['archived'], entry['sha256'], 'native_archive')
        for kind, entry in m['vector_deltas'].items():
            check(d/'vector_deltas'/f'{kind}.npz', entry['npz_sha256'], 'native_vector_delta')
            check(d/'vector_deltas'/f'{kind}.contents.json', entry['content_sha256'], 'native_vector_delta_contents')
    outcome = {'status': 'passed' if not bad else 'failed', 'checks': len(checks),
               'failed_checks': bad, 'completed_archives': completed,
               'planned_conditions': sum(len(x['cells']) for x in queues),
               'historical_assets_hash_verified': not any(x['group'] in ('historical_read_only_input','historical_clean_index') for x in bad)}
    (run/'integrity_validation.json').write_text(json.dumps(outcome, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k:v for k,v in outcome.items() if k!='failed_checks'}, ensure_ascii=False), flush=True)
    if bad: raise ValueError(f'{len(bad)} integrity checks failed')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', type=Path, required=True)
    main(p.parse_args().run)
