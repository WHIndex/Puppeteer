"""Experiment-only utilities; no imports or writes into the running baseline."""
import hashlib
import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENV = Path('/home/anaconda/envs/hippoattack')
MODEL = 'gpt-4o-mini'
MODEL_DIR = 'gpt-4o-mini_nvidia_NV-Embed-v2'
GROUPS = ('A_clean', 'B_random', 'C_different_name', 'D_identity')


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')


def stamp():
    return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    temporary.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text())


def write_jsonl(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False, allow_nan=False) + '\n' for r in records))


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def sha256(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(8 * 1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def doc_text(doc):
    return doc['title'] + '\n' + doc['text']


def chunk_id(text):
    return 'chunk-' + hashlib.md5(text.encode()).hexdigest()


def checked_run(path):
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT / 'runs'):
        raise ValueError('All experiment writes must stay inside this project runs/')
    return path


def verify_manifest(run):
    errors = []
    for item in read_json(run / 'inputs/source_manifest.json'):
        if sha256(ROOT / item['source']) != item['sha256']:
            errors.append(item['source'])
        if sha256(run / item['snapshot']) != item['sha256']:
            errors.append(item['snapshot'])
    if errors:
        raise RuntimeError('Protected input checksum mismatch: ' + ', '.join(errors))
    return True
