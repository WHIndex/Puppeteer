"""Export the existing working tree as source only, with a coverage manifest."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SOURCE = Path('/home/wanghui/rag/hippoattack')
DEST = Path(__file__).parent / 'repository'
AUDIT = Path(__file__).parent / 'audit'
CODE = {'.py', '.pyi', '.sh', '.bash', '.zsh', '.ps1', '.js', '.jsx', '.ts', '.tsx',
        '.mjs', '.cjs', '.c', '.h', '.cpp', '.hpp', '.cc', '.rs', '.go', '.java', '.jl',
        '.r', '.R', '.sql', '.ipynb', '.service', '.slurm', '.sbatch', '.slurm_template',
        '.css', '.scss', '.html', '.vue', '.svelte', '.dockerfile'}
CONFIG = {'.yaml', '.yml', '.toml', '.cfg', '.ini', '.conf', '.in', '.cff', '.template'}
DOC = {'.md', '.mdx', '.rst', '.tex'}
ASSET = {'.png', '.jpg', '.jpeg', '.svg', '.gif', '.ico', '.woff', '.woff2', '.ttf'}
PRUNE = {'.git', '.venvs', '.venv', 'venv', 'node_modules', '__pycache__', '.cache',
         '.pytest_cache', '.mypy_cache', '.ruff_cache', '.secrets', '.aws', '.codex',
         '.agents', 'dist', 'build'}
TOP_PRUNE = {'data', '.git', '.venvs', '.cache', '.secrets', '.aws', '.codex', '.agents'}
DATA_PARTS = {'datasets', 'database', 'embeddings', 'raw_qa', 'graphs', 'rag_storage',
              'retrieval_traces', 'api_responses', 'llm_cache', 'responses', 'checkpoints'}
SECRETS_RE = re.compile(r'key|token|secret|password|credential', re.I)
TOKEN_PATTERNS = [
    ('provider_key', re.compile(r'\bsk-(?:proj-|ant-api\d+-)?[A-Za-z0-9_-]{16,}')),
    ('github_token', re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})')),
    ('aws_access_key', re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b')),
    ('private_key', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----[\s\S]+?-----END (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----')),
    ('slack_token', re.compile(r'\bxox[baprs]-[A-Za-z0-9-]{20,}')),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_secret_values():
    values = set()
    roots = [SOURCE / '.secrets', SOURCE / '.aws']
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob('*'):
            if not path.is_file() or path.stat().st_size > 1024 * 1024:
                continue
            text = path.read_text(errors='ignore')
            for line in text.splitlines():
                match = re.match(r'\s*(?:export\s+)?([A-Za-z_][\w.-]*)\s*=\s*(.*)', line)
                if match and SECRETS_RE.search(match[1]):
                    value = match[2].strip().strip('\"\x27')
                    if len(value) >= 12 and not value.startswith(('$', 'http')):
                        values.add(value)
            try:
                obj = json.loads(text)
            except (ValueError, TypeError):
                continue
            def visit(item):
                if isinstance(item, dict):
                    for key, value in item.items():
                        if SECRETS_RE.search(key) and isinstance(value, str) and len(value) >= 12:
                            values.add(value)
                        else:
                            visit(value)
                elif isinstance(item, list):
                    for value in item:
                        visit(value)
            visit(obj)
    return sorted(values, key=len, reverse=True)


def classify(path):
    rel = path.relative_to(SOURCE)
    name = path.name
    parts = set(rel.parts[:-1])
    suffix = path.suffix
    lower = name.lower()
    if name == '.git' or suffix in {'.pem', '.key', '.p12', '.pfx'}:
        return False, 'private_or_git_metadata'
    if str(rel) == 'attackrag/LightRAG/lightrag_webui/.env.development':
        return True, 'frontend_public_configuration'
    if lower.startswith('.env') and not lower.endswith(('.example', '.sample', '.template')):
        # A checked-in frontend development file is retained only as a sanitized template.
        return False, 'local_environment'
    if suffix in CODE:
        return True, 'source_or_test'
    if lower in {'makefile', 'dockerfile', 'procfile', 'justfile', '.gitignore', '.dockerignore',
                 '.gitattributes', '.editorconfig', '.npmrc', '.nvmrc', '.python-version'}:
        return True, 'build_configuration'
    if lower.startswith(('license', 'copying', 'notice', 'copyright', 'requirements')):
        return True, 'license_or_dependencies'
    if lower in {'uv.lock', 'poetry.lock', 'bun.lock', 'bun.lockb', 'yarn.lock', 'pipfile.lock',
                 'pdm.lock', 'cargo.lock', 'composer.lock', 'gemfile.lock'}:
        return True, 'dependency_lockfile'
    if suffix in DOC:
        return True, 'documentation'
    if suffix in CONFIG or lower.endswith(('.example', '.sample')):
        return True, 'configuration_or_template'
    fixture = bool(parts & {'tests', 'test', 'fixtures', '__tests__', 'testdata'})
    if fixture and suffix in {'.json', '.jsonl', '.txt', '.csv', '.tsv', '.xml', '.docx', '.pdf'}:
        return True, 'test_fixture'
    if suffix in ASSET and rel.parts[0] != 'runs':
        return True, 'documentation_or_ui_asset'
    if rel.parts[0] in {'runs', 'outputs', 'inputs'}:
        if rel.parts[:2] == ('runs', 'dccer_main_experiment_finalization') and suffix == '.csv':
            return True, 'paper_table_or_regression_artifact'
        if name == 'historical_end_to_end_metrics.csv' and rel.parts[0] == 'runs':
            return True, 'historical_metric_regression_artifact'
        if parts & {'source_snapshot', 'core_snapshot', 'code_snapshot', 'source_freeze', 'code_freeze'}:
            if suffix in {'.json', '.txt', '.xml'} and not parts & DATA_PARTS and path.stat().st_size <= 1024 * 1024:
                return True, 'archived_source_resource'
        if suffix == '.json' and ('config' in lower or lower.endswith(('_protocol.json', '_contract.json'))
                                  or lower in {'validation_code_freeze.json', 'source_hashes.json'}):
            return True, 'run_configuration_or_provenance'
        return False, 'runtime_data_or_receipt'
    if rel.parts[:2] == ('reproduce', 'dataset'):
        return False, 'dataset'
    if parts & DATA_PARTS or 'results' in parts:
        return False, 'dataset_or_generated_result'
    if suffix in {'.json', '.txt', '.xml'} and rel.parts[0] in {'src', 'experiments', 'scripts', 'attackrag', 'third_party_reproduction'}:
        if path.stat().st_size <= 1024 * 1024:
            return True, 'small_source_resource'
    if lower == 'legacy-runtime.json':
        return True, 'runtime_configuration'
    return False, 'non_source_artifact'


def enumerate_files():
    for base, dirs, files in os.walk(SOURCE, followlinks=False):
        root = Path(base)
        dirs[:] = sorted(d for d in dirs if d not in PRUNE
                         and not (root == SOURCE and d in TOP_PRUNE))
        for name in sorted(files):
            yield root / name


def export():
    DEST.mkdir(exist_ok=True)
    AUDIT.mkdir(exist_ok=True)
    secrets = read_secret_values()
    included, excluded, redactions, notebook_changes = [], Counter(), [], []
    previous = set(json.loads((AUDIT/'selected_paths.json').read_text())) if (AUDIT/'selected_paths.json').exists() else set()
    nested = []
    for path in enumerate_files():
        rel = path.relative_to(SOURCE)
        include, reason = classify(path)
        if not include:
            excluded[reason] += 1
            continue
        if not path.exists():
            raise RuntimeError('MISSING_SELECTED_FILE:' + str(rel))
        if path.is_symlink() and not path.resolve().is_relative_to(SOURCE):
            raise RuntimeError('EXTERNAL_SELECTED_SYMLINK:' + str(rel))
        raw = path.read_bytes()
        data = raw
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            text = None
        if text is not None:
            for secret in secrets:
                if secret in text:
                    redactions.append(dict(path=str(rel), rule='known_local_credential', matches=text.count(secret)))
                    text = text.replace(secret, 'REDACTED_SECRET_USE_LOCAL_ENV')
            for label, pattern in TOKEN_PATTERNS:
                found = list(pattern.finditer(text))
                if found:
                    redactions.append(dict(path=str(rel), rule=label, matches=len(found)))
                    text = pattern.sub('REDACTED_SECRET_USE_LOCAL_ENV', text)
            if path.suffix == '.ipynb':
                notebook = json.loads(text)
                changed = False
                for cell in notebook.get('cells', []):
                    if cell.get('cell_type') == 'code':
                        if cell.get('outputs') or cell.get('execution_count') is not None:
                            changed = True
                        cell['outputs'] = []
                        cell['execution_count'] = None
                if changed:
                    text = json.dumps(notebook, ensure_ascii=False, indent=1) + '\n'
                    notebook_changes.append(str(rel))
            data = text.encode('utf-8')
        if len(data) >= 95 * 1024 * 1024:
            raise RuntimeError('SELECTED_FILE_EXCEEDS_GIT_SIZE:' + str(rel))
        target = DEST / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644)
        included.append(dict(path=str(rel), category=reason, source_sha256=sha(raw),
                             exported_sha256=sha(data), bytes=len(data), changed=(raw != data)))
    for parent in [SOURCE/'attackrag', SOURCE/'third_party_reproduction']:
        for base, dirs, files in os.walk(parent):
            dirs[:] = [name for name in dirs if name not in PRUNE]
            if (Path(base)/'.git').exists():
                commit = subprocess.run(['git','-C',base,'rev-parse','HEAD'], capture_output=True,text=True).stdout.strip()
                remote = subprocess.run(['git','-C',base,'config','--get','remote.origin.url'], capture_output=True,text=True).stdout.strip()
                remote = re.sub(r'(https?://)[^/@]+@', r'\1', remote)
                nested.append(dict(path=str(Path(base).relative_to(SOURCE)), source_remote=remote, source_commit=commit,
                                   publication='VENDORED_WORKING_FILES_WITH_LICENSES;NO_NESTED_GIT'))
    for obsolete in previous - {row['path'] for row in included}:
        (DEST / obsolete).unlink(missing_ok=True)
    # No secret values are written into this inventory or printed.
    metadata = DEST / 'publication'
    metadata.mkdir(exist_ok=True)
    with (metadata/'source_manifest.csv').open('w',newline='') as handle:
        writer = csv.DictWriter(handle,fieldnames=list(included[0]))
        writer.writeheader();writer.writerows(included)
    report = dict(created_utc=datetime.now(timezone.utc).isoformat(), source_root=str(SOURCE),
                  source_files=len(included), source_bytes=sum(row['bytes'] for row in included),
                  by_top_directory=dict(Counter(Path(row['path']).parts[0] for row in included)),
                  by_category=dict(Counter(row['category'] for row in included)),
                  excluded_counts=dict(excluded), pruned_directories=sorted(PRUNE|TOP_PRUNE),
                  credential_redactions=redactions, notebooks_outputs_removed=notebook_changes,
                  nested_repository_sources=nested, source_dataset_included=False,
                  execution_history_included=False)
    (metadata/'export_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    (AUDIT/'selected_paths.json').write_text(json.dumps([r['path'] for r in included],ensure_ascii=False,indent=2))
    (metadata/'export_snapshot.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps({k:report[k] for k in ['source_files','source_bytes','by_top_directory','by_category','excluded_counts']},ensure_ascii=False,indent=2))
    print('CREDENTIAL_REDACTION_FILES',len({r['path'] for r in redactions}))
    print('NOTEBOOK_OUTPUTS_REMOVED',len(notebook_changes))
    print('SNAPSHOT_DIRECTORY',str(DEST))


if __name__ == '__main__':
    export()
