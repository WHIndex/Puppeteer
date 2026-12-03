"""Read historical attempt ledgers without opening a model or retrieval client."""
import json
import sqlite3
import shutil
import tempfile
from pathlib import Path
from collections import defaultdict

from .fixed900_paper_metrics import ROOT, OUT, OLD, BASE, FIXED, sha, save, csvwrite


def main():
    sources = [
        ('baseline_generation', BASE / 'baseline900_generation.sqlite', True),
        ('baseline_reader_and_recognition', BASE / 'api_requests.sqlite', False),
        ('dccer_dense_reader', OLD / 'dense_e2e_reader/api_requests.sqlite', False),
        ('dccer_graph_reader', OLD / 'graph_e2e_reader/api_requests.sqlite', False),
        ('dccer_fixed_context_reader', FIXED / 'api_requests.sqlite', False),
    ]
    records = []; files = {}; snapshots = []
    for scope, path, generation in sources:
        if not path.exists():
            snapshots.append({'scope': scope, 'path': str(path), 'status': 'NOT_FOUND'})
            continue
        # SQLite may update WAL bookkeeping even for a read-only connection.
        # Run SQLite only on an isolated byte-for-byte snapshot.
        with tempfile.TemporaryDirectory(prefix='ledger_snapshot_',dir=OUT) as temp:
            before = {str(p): sha(p) for p in [path, path.with_name(path.name+'-wal')] if p.exists()}
            for p in before: shutil.copyfile(p,Path(temp)/Path(p).name)
            after = {str(p): sha(p) for p in [path, path.with_name(path.name+'-wal')] if p.exists()}
            if before != after: raise RuntimeError('Historical ledger changed during copy: ' + str(path))
            for p,h in before.items():
                if sha(Path(temp)/Path(p).name)!=h: raise RuntimeError('Ledger snapshot hash mismatch')
            db = sqlite3.connect('file:' + str(Path(temp)/path.name) + '?mode=ro', uri=True)
            db.row_factory = sqlite3.Row
            db.execute('BEGIN')
            dimensions = 't.method,t.dataset,t.stage' if generation else 't.kind'
            cols = ','.join('a.'+c for c in ['attempt_id','task_id','status','http_status','intent_at','finished_at','elapsed_seconds',
                    'model_actual','prompt_tokens','completion_tokens','provider_request_id','potential_duplicate_billing'])
            selected = [dict(r) for r in db.execute(f'SELECT {dimensions},{cols} FROM attempts a JOIN tasks t ON t.task_id=a.task_id ORDER BY a.attempt_id')]
            db.rollback(); db.close()
        files.update(after)
        for r in selected: records.append({'ledger_scope': scope, 'source_path': str(path), **r})
        snapshots.append({'scope': scope, 'path': str(path), 'status': 'STABLE_READ_ONLY_SNAPSHOT', 'attempt_rows': len(selected)})
    csvwrite('historical_api_attempt_ledger.csv', records)
    groups=defaultdict(list)
    for r in records:
        groups[r['ledger_scope'],r.get('method',''),r.get('dataset',''),r.get('stage',r.get('kind','')),r['model_actual'] or 'NOT_RETURNED'].append(r)
    result=[]
    for (scope,method,dataset,stage,model), group in sorted(groups.items()):
        start=[r['intent_at'] for r in group if r['intent_at']]
        end=[r['finished_at'] for r in group if r['finished_at']]
        result.append(dict(scope=scope,method=method,dataset=dataset,stage=stage,model_actual=model,attempts=len(group),
            unique_logical_tasks=len({r['task_id'] for r in group}),completed_attempts=sum(r['status']=='COMPLETED' for r in group),
            failed_permanent_attempts=sum(r['status']=='FAILED_PERMANENT' for r in group),
            retry_waiting_attempts=sum(r['status']=='RETRY_WAITING' for r in group),
            unknown_or_pending_attempts=sum(r['status'] in ['UNKNOWN','PENDING'] for r in group),
            attempts_without_reported_usage=sum(r['prompt_tokens'] is None or r['completion_tokens'] is None for r in group),
            reported_prompt_tokens=sum(r['prompt_tokens'] or 0 for r in group),
            reported_completion_tokens=sum(r['completion_tokens'] or 0 for r in group),
            sum_attempt_elapsed_seconds=sum(r['elapsed_seconds'] or 0 for r in group),
            first_intent=min(start) if start else None,last_finish=max(end) if end else None,
            potential_duplicate_billing_flags=sum(bool(r['potential_duplicate_billing']) for r in group),
            monetary_cost_usd=None,price_status='NO_VERIFIED_HISTORICAL_PROVIDER_RATE_OR_INVOICE',
            wall_runtime_status='SUM_OF_ATTEMPT_SECONDS_IS_NOT_PARALLEL_WALL_TIME;BOUNDS_INCLUDE_PAUSES',
            scope_complete_total_experiment_cost=False))
    csvwrite('historical_api_cost_by_stage.csv', result)
    save('historical_ledger_sources.json',files)
    summary=dict(status='PASS',read_only_ledgers=snapshots,attempts=len(records),
        reported_prompt_tokens=sum(r['prompt_tokens'] or 0 for r in records),
        reported_completion_tokens=sum(r['completion_tokens'] or 0 for r in records),
        attempts_without_reported_usage=sum(r['prompt_tokens'] is None or r['completion_tokens'] is None for r in records),
        historical_monetary_cost_usd=None,reason='Missing historical provider prices and uncertain charges; tokens are observed lower coverage, not a complete invoice.',
        scope='Five historical ledgers; generation plus Reader/Recognition. Not complete DCCER generation or all index extraction costs.',
        new_api_calls=0,new_api_cost_usd=0)
    save('historical_cost_summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__': main()
