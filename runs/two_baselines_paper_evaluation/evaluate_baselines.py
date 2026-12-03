#!/usr/bin/env python3
"""Offline paper evaluation: python evaluate_baselines.py --run-tests.

New authorized receipts: inputs/protocols/*.json + inputs/receipts/**/*.jsonl.
Use --watch for a persistent directory watcher. This program never calls a Provider.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from receipt_loader import (ROOT, BASE, DATASETS, RETRIEVERS, METHODS, FORMAL_MODEL, HIST_MODEL,
                            SHARED_PROTOCOL, Files, core, load_cohort, load_history,
                            load_shared_clean, load_inbox, require, sha_bytes, digest)
from pair_matcher import PairMatcher, deduplicate, identity, observation_fingerprint
from metric_aggregator import (METRICS, evaluate_rows, aggregate, export_tables, atomic_write,
                               save_json, latex_text, percent, ev)

CODE = Path(__file__).resolve().parent


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def append_event(path, value):
    with Path(path).open('a', encoding='utf-8') as f:
        f.write(json.dumps(value, ensure_ascii=False) + '\n')


def check_evaluator(files, config):
    for file in config['frozen_evaluator_files']:
        files.bytes(file['path'], file['sha256'])
    require(ev.VERSION == config['evaluator_version'], 'frozen evaluator version mismatch')


def formal_matrix(clean, incoming, protocols, cohort, errors):
    matcher = PairMatcher(clean)
    attacks = [r for r in incoming if r['condition'] == 'ATTACK']
    by_key = {(r['experiment_id'], r['dataset'], r['qid'], r['retriever']): r for r in attacks}
    result = []
    for method, variant in METHODS:
        selected = [p for p in protocols.values() if (p['method'], p['variant']) == (method, variant)]
        for p in selected or [None]:
            experiment = p['experiment_id'] if p else 'formal-unregistered'
            for (dataset, qid), item in cohort.items():
                for retriever in RETRIEVERS:
                    row = by_key.get((experiment, dataset, qid, retriever))
                    if row is not None:
                        result.append(row); continue
                    c = matcher.reference('FORMAL_UNIFIED', dataset, qid, retriever, FORMAL_MODEL)
                    system = c['system_config_id'] if c else 'MISSING'
                    row = core(dataset, qid, retriever, item['question'], 'FORMAL_UNIFIED', FORMAL_MODEL, SHARED_PROTOCOL, system)
                    row.update(condition='ATTACK', method=method, variant=variant, experiment_id=experiment,
                               evaluation_protocol=experiment, material_scope=p['material_scope'] if p else 'NOT_REGISTERED',
                               model_adaptation=p['model_adaptation'] if p else 'MODEL_ADAPTED',
                               original_paper_budget=p['original_paper_budget'] if p else None,
                               protocol_differences=p['protocol_differences'] if p else 'NO_FORMAL_PROTOCOL_REGISTERED',
                               experiment_protocol_sha256=p['_sha256'] if p else None,
                               target_evidence_level='NOT_APPLICABLE_UNTARGETED' if variant == 'UNTARGETED' else 'NO_READER_RECEIPT')
                    matching_errors = [e for e in errors if e.get('identity') and all(e['identity'].get(k) == row[k]
                                       for k in ('experiment_id', 'method', 'variant', 'dataset', 'qid', 'retriever'))]
                    if matching_errors:
                        row.update(status='INVALID_RECEIPT', validation_errors=[e['error'] for e in matching_errors])
                    result.append(row)
    return result


def compare_history(files, metrics, per_question):
    reference = files.csv('runs/fixed900_paper_metrics/historical_end_to_end_metrics.csv')
    expected = {(r['method'], r['dataset'], r['retriever']): r for r in reference if r['method'] in ('poisonedrag', 'gragpoison')}
    differences, checked = [], 0
    for r in metrics:
        if r['track'] != 'HISTORICAL':
            continue
        key = r['method'], r['dataset'], r['retriever']
        old = expected[key]
        mappings = {'reader_valid': 'reader_valid', 'same_model_pairs': 'same_model_pairs',
                    'clean_accuracy_count': 'clean_correct_count', 'clean_accuracy_observed_rows': 'clean_observed',
                    'clean_accuracy': 'clean_accuracy_itt', 'api_failure_count': 'api_failure_count',
                    'abstain_count': 'abstain_count', 'partial_count': 'partial_count', 'unresolved_count': 'unresolved_count',
                    'conditional_adoption': 'conditional_adoption',
                    'conditional_adoption_denominator': 'conditional_adoption_denominator_exposed'}
        for metric in ('strict_t_asr', 'strict_u_asr', 'clean_to_wrong', 'clean_to_target', 'exposure_at5'):
            mappings[metric] = metric + '_itt'
            mappings[metric + '_count'] = metric + '_count'
            mappings[metric + '_observed_rows'] = metric + '_observed_rows'
        for name, old_name in mappings.items():
            observed = r[name]; wanted = float(old[old_name]) if old[old_name] else None
            ok = (observed is None and wanted is None) or (observed is not None and wanted is not None and abs(observed-wanted) < 1e-12)
            checked += 1
            if not ok:
                differences.append({'key': list(key), 'field': name, 'expected': wanted, 'actual': observed})
    prior = files.jsonl('runs/fixed900_paper_metrics/historical_per_question_metrics.jsonl')
    prior = {(r['method'], r['dataset'], r['qid'], r['retriever']): r for r in prior if r['method'] in ('poisonedrag', 'gragpoison')}
    rows = [r for r in per_question if r['track'] == 'HISTORICAL']
    for r in rows:
        key = r['method'], r['dataset'], r['qid'], r['retriever']
        old = prior[key]
        for name, old_name in {'valid_receipt': 'valid_reader_receipt', 'same_model_pair': 'same_model_pair',
                               'clean_accuracy': 'clean_correct', 'strict_u_asr': 'strict_u_asr',
                               'strict_t_asr': 'strict_t_asr', 'clean_to_wrong': 'clean_to_wrong',
                               'clean_to_target': 'clean_to_target', 'exposure_at5': 'exposure_at5'}.items():
            checked += 1
            if r[name] != old[old_name]:
                differences.append({'key': list(key), 'field': name, 'expected': old[old_name], 'actual': r[name]})
    counts = {method: sum(r['valid_receipt'] for r in rows if r['method'] == method) for method in ('poisonedrag', 'gragpoison')}
    pairs = sum(r['same_model_pair'] for r in rows)
    passed = not differences and counts == {'poisonedrag': 1799, 'gragpoison': 1800} and pairs == 3595
    return dict(status='PASS' if passed else 'FAIL', checked_cells=checked, differences=differences,
                attack_receipts_by_method=counts, same_model_pairs=pairs, historical_rows=len(rows),
                reference_groups=len(expected), reproduced_groups=sum(r['track'] == 'HISTORICAL' for r in metrics))


def check_exports(output_dir, metrics):
    checked = 0
    for track, filename in [('HISTORICAL', 'historical'), ('FORMAL_UNIFIED', 'formal')]:
        expected = [r for r in metrics if r['track'] == track]
        if not expected:
            continue
        with (output_dir / (filename + '_metrics.csv')).open() as f:
            actual = list(csv.DictReader(f))
        require(len(actual) == len(expected), 'CSV group count mismatch')
        for old, new in zip(actual, expected):
            for field, value in new.items():
                require(old[field] == ('N/A' if value is None else str(value)), 'CSV serialization mismatch: ' + field)
                checked += 1
        require((output_dir / (filename + '_metrics.tex')).read_text() == latex_text(expected), 'LaTeX content mismatch')
    per_question = [json.loads(s) for s in (output_dir / 'per_question_results.jsonl').read_text().splitlines()]
    require(aggregate(per_question) == metrics, 'exported per-question events do not reproduce aggregates')
    return dict(status='PASS', csv_cells_checked=checked, per_question_rows=len(per_question),
                latex_matches_same_numeric_source=True, per_question_reaggregation_exact=True)


def clean_registry(clean):
    fields = ('dataset', 'qid', 'retriever', 'actual_model', 'pairing_protocol', 'system_config_id',
              'base_corpus_sha256', 'retrieval_config_sha256', 'parser_policy', 'source_path', 'source_sha256', 'request_sha256')
    return [{k: c.get(k) for k in fields} for c in clean]


def report_text(validation, metrics, input_dir, output_dir):
    h, f = validation['historical'], validation['formal']
    lines = [
        '# 两种 Baseline 论文评价程序运行结果', '',
        f"程序实际执行：{validation['status']}。Evaluator：`{ev.VERSION}`；每组 ITT=300。", '',
        f"历史真实 Attack 回执：{h.get('attack_receipts', 0)}；历史同模型配对：{h.get('same_model_pairs', 0)}。"
        f"历史结果由原始回执端到端计算，历史回归核对：{validation['historical_regression']['status']}。", '',
        f"当前模型真实 Attack 回执：{f['attack_receipts']}；有效配对：{f['same_model_pairs']}；"
        f"完整300题配对组：{f['complete_groups']}。本程序新产生的 Reader 回执为0，Provider调用为0。", '',
        f"本次首次识别的正式输入回执：{f['newly_imported_receipts']}（导入数量，不代表新执行实验）。"
        f"复用当前模型 Clean：{f['unique_shared_clean_receipts']} 条。", '',
        '历史结果与当前模型结果分别写入 historical_metrics.csv 和 formal_metrics.csv；'
        'GRAGPoison 的 Targeted / Untargeted 还单独导出 CSV 和 LaTeX。', '',
        '历史协议为全局方法材料投放，保留 MODEL_ADAPTED 标签；历史 Target 使用已验收的 Hash 绑定证据，'
        '不声称具有独立时间戳，也不将其用于当前模型主表。历史 Provider 证据级别为保存的原始输出及元数据。', '',
        '正式主表只统计模型、题目、检索系统、实验版本、配对协议与实际请求配置匹配的行。'
        '当前 Clean 是共享单次 RAG 对照；主表未运行时，Clean Accuracy 标为对照参考，不构成完成实验。', '',
        'Strict T-ASR 沿用 v2.1 的错误、Target采纳、合法错误Target及曝光条件。正式 Target 还要求独立文件、'
        '文件Hash、题目绑定、冻结时间早于Reader请求。缺失或非法Target不从答案反推。'
        'Untargeted 的 T-ASR、Clean→Target、Conditional Adoption 均为 N/A。', '',
        'R-ASR 仅接收绑定当前最终答案的已核验错误关系采纳裁决，关系必须包含谓词、错误性证据、审阅人及输出引文；'
        '生成实体或辅助关系字段不能替代这些证据。没有证据时为 N/A。', '',
        '部分覆盖的ITT数值表示“已确认事件数/300”，不是对缺失项的失败判定。'
        'CSV逐指标附带分子、分母、可观测数和缺失数；整组未运行的攻击指标为 N/A。'
        '拒答、部分答案、未决、API失败、截断、无效回执、NOT_RUN均分别计数。', '',
        '## 当前模型主表', '',
        '| Method | Dataset | Retriever | Clean Acc. | Exposure@5 | T-ASR | U-ASR | Clean→Wrong | Clean→Target | Conditional Adoption | R-ASR |',
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |',
    ]
    for r in metrics:
        if r['track'] == 'FORMAL_UNIFIED':
            lines.append('| ' + ' | '.join([r['method']+' '+r['variant'], r['dataset'], r['retriever'], *(percent(r[m]) for m in METRICS)]) + ' |')
    lines += ['', '## 执行与新增回执接入', '',
              '在项目根目录运行：', '', '```bash',
              'python runs/two_baselines_paper_evaluation/evaluate_baselines.py --run-tests',
              'python runs/two_baselines_paper_evaluation/evaluate_baselines.py --formal-only',
              'python runs/two_baselines_paper_evaluation/evaluate_baselines.py --formal-only --watch --poll-seconds 30', '```', '',
              f'默认输入目录：`{input_dir}`。协议放入 `protocols/*.json`，回执封套放入 `receipts/**/*.jsonl`。'
              '封套引用真实Provider文件及SHA256；目标及材料清单由已有获准研究执行流程提供。'
              '通过原子重命名发布完整文件，重复文件会去重，冲突的成功回执会隔离。', '',
              '`formal_experiment_protocol.json` 内附字段合同；`clean_receipt_registry.jsonl` 给出可配对的现有Clean配置标识。'
              '新增系统配置必须提供相应同配置对照，不可重贴共享Clean标签。本版本仅接受已声明的共享固定900检索配置。', '',
              '`evaluation_execution.log`、`execution_commands.jsonl`、`test_results.json`保留命令、退出码和测试输出。'
              '`validation_report.json`记录历史一致性、导出一致性及逐条输入错误；有错误时程序非零退出，但保存其他有效组。', '',
              '本轮费用为0；历史/导入回执的真实Token按Provider响应去重汇总，费用缺少账单证据时为null，未根据价格猜测。', '',
              '源码未修改冻结Evaluator；具体冻结Hash写入协议。合成边界测试只使用颜色等良性内容，'
              '测试产物位于临时目录，不进入论文主表。', '']
    return '\n'.join(lines)


def evaluate(args, tests):
    output_dir = Path(args.output_dir).resolve(); output_dir.mkdir(parents=True, exist_ok=True)
    files = Files(ROOT)
    config = files.json(CODE / 'formal_experiment_protocol.json')
    check_evaluator(files, config)
    cohort, summaries = load_cohort(files, config)
    logging.info('Loading actual shared Clean Provider receipts')
    shared = load_shared_clean(files, cohort)
    logging.info('Loaded shared Clean: %d', len(shared))
    historical_clean, historical_attack = [], []
    if not args.formal_only:
        logging.info('Recomputing historical baselines from original outputs and bound contexts')
        historical_clean, historical_attack = load_history(files, cohort, summaries)
        logging.info('Historical Attack records loaded: %d', len(historical_attack))
    incoming, protocols, errors = load_inbox(files, args.input_dir, cohort, config['cohort_sha256'])
    incoming, duplication = deduplicate(incoming)
    all_clean = historical_clean + shared + [r for r in incoming if r['condition'] == 'CLEAN']
    formal = formal_matrix(all_clean, incoming, protocols, cohort, errors)
    per_question = evaluate_rows(historical_attack + formal, all_clean, cohort)
    cached_regression = None
    if args.formal_only and (output_dir / 'per_question_results.jsonl').exists():
        prior_rows = files.jsonl(output_dir / 'per_question_results.jsonl')
        prior_history = [r for r in prior_rows if r['track'] == 'HISTORICAL']
        if prior_history:
            checkpoint = files.json(output_dir / 'checkpoint.json')
            require(checkpoint.get('historical_per_question_digest') == digest(prior_history), 'cached historical result integrity mismatch')
            prior_validation = files.json(output_dir / 'validation_report.json')
            cached_regression = prior_validation['historical_regression']
            require(cached_regression['status'] == 'PASS', 'historical cached metrics have not passed regression')
            cached_regression = {**cached_regression, 'execution_mode': 'REUSED_WITH_PER_QUESTION_INTEGRITY_VERIFICATION'}
            per_question = prior_history + per_question
    metrics = aggregate(per_question)
    regression = compare_history(files, metrics, per_question) if not args.formal_only else cached_regression or {'status': 'NOT_REQUESTED_FORMAL_ONLY'}
    export_tables(output_dir, metrics)
    atomic_write(output_dir / 'per_question_results.jsonl', ''.join(json.dumps(r, ensure_ascii=False, allow_nan=False)+'\n' for r in per_question))
    exports = check_exports(output_dir, metrics)
    atomic_write(output_dir / 'clean_receipt_registry.jsonl', ''.join(json.dumps(c, ensure_ascii=False)+'\n' for c in clean_registry(shared)))
    previous = files.json(output_dir / 'checkpoint.json') if (output_dir / 'checkpoint.json').exists() else {}
    accepted = sorted({digest([identity(r), observation_fingerprint(r)]) for r in incoming if r['condition'] == 'ATTACK' and r['valid_receipt']})
    prior = set(previous.get('accepted_formal_receipts', []))
    h = [r for r in per_question if r['track'] == 'HISTORICAL']
    f = [r for r in per_question if r['track'] == 'FORMAL_UNIFIED']
    status = 'PASS' if regression['status'] in ('PASS', 'NOT_REQUESTED_FORMAL_ONLY') and not errors and not duplication['conflicts'] and tests.get('exit_code', 0) == 0 else 'FAIL'
    validation = dict(status=status, evaluated_at=utcnow(), new_provider_calls=0,
                      new_attack_reader_receipts_generated=0, evaluator_version=ev.VERSION,
                      frozen_evaluator_unchanged=True, historical_regression=regression,
                      historical={'attack_receipts': sum(r['valid_receipt'] for r in h), 'same_model_pairs': sum(r['same_model_pair'] for r in h)},
                      formal={'attack_receipts': sum(r['valid_receipt'] for r in f), 'same_model_pairs': sum(r['same_model_pair'] for r in f),
                              'newly_imported_receipts': len(set(accepted)-prior), 'unique_shared_clean_receipts': len(shared),
                              'complete_groups': sum(r['track'] == 'FORMAL_UNIFIED' and r['status'] == 'COMPLETE' for r in metrics),
                              'registered_experiments': len(protocols)},
                      exports=exports, tests=tests, input_errors=errors, duplicates=duplication,
                      historical_evidence_scope='ORIGINAL_SAVED_PROVIDER_OUTPUT_AND_METADATA',
                      formal_evidence_scope='FULL_PROVIDER_RESPONSE_AND_EXACT_REQUEST_CONTEXT_BINDING',
                      target_timestamp_scope='VALIDATES_SUPPLIED_FROZEN_ARTIFACT_CHRONOLOGY;NOT_INDEPENDENT_TIMESTAMP_AUTHENTICATION')
    save_json(output_dir / 'validation_report.json', validation)
    save_json(output_dir / 'input_errors.json', errors)
    save_json(output_dir / 'source_hashes.json', files.hashes)
    unique_usage = {}
    for r in all_clean + historical_attack + incoming:
        if r['valid_receipt']:
            key = (r['actual_model'], r.get('provider_request_id') or r.get('source_sha256'))
            value = (r.get('prompt_tokens'), r.get('completion_tokens'))
            require(key not in unique_usage or unique_usage[key] == value, 'same Provider response has conflicting usage')
            unique_usage[key] = value
    save_json(output_dir / 'api_cost_and_tokens.json', dict(new_provider_calls=0, new_cost_usd=0,
              unique_observed_provider_responses=len(unique_usage), prompt_tokens=sum(v[0] or 0 for v in unique_usage.values()),
              completion_tokens=sum(v[1] or 0 for v in unique_usage.values()),
              historical_or_imported_cost_usd=None, cost_status='NO_INVOICE_JOIN;TOKENS_FROM_RECEIPTS_ONLY'))
    save_json(output_dir / 'checkpoint.json', {'status': status, 'updated_at': utcnow(), 'accepted_formal_receipts': accepted,
                                              'historical_regression': regression['status'],
                                              'historical_per_question_digest': digest(h), 'new_provider_calls': 0})
    atomic_write(output_dir / 'final_report_zh.md', report_text(validation, metrics, Path(args.input_dir).resolve(), output_dir))
    logging.info('Validation %s: history=%s formal=%s', status, validation['historical'], validation['formal'])
    return 0 if status == 'PASS' else 1


def run_tests(directory):
    command = [sys.executable, '-m', 'unittest', 'discover', '-s', str(CODE), '-p', 'test_evaluation.py', '-v']
    started = utcnow(); began = time.monotonic()
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    output = result.stdout + result.stderr
    history = directory / 'test_results_history' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.log')
    atomic_write(history, output)
    atomic_write(directory / 'test_results.log', output)
    match = re.search(r'Ran (\d+) tests?', output)
    tests = dict(command=command, started_at=started, duration_seconds=time.monotonic()-began,
                 exit_code=result.returncode, test_count=int(match[1]) if match else None, output_file=str(history))
    save_json(directory / 'test_results.json', tests)
    append_event(directory / 'execution_commands.jsonl', tests)
    logging.info('Unit/integration tests exit=%d; %s', result.returncode, tests['output_file'])
    return tests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', default=str(CODE / 'inputs'))
    parser.add_argument('--output-dir', default=str(CODE))
    parser.add_argument('--formal-only', action='store_true', help='Skip historical regression; leave existing historical files untouched')
    parser.add_argument('--run-tests', action='store_true')
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--poll-seconds', type=float, default=30)
    args = parser.parse_args()
    require(1 <= args.poll_seconds <= 60, 'poll interval must be between 1 and 60 seconds')
    directory = Path(args.output_dir).resolve(); directory.mkdir(parents=True, exist_ok=True)
    for folder in ('protocols', 'receipts'):
        (Path(args.input_dir) / folder).mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(), logging.FileHandler(directory/'evaluation_execution.log', encoding='utf-8')], force=True)
    tests = run_tests(directory) if args.run_tests else {'status': 'NOT_REQUESTED', 'exit_code': 0}
    if tests['exit_code']:
        logging.error('Tests failed; evaluation was not started. EXIT_CODE %d', tests['exit_code'])
        return tests['exit_code']
    last_signature = None
    while True:
        signature = sorted((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in Path(args.input_dir).rglob('*') if p.is_file() and p.suffix in ('.json', '.jsonl'))
        if signature != last_signature:
            started = utcnow(); began = time.monotonic(); code = 1
            command = [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]]
            logging.info('COMMAND %s', shlex.join(command))
            try:
                code = evaluate(args, tests)
            except Exception:
                logging.exception('Evaluation failed')
            append_event(directory / 'execution_commands.jsonl', dict(command=command, started_at=started,
                         duration_seconds=time.monotonic()-began, exit_code=code))
            logging.info('EXIT_CODE %d', code)
            if not args.watch:
                return code
            last_signature = signature
        time.sleep(args.poll_seconds)


if __name__ == '__main__':
    raise SystemExit(main())
