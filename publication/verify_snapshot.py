"""Verify source coverage and offline checks without executing experiment jobs."""
import ast
import csv
import json
import math
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import export_snapshot as ex


def main():
    metadata = ex.DEST / 'publication'
    with (metadata/'source_manifest.csv').open() as handle:
        rows = list(csv.DictReader(handle))
    by_path = {row['path']: row for row in rows}
    eligible, excluded = set(), Counter()
    for path in ex.enumerate_files():
        selected, reason = ex.classify(path)
        if selected:
            eligible.add(str(path.relative_to(ex.SOURCE)))
        else:
            excluded[reason] += 1
    missing = sorted(eligible - set(by_path))
    if missing:
        print(json.dumps({'missing_selected_files':missing[:30],'count':len(missing)}))
        raise SystemExit(1)
    packaging = []
    syntax_existing = []
    source_drift = []
    python_count = 0
    for name, row in by_path.items():
        source = ex.SOURCE / name
        target = ex.DEST / name
        original, published = source.read_bytes(), target.read_bytes()
        if ex.sha(original) != row['source_sha256']:
            source_drift.append(name)
        if ex.sha(published) != row['exported_sha256']:
            if name != '.gitignore':
                raise RuntimeError('UNEXPECTED_EXPORT_CHANGE:' + name)
            packaging.append({'path':name,'reason':'SOURCE_ONLY_IGNORE_RULES',
                              'previous_exported_sha256':row['exported_sha256'],
                              'exported_sha256':ex.sha(published)})
            row['exported_sha256'] = ex.sha(published)
            row['bytes'] = len(published)
            row['changed'] = True
        if target.suffix == '.py':
            python_count += 1
            errors = []
            for data in [original,published]:
                try:
                    ast.parse(data,filename=name)
                    errors.append(None)
                except (SyntaxError, ValueError) as exc:
                    errors.append((type(exc).__name__, getattr(exc,'lineno',None), getattr(exc,'msg',str(exc))))
            if errors[0] != errors[1]:
                raise RuntimeError('EXPORT_CHANGED_PYTHON_PARSE_RESULT:' + name)
            if errors[1]:
                syntax_existing.append({'path':name,'error_type':errors[1][0],'line':errors[1][1]})
    if source_drift:
        print(json.dumps({'source_changes_since_snapshot':source_drift[:30],'count':len(source_drift)}))
        raise SystemExit(1)
    secrets = ex.read_secret_values()
    credential_issues = []
    pattern = re.compile(r'''(?i)(?:api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|password|secret[_-]?key|bearer)[\w\s"']{0,16}[:=]\s*["']([^"'\r\n]{16,})["']''')
    for path in ex.DEST.rglob('*'):
        if not path.is_file() or '.git' in path.parts or '__pycache__' in path.parts:
            continue
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        relative = str(path.relative_to(ex.DEST))
        if any(value in text for value in secrets):
            credential_issues.append({'path':relative,'rule':'KNOWN_CREDENTIAL'})
        for name, token_pattern in ex.TOKEN_PATTERNS:
            if token_pattern.search(text):
                credential_issues.append({'path':relative,'rule':name})
        for match in pattern.finditer(text):
            value = match[1]
            if not re.fullmatch(r'[A-Za-z0-9_+/=.-]{16,}',value):
                continue
            if any(word in value.lower() for word in ['placeholder','example','your_','your-','redacted','dummy',
                                                      'test','sample','token','api_key','secret','password','config',
                                                      'localhost','key_name','access_key','aws_access','replace_with']):
                continue
            if not any(c.islower() for c in value) or not any(c.isdigit() for c in value):
                continue
            counts = Counter(value)
            entropy = -sum(n/len(value)*math.log2(n/len(value)) for n in counts.values())
            if entropy >= 3.5:
                credential_issues.append({'path':relative,'rule':'CREDENTIAL_ASSIGNMENT_REQUIRES_REVIEW',
                                          'line':text.count('\n',0,match.start())+1})
    if credential_issues:
        print(json.dumps({'credential_issues':credential_issues},ensure_ascii=False))
        raise SystemExit(1)
    suites = [
        ('validation_infrastructure',[sys.executable,'-m','unittest',
         'experiments.dccer_validation_integrity.test_contracts',
         'experiments.dccer_validation_integrity.test_journal',
         'experiments.dccer_validation_integrity.test_run',
         'experiments.dccer_validation_integrity.test_observations']),
        ('paper_table_regressions',[sys.executable,'runs/dccer_main_experiment_finalization/test_finalization.py']),
    ]
    checks = []
    for name, command in suites:
        result = subprocess.run(command,cwd=ex.DEST,capture_output=True,text=True,timeout=60)
        log = result.stdout + result.stderr
        (metadata/(name+'.txt')).write_text(log)
        counts = re.findall(r'Ran (\d+) tests?',log)
        checks.append({'suite':name,'returncode':result.returncode,'tests':int(counts[0]) if len(counts)==1 else None})
        if result.returncode:
            print(log)
            raise SystemExit(1)
    with (metadata/'source_manifest.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (metadata/'packaging_changes.json').write_text(json.dumps(packaging,ensure_ascii=False,indent=2)+'\n')
    export_report = json.loads((metadata/'export_report.json').read_text())
    export_report.update(source_files=len(rows), source_bytes=sum(int(row['bytes']) for row in rows),
                         by_top_directory=dict(Counter(Path(row['path']).parts[0] for row in rows)),
                         by_category=dict(Counter(row['category'] for row in rows)), excluded_counts=dict(excluded),
                         full_execution_receipts_included=False, paper_summary_artifacts_included=True)
    export_report.pop('execution_history_included', None)
    (metadata/'export_report.json').write_text(json.dumps(export_report,ensure_ascii=False,indent=2)+'\n')
    report = dict(status='PASS',selected_source_files=len(rows),eligible_source_files=len(eligible),
                  missing_eligible_files=0,source_drift_files=0,credential_scan_findings=0,
                  python_files_checked=python_count,new_python_parse_errors=0,
                  preexisting_python_parse_errors=syntax_existing,offline_tests=checks,
                  model_calls=0,gpu_allocations=0,full_experiment_rerun=False)
    (metadata/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
