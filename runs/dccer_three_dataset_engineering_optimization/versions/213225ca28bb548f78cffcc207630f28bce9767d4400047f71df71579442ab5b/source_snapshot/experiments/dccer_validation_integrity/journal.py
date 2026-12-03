"""Finite local validation jobs with atomic checkpointing; no API executor.

A failed task is not automatically retried. An interrupted task may run once
more, subject to a persisted limit. Success requires output hash verification.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import tempfile
from pathlib import Path


def sha_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def fingerprint_files(paths, expected=None):
    """Fingerprint actual bytes, including raw inputs referenced by manifests."""
    expected=expected or {}
    fingerprints={str(Path(p).resolve()):sha_file(p) for p in paths}
    for path,digest in expected.items():
        if fingerprints.get(str(Path(path).resolve()))!=digest:
            raise RuntimeError('SOURCE_HASH_CHANGED:'+str(path))
    binding=hashlib.sha256(json.dumps(fingerprints,sort_keys=True).encode()).hexdigest()
    return binding,fingerprints


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name+'.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(value, f, ensure_ascii=False, sort_keys=True, indent=2)
            f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class AuditJournal:
    def __init__(self, directory, code_and_input_hash, max_attempts=2):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / 'checkpoint.json'
        self.binding = code_and_input_hash
        self.max_attempts = max_attempts
        if type(max_attempts) is not int or max_attempts not in (1, 2):
            raise ValueError('bounded local attempts must be 1 or 2')

    @contextlib.contextmanager
    def locked(self):
        with (self.directory/'controller.lock').open('a') as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def load(self):
        if self.path.exists():
            state = json.loads(self.path.read_text())
            if state['binding'] != self.binding:
                raise RuntimeError('SOURCE_OR_CONFIG_CHANGED_RESUME_REFUSED')
            return state
        return {'version': 1, 'binding': self.binding, 'scope': 'VALIDATION_ONLY', 'tasks': {}}

    def run(self, task_id, operation):
        with self.locked():
            state = self.load()
            task = state['tasks'].get(task_id, {})
            if task.get('status') == 'COMPLETED':
                if not task.get('output_hashes'):
                    raise RuntimeError('COMPLETED_TASK_WITHOUT_ARTIFACTS')
                for name, expected in task['output_hashes'].items():
                    p = (self.directory / name).resolve()
                    if not p.is_relative_to(self.directory) or p==self.path:
                        raise RuntimeError('OUTPUT_OUTSIDE_AUDIT_DIRECTORY')
                    if not p.is_file() or sha_file(p) != expected:
                        raise RuntimeError('COMPLETED_ARTIFACT_MISSING_OR_CHANGED')
                return {'status': 'REUSED_COMMITTED', 'attempts': task['attempts']}
            if task.get('status') == 'FAILED':
                raise RuntimeError('FAILED_TASK_NO_AUTOMATIC_RETRY')
            attempts = task.get('attempts', 0)
            if attempts >= self.max_attempts:
                raise RuntimeError('ATTEMPT_LIMIT_REACHED')
            state['tasks'][task_id] = {'status': 'RUNNING', 'attempts': attempts+1}
            atomic_json(self.path, state)
            try:
                outputs = operation()
                hashes = {}
                for path in outputs:
                    p = Path(path).resolve()
                    if not p.is_relative_to(self.directory) or p == self.path:
                        raise RuntimeError('OUTPUT_OUTSIDE_AUDIT_DIRECTORY')
                    hashes[str(p.relative_to(self.directory))] = sha_file(p)
                if not hashes:
                    raise RuntimeError('NO_REVIEWABLE_OUTPUT')
                state['tasks'][task_id].update(status='COMPLETED', output_hashes=hashes)
                atomic_json(self.path, state)
                return {'status': 'EXECUTED', 'attempts': attempts+1}
            except Exception as exc:
                state['tasks'][task_id].update(status='FAILED', error_type=type(exc).__name__, error=str(exc))
                atomic_json(self.path, state)
                raise


def verified_edit(paths, edit, regression):
    """Apply an explicit local edit and restore exact bytes on failed regression.

    No automatic candidate generation, subprocess dispatch or optimization loop.
    Callers must supply a predetermined edit and isolated regression callback.
    """
    before = {Path(p): Path(p).read_bytes() if Path(p).exists() else None for p in paths}
    try:
        edit()
        if regression() is not True:
            raise RuntimeError('REGRESSION_FAILED')
    except BaseException:
        for path, value in before.items():
            if value is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(value)
        raise
