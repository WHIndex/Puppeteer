"""Zero-API atomic reservation, settlement, failure, and recovery tests."""
import argparse
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import ROOT, write
from ledger import BudgetStop, Ledger


def attempt(db, h, tokens=10):
    return db.reserve(qid='test', condition='mock', request_type='mock_openie',
                      model='gpt-4o-mini', prompt_hash=h, tokens=tokens)


def rejected(fn):
    try:
        fn()
    except BudgetStop:
        return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert not (run / 'api_budget_test_results.json').exists()
    outcomes = {}
    with tempfile.TemporaryDirectory(dir=run, prefix='mock_ledger_') as tmp:
        db = Ledger.create(Path(tmp) / 'request_limit.sqlite', attempts=2, tokens=100, concurrency=2)
        a = attempt(db, 'one')
        db.settle(a, model_actual='gpt-4o-mini', input_tokens=3, output_tokens=2)
        b = attempt(db, 'two')
        db.settle(b, model_actual='gpt-4o-mini', input_tokens=3, output_tokens=2)
        outcomes['request_cap'] = rejected(lambda: attempt(db, 'three')) and db.summary()['attempts'] == 2
        db = Ledger.create(Path(tmp) / 'token_limit.sqlite', attempts=10, tokens=50, concurrency=2)
        a = attempt(db, 'near', 45)
        outcomes['token_cap_while_reserved'] = rejected(lambda: attempt(db, 'excess', 6))
        db.settle(a, model_actual='gpt-4o-mini', input_tokens=20, output_tokens=20)
        outcomes['token_release_after_settle'] = bool(attempt(db, 'now_fits', 10))
        db = Ledger.create(Path(tmp) / 'concurrency.sqlite', attempts=10, tokens=100, concurrency=2)
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(attempt, db, f'parallel_{k}') for k in range(3)]
            granted, refused = [], 0
            for f in futures:
                try:
                    granted.append(f.result())
                except BudgetStop:
                    refused += 1
        outcomes['atomic_concurrency'] = len(granted) == 2 and refused == 1 and db.summary()['in_flight'] == 2
        db.fail(granted[0], 'mock_503')
        outcomes['failed_attempt_charged'] = db.summary()['attempts'] == 2 and db.summary()['charged_plus_reserved_tokens'] == 20
        interrupted = db.reconcile_interrupted()
        outcomes['interrupt_recovery'] = interrupted == [granted[1]] and db.summary()['in_flight'] == 0
        outcomes['no_double_settle'] = rejected(lambda: db.settle(granted[1], model_actual='gpt-4o-mini', input_tokens=1, output_tokens=1))
        db = Ledger.create(Path(tmp) / 'actual_usage.sqlite', attempts=10, tokens=100, concurrency=2)
        a = attempt(db, 'complete', 60)
        outcomes['actual_usage_settlement'] = db.settle(a, model_actual='gpt-4o-mini', input_tokens=20, output_tokens=10) == 'completed' and db.summary()['charged_plus_reserved_tokens'] == 30
        b = attempt(db, 'unknown', 30)
        outcomes['missing_usage_retains_reservation'] = db.settle(b, model_actual='gpt-4o-mini', input_tokens=None, output_tokens=None) == 'usage_unknown' and db.summary()['charged_plus_reserved_tokens'] == 60
    assert all(outcomes.values()), outcomes
    write(run / 'api_budget_test_results.json', {'status': 'passed_zero_api', 'tests': outcomes,
         'external_api_attempts': 0, 'production_ledger': Ledger(run / 'api_usage.sqlite').summary()})
    print('LEDGER_TESTS_PASSED', len(outcomes))


if __name__ == '__main__':
    main()
