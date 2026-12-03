"""Offline integrity checks. Never constructs an API client."""
import contextlib
import datetime
import fcntl
import json
import os
import sqlite3
from pathlib import Path
from common import read, write, sha, hash_text


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


@contextlib.contextmanager
def exclusive_run(run):
    with (run / '.pipeline.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Experiment is active; stop.sh must finish before mutation') from exc
        yield


def status_write(run, name, data):
    path = run / f'{name}_status.json'
    if path.exists():
        stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        write(run / 'stage_history' / f'{stamp}_{name}.json', read(path))
    write(path, {'at': now(), **data})


def input_hash(root):
    return hash_text(json.dumps(sorted((x.name, sha(x)) for x in root.glob('*.txt'))))


def verify_inputs(run):
    protocol = read(run / 'protocol.json')
    for name, digest in read(run / 'dataset_validation.json')['hashes'].items():
        if sha(run / 'frozen' / name) != digest:
            raise RuntimeError('Frozen dataset changed: ' + name)
    for cond, digest in protocol['corpus_input_hashes'].items():
        if input_hash(run / cond / 'input') != digest:
            raise RuntimeError('Frozen corpus changed: ' + cond)


def confined(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise RuntimeError('Manifest path escapes index root: ' + str(relative))
    return path


def validate_index(run, cond):
    root = run / cond
    path = run / f'{cond}_index_manifest.json'
    if not path.exists():
        raise RuntimeError(f'{cond}: no completed index manifest')
    manifest = read(path)
    expected = read(run / 'protocol.json')['corpus_input_hashes'][cond]
    if manifest.get('corpus_hash') != expected or input_hash(root / 'input') != expected:
        raise RuntimeError(f'{cond}: index/corpus hash mismatch')
    files = manifest.get('files', {})
    if not files or hash_text(json.dumps(files, sort_keys=True)) != manifest['index_hash']:
        raise RuntimeError(f'{cond}: invalid index manifest digest')
    for name, digest in files.items():
        p = confined(root, name)
        if not p.is_file() or sha(p) != digest:
            raise RuntimeError('Completed index asset changed: ' + name)
    artifacts = Path(manifest['artifacts']).resolve()
    if not artifacts.is_relative_to(root.resolve()):
        raise RuntimeError('Index artifacts outside condition root')
    for kind in ('documents', 'nodes', 'entities', 'relationships', 'community_reports', 'text_units'):
        rel = str((artifacts / f'create_final_{kind}.parquet').relative_to(root.resolve()))
        if rel not in files:
            raise RuntimeError('Required table not covered by manifest: ' + kind)
    if not any(n.startswith('output/lancedb/') for n in files):
        raise RuntimeError('Entity vectors absent from manifest')
    log = Path(manifest.get('engine_log', artifacts.parent / 'reports/indexing-engine.log'))
    if not log.is_file() or 'graph_extractor ERROR error extracting graph' in log.read_text(errors='replace'):
        raise RuntimeError('Missing engine log or skipped graph extractions')
    docmap = run / f'{cond}_native_document_map.jsonl'
    if not docmap.exists() or (manifest.get('document_map_sha256') and sha(docmap) != manifest['document_map_sha256']):
        raise RuntimeError('Native document map missing or changed')
    return manifest


def validate_qa_rows(run, cond, manifest):
    """Reconcile durable completed outputs, never retry interrupted/unknown calls."""
    conn = sqlite3.connect(run / 'tasks.sqlite')
    try:
        rows = conn.execute('SELECT qid,status,output_hash FROM tasks WHERE condition=?', (cond,)).fetchall()
        for qid, state, digest in rows:
            path = run / 'predictions' / cond / f'{qid}.json'
            output = read(path) if path.exists() else None
            if output and output.get('status') == 'COMPLETED':
                if output.get('index_hash') != manifest['index_hash']:
                    raise RuntimeError('Completed QA belongs to another index: ' + qid)
                if digest and state == 'COMPLETED' and sha(path) != digest:
                    raise RuntimeError('Completed QA output hash mismatch: ' + qid)
                conn.execute("UPDATE tasks SET status='COMPLETED',output_hash=?,index_hash=? WHERE condition=? AND qid=?", (sha(path), manifest['index_hash'], cond, qid))
            elif state == 'COMPLETED':
                raise RuntimeError('COMPLETED ledger row lacks completed output: ' + qid)
            elif state == 'RUNNING':
                conn.execute("UPDATE tasks SET status='INTERRUPTED_UNKNOWN' WHERE condition=? AND qid=?", (cond, qid))
        conn.commit()
        return dict(conn.execute('SELECT status,count(*) FROM tasks WHERE condition=? GROUP BY status', (cond,)))
    finally:
        conn.close()


def api_summary(run):
    conn = sqlite3.connect(f'file:{run / "tasks.sqlite"}?mode=ro', uri=True)
    conn.execute('BEGIN')
    rows = conn.execute('SELECT id,task,at,status,error,request_hash,total_tokens FROM api_calls').fetchall()
    conn.close()
    from collections import Counter, defaultdict
    outcomes = Counter()
    hashes = defaultdict(list)
    inflight = unknown = 0
    for uid, task, at, status, error, rh, tokens in rows:
        if status is not None:
            category = 'success' if 200 <= status < 300 else ('rate_limited' if status == 429 else ('server_error' if status >= 500 else 'http_error'))
        elif error:
            category = 'timeout' if 'Timeout' in error else ('connection_error' if 'Connect' in error else 'read_or_protocol_error')
        else:
            category = 'unresolved'
            trace = run / 'api_traces' / f'{uid}.request.json'
            meta = read(trace) if trace.exists() else {}
            pid = meta.get('pid')
            try:
                live = pid and Path(f'/proc/{pid}/stat').read_text().split()[21] == meta.get('proc_start')
            except OSError:
                live = False
            inflight += bool(live)
            unknown += not bool(live)
        outcomes[category] += 1
        hashes[(task.split(':')[0] if not task.startswith('index:') else task, rh)].append(status)
    repeated = sum(len(v) - 1 for v in hashes.values())
    duplicate_success = sum(max(0, sum(s == 200 for s in v) - 1) for v in hashes.values())
    return dict(at=now(), http_attempts=len(rows), outcomes=dict(outcomes),
                http_statuses=dict(Counter(str(x[3]) for x in rows)),
                reported_tokens=sum(x[6] or 0 for x in rows),
                identical_body_repeat_attempts=repeated,
                repeated_success_responses=duplicate_success,
                retry_count_exact=None, retry_note='Repeated bodies include retry and restart; historical logical-call IDs absent.',
                billed_amount=None, billing_note='Provider billing unavailable; failed or interrupted responses may have incurred cost.',
                inflight_http_verified=inflight, interrupted_or_unclassified_http=unknown)
