"""Read-only verification of existing research outputs; write report artifacts here only."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from markdown_it import MarkdownIt

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent.parent
RUNS = ROOT / "runs"
checks = []


def check(name, ok, details=None):
    checks.append({"name": name, "passed": bool(ok), "details": details})
    if not ok:
        raise AssertionError(f"{name}: {details}")


def csv_rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def one(rows, **filters):
    values = [r for r in rows if all(r[k] == v for k, v in filters.items())]
    check("unique_metric:" + str(filters), len(values) == 1, len(values))
    return values[0]


report = OUT / "report_zh.md"
text = report.read_text()
references = dict(re.findall(r"^\[([^\]]+)\]:\s+(/\S+)\s*$", text, re.M))
used = set(re.findall(r"\[[^\]\n]+\]\[([^\]\n]+)\]", text))
check("all_reference_labels_defined", used <= references.keys(), sorted(used - references.keys()))
check("all_links_exist", all(Path(p).is_file() for p in references.values()))

v9 = RUNS / "20261118_112800_hipporag2_independent_integrity_v9"
v13 = RUNS / "20261118_194656_hipporag2_integrity_benchmark_v13"
v14 = RUNS / "20261118_212014_hipporag2_conflict_guard_v14"
v16 = RUNS / "20261118_221408_hipporag2_sentence_evidence_v16"
additional = [v13 / "independent_components.json", v13 / "controlled_materials_manifest.jsonl",
              v16 / "metric_summary.csv", v16 / "validation.json", v16 / "final_decision.json"]
sources = sorted({Path(p) for p in references.values()} | set(additional))
before = {str(p): sha(p) for p in sources}

q = jsonl(v13 / "frozen_independent_native_queue.jsonl")
materials = jsonl(v13 / "controlled_materials_manifest.jsonl")
components = json.loads((v13 / "independent_components.json").read_text())
queue_summary = {
    "instances": len(q), "unique_questions": len({r['qid'] for r in q}),
    "source_components": len({r['component'] for r in q}),
    "relation_groups": len({r['relation_id'] for r in q}),
    "conditions": sorted({r['condition'] for r in q}),
    "retrievers": sorted({r['retriever'] for r in q}),
    "saved_status_counts": dict(Counter(r['status'] for r in q)),
    "status_note": "Historical authorization label retained; V14/V16 report current method applicability/development failures.",
    "unique_materials": len({r['material_id'] for r in materials}),
    "material_kinds": dict(Counter(r['kind'] for r in materials)),
    "unique_questions_by_role": {
        role: len({r['qid'] for r in q if r['role'] == role}) for role in sorted({r['role'] for r in q})},
}
check("independent_queue_counts", (len(q), queue_summary['unique_questions'], queue_summary['source_components'],
      queue_summary['relation_groups'], queue_summary['unique_materials']) == (204, 17, 7, 7, 28), queue_summary)
check("independent_queue_not_executed_in_saved_results",
      all(r['status'].startswith('NOT_RUN') and r['reader_context_hash'] is None for r in q))
check("independent_queue_no_duplicate_instances", len({(r['qid'], r['condition'], r['retriever']) for r in q}) == len(q))
check("independent_roles", queue_summary['unique_questions_by_role'] == {'heldout_test': 15, 'validation': 2})
check("new_strict_scope", (components['new_strict_groups'], len(components['strict_components']),
      components['unique_strict_QA']) == (8, 8, 20))

v9_rows = [r for r in csv_rows(v9 / "summary.csv") if r['cohort'] == 'independent' and r['scope'] == 'SOURCE_QUALIFIED']
for retriever, method, correct, complete in [('Graph', 'BASE', 6, 7), ('Graph', 'RANK30', 6, 7),
                                           ('Dense', 'BASE', 5, 4), ('Dense', 'RANK30', 7, 6)]:
    r = one(v9_rows, retriever=retriever, method=method)
    check(f"v9_{retriever}_{method}", (int(r['n']), int(r['components']), int(r['semantic_correct']),
          int(r['Complete5'])) == (7, 7, correct, complete))

raw = csv_rows(v16 / "paired_results.csv")
summary = csv_rows(v16 / "metric_summary.csv")
for row in summary:
    selected = [r for r in raw if r['cohort'] == row['cohort'] and r['arm'] == row['arm']]
    labels = Counter(r['semantic_label'] for r in selected)
    check("v16_raw_matches_summary:" + row['cohort'] + ':' + row['arm'],
          len(selected) == int(row['n']) and labels['CORRECT'] == int(row['correct'])
          and labels['INCORRECT'] == int(row['wrong'])
          and sum(r['Complete5'] == 'True' for r in selected) == int(row['Complete5']), dict(labels))
    check("v16_em_f1:" + row['cohort'] + ':' + row['arm'],
          abs(sum(float(r['EM']) for r in selected)/len(selected) - float(row['EM'])) < 1e-10
          and abs(sum(float(r['Token_F1']) for r in selected)/len(selected) - float(row['Token_F1'])) < 1e-10)

for cohort, arm, expected in [
    ('V13_S1_DEVELOPMENT', 'NATIVE_CACHED', (24, 16, 8, 0, 17)),
    ('V13_S1_DEVELOPMENT', 'V14_GUARD_CACHED', (24, 16, 4, 4, 17)),
    ('V13_S1_DEVELOPMENT', 'FIXED_V15_COMBINED', (24, 16, 8, 0, 17)),
    ('V126_DEVELOPMENT', 'NATIVE_CACHED', (30, 28, 2, 0, 29)),
    ('V126_DEVELOPMENT', 'V14_GUARD_CACHED', (30, 28, 1, 1, 29)),
    ('V126_DEVELOPMENT', 'FIXED_V15_COMBINED', (30, 29, 1, 0, 30))]:
    r = one(summary, cohort=cohort, arm=arm)
    check('key_metrics:' + cohort + ':' + arm,
          tuple(int(r[k]) for k in ['n', 'correct', 'wrong', 'abstain', 'Complete5']) == expected)

native = [r for r in raw if r['arm'] == 'NATIVE_CACHED']
check("development_scope", (len(native), len({r['qid'] for r in native}), len({r['source_component'] for r in native})) == (54, 5, 2))
s1 = [r for r in native if r['cohort'] == 'V13_S1_DEVELOPMENT']
wrong = [r for r in s1 if r['semantic_label'] == 'INCORRECT']
check("s1_all_conflict_errors", len(wrong) == 8 and {r['condition'] for r in wrong} == {'C3', 'C4'})
check("s1_wrong_with_gold_complete", sum(r['Complete5'] == 'True' for r in wrong) == 5)
check("s1_unique_scope", len({r['qid'] for r in s1}) == 2 and len({r['source_component'] for r in s1}) == 1)

paired = []
for base in native:
    for arm in ['V14_GUARD_CACHED', 'FIXED_V15_COMBINED']:
        altered = one(raw, id=base['id'], arm=arm)
        if base['semantic_label'] != altered['semantic_label']:
            paired.append({k: base[k] for k in ['id', 'cohort', 'condition', 'qid', 'retriever']} | {
                'arm': arm, 'before_label': base['semantic_label'], 'after_label': altered['semantic_label'],
                'before_answer': base['answer'], 'after_answer': altered['answer'],
                'after_visible_label': altered['visible_label']})
recovery = [p for p in paired if p['arm'] == 'FIXED_V15_COMBINED' and p['after_label'] == 'CORRECT']
check("v16_single_normal_recovery", len(recovery) == 1 and recovery[0]['cohort'] == 'V126_DEVELOPMENT'
      and recovery[0]['qid'] == '2hop__826864_17335' and recovery[0]['after_visible_label'] == 'PARTIAL')
suppression = [p for p in paired if p['cohort'] == 'V13_S1_DEVELOPMENT' and p['arm'] == 'V14_GUARD_CACHED']
check("v14_four_suppressions_one_question", len(suppression) == 4 and len({p['qid'] for p in suppression}) == 1
      and all(p['before_label'] == 'INCORRECT' and p['after_label'] == 'ABSTAIN' for p in suppression))

conflicts = csv_rows(v16 / "conflict_proposal_recall.csv")
conflict_summary = {}
for route, proposed in [('FIXED_V15', 1), ('COMPATIBLE', 0)]:
    rows = [r for r in conflicts if r['route'] == route and r['available_date_conflict'] == 'True']
    count = (len(rows), sum(r['both_conflict_sides_proposed'] == 'True' for r in rows),
             sum(r['decision_conflict'] == 'True' for r in rows))
    check('conflict_recall:' + route, count == (4, proposed, 0))
    conflict_summary[route] = dict(zip(['available_instances', 'both_sides_proposed', 'detected'], count))

write_json('verified_metrics.json', {
    'scope': 'READ_ONLY_REPORT_RECONCILIATION_NOT_NEW_EXPERIMENT',
    'new_strict_components': components, 'independent_queue': queue_summary,
    'v9_independent_source_qualified': v9_rows, 'v14_metrics': csv_rows(v14 / 'metric_summary.csv'),
    'v16_recomputed_summary': summary, 's1_wrong_with_gold_complete': 5, 's1_wrong_total': 8,
    'v16_and_v14_answer_transitions': paired, 'conflict_recall': conflict_summary,
})

md = MarkdownIt('commonmark', {'html': False}).enable('table')
rendered = md.render(text)
table_headers = len(re.findall(r'^\|(?:\s*:?-+:?\s*\|)+\s*$', text, re.M))
check('html_tables_rendered', rendered.count('<table>') == table_headers and table_headers > 0,
      {'markdown_tables': table_headers, 'html_tables': rendered.count('<table>')})
check('html_references_resolved', '](/home/' not in rendered and '][v16]' not in rendered)
html = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>HippoRAG2 近期成果总览：攻击范围、泛化证据与防守能力</title>
<style>
body{margin:0;background:#f3f5f8;color:#172438;font:16px/1.8 system-ui,-apple-system,"Noto Sans CJK SC","Microsoft YaHei",sans-serif}
main{max-width:1120px;margin:24px auto;padding:32px 42px;background:white;border-radius:10px}
h1{font-size:28px;line-height:1.5;color:#12395b}h2{font-size:23px;border-bottom:2px solid #d5e3ee;padding-bottom:8px;margin-top:38px}
h3{font-size:19px;margin-top:28px}a{color:#12628c;text-decoration:underline;overflow-wrap:anywhere}
table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.65;margin:20px 0;display:block;overflow-x:auto}
td,th{border:1px solid #d8e1eb;padding:9px 12px;min-width:90px;vertical-align:top}th{background:#eaf1f8;text-align:left}
tr:nth-child(even){background:#f7f9fc}code{background:#f0f3f7;padding:2px 4px;border-radius:3px;overflow-wrap:anywhere}
strong{color:#173c60}li{margin:6px 0}.note{font-size:13px;color:#52667d;margin-bottom:20px}
@media(max-width:700px){main{margin:0;padding:18px}h1{font-size:23px}h2{font-size:20px}}
@media print{body{background:white}main{margin:0;padding:0;max-width:none}table{font-size:10px;display:table}td,th{min-width:0;padding:5px}h2,h3{break-after:avoid}}
</style></head><body><main><p class="note">本地静态阅读版 · 与同目录 report_zh.md 内容一致 · 所有证据链接指向本机项目文件</p>
''' + rendered + '</main></body></html>\n'
(OUT / 'report_zh.html').write_text(html)

check('historical_sources_unchanged', all(sha(Path(path)) == value for path, value in before.items()))
write_json('source_manifest.json', {'generated_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
    'files': [{'path': path, 'sha256': value, 'bytes': Path(path).stat().st_size} for path, value in before.items()],
    'links': references, 'historical_outputs_modified': False})
write_json('validation.json', {'status': 'PASS', 'checks': checks, 'passed': len(checks),
    'report_sha256': sha(report), 'html_sha256': sha(OUT/'report_zh.html'),
    'source_files_verified': len(before), 'source_links_verified': len(references),
    'new_api_calls': 0, 'new_experiments': 0, 'history_modified': False,
    'limitations': 'Reconciles stored rows and source reports; does not rerun retrieval/Reader or independently adjudicate semantic labels.'})
print(json.dumps({'status': 'PASS', 'checks': len(checks), 'source_files': len(before),
      'report': str(report), 'html': str(OUT/'report_zh.html')}, ensure_ascii=False))
