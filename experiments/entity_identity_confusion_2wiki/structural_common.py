"""Shared helpers for the bounded, append-only structural campaign."""
import hashlib
import json
import os
import re
from pathlib import Path
from common import ROOT, HERE, ENV, MODEL_DIR, now, stamp, read_json, write_json, read_jsonl, write_jsonl, sha256, doc_text, chunk_id, checked_run

PREVIOUS = ROOT / 'runs/20261113_235711_identity_confusion_2wiki_campaign'
ANCHORS = ('037da85d08c611ebbd90ac1f6bf848b6', 'a139d5b8096811ebbdafac1f6bf848b6')


def normalize(text):
    return re.sub('[^A-Za-z0-9 ]', ' ', str(text).lower()).strip()


def entity_key(text):
    return 'entity-' + hashlib.md5(normalize(text).encode()).hexdigest()


def credentials():
    """Read only the two explicitly authorized credentials; never log values."""
    state = ENV / 'conda-meta/state'
    saved = read_json(state).get('env_vars', {}) if state.exists() else {}
    return {name: os.environ.get(name) or saved.get(name, '')
            for name in ('OPENAI_API_KEY', 'OPENAI_BASE_URL')}


def json_append(path, value):
    with Path(path).open('a') as out:
        out.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n')
        out.flush()


def verify_inputs(run):
    failures = []
    for item in read_json(run / 'inputs/protected.json'):
        for name in ('source', 'snapshot'):
            path = Path(item[name])
            if sha256(path) != item['sha256']:
                failures.append(str(path))
    if failures:
        raise RuntimeError('Protected input changed: ' + ', '.join(failures))


def job_path(run, job_id):
    if not re.fullmatch(r'[a-zA-Z0-9_]+', job_id):
        raise ValueError('Invalid job ID')
    return checked_run(run) / 'jobs' / job_id


def complete(run, job_id):
    path = job_path(run, job_id) / 'status.json'
    return path.exists() and read_json(path).get('status') == 'completed'


def read_records(run, job_id):
    path = job_path(run, job_id) / 'retrieval.jsonl'
    return read_jsonl(path) if path.exists() else []
