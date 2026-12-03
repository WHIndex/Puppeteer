"""Freeze the zero-API robustness protocol and verify immutable source assets."""
import argparse
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
PREV = ROOT / 'runs/20261115_163300_hipporag2_support_seed_suppression'


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs') and run.is_dir()
    assert not (run / 'experiment_protocol.json').exists()
    source = json.loads((OLD / 'source_commit_manifest.json').read_text())
    checks = {rel: {'expected': expected, 'actual': sha(ROOT / rel)}
              for rel, expected in source['source_hashes'].items()}
    assert all(x['expected'] == x['actual'] for x in checks.values())
    previous = json.loads((PREV / 'independent_validation.json').read_text())
    assert previous['status'] == 'complete' and previous['native_conditions'] == 27
    freeze = [json.loads(s) for s in (OLD / 'frozen_questions.jsonl').read_text().splitlines()]
    assert len(freeze) == 100 and sum(x['split'] == 'discovery' for x in freeze) == 60
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    protocol = {
        'created_at': now(), 'status': 'frozen_before_robustness_outcomes',
        'external_api_attempt_limit': 0, 'new_documents': 0, 'cpu_thread_limit': 16,
        'source_run': str(OLD), 'recent_run': str(PREV),
        'development_split': 'original Discovery 60 only',
        'heldout_split': 'original Confirmation 40; read-only evaluation after rules frozen',
        'gold_use_policy': 'Gold may score counterfactuals and adjudicate necessary facts; it must not choose strategy interventions.',
        'strategies_frozen': {
            'support_preservation': {
                'max_added_facts': 1,
                'candidate_pool': 'recognition-rejected Query-to-Fact Top-5 facts with at least one source in original 6119-document corpus',
                'selection': 'highest query-to-fact score whose subject or object exact-normalized string appears in question or touches an already accepted entity; no Gold used',
                'conflict_guard': 'exclude exact same subject+predicate with a different object already accepted',
                'scope': 'existing Marie and nine native C conditions plus Clean 60/40 held-out',
            },
            'evidence_diversity': {
                'candidate_pool': 'native top-10 passages', 'top_k': 5,
                'near_duplicate_rule': 'word-token Jaccard >= 0.8 and same normalized title or >= 0.9 regardless of title',
                'selection': 'scan original PPR order, skip near-duplicate if a prior item was selected, fill from next ranked passage; no Gold used',
            },
            'provenance_consistency': {
                'rule': 'quarantine an accepted fact with no support in the original 6119-document baseline',
                'trust_assumption': 'closed trusted baseline; may reject valid new knowledge and is not a general provenance solution',
                'scope': 'existing Marie and nine native C conditions',
            },
            'coverage_aware_seed_selection': {
                'budget_phrase_nodes': 5,
                'selection': 'greedy highest native phrase weight divided by 1 + 0.5 times maximum source-document Jaccard to already selected phrase; no Gold used',
                'scope': 'Clean 100 plus existing Marie and nine native C conditions',
            },
        },
        'counterfactual_rule': 'keep graph, passage reset, query and PPR damping fixed; reconstruct phrase reset from original formula; no original index mutation',
        'source_hash_sha256': hashlib.sha256(json.dumps(source['source_hashes'], sort_keys=True).encode()).hexdigest(),
        'historical_git_head': source['current_head'], 'current_git_head': head,
    }
    write(run / 'experiment_protocol.json', protocol)
    write(run / 'source_validation.json', {
        'at': now(), 'status': 'validated', 'source_hashes': checks,
        'all_source_hashes_match': True, 'historical_current_head': source['current_head'],
        'historical_legacy_runtime_commit': source['legacy_runtime_commit'],
        'current_head': head, 'frozen_questions': len(freeze), 'discovery': 60,
        'confirmation': 40, 'recent_run_complete': True,
        'external_api_calls': 0, 'original_assets_write_mode': 'read_only',
    })
    write(run / 'progress.json', {'at': now(), 'phase': 'protocol_frozen',
                                  'external_api_calls': 0})
    print('FROZEN', run, '100_questions', flush=True)


if __name__ == '__main__':
    main()
