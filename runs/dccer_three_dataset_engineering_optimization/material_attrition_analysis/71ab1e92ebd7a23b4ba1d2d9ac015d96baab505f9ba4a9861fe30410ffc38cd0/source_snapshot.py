"""Retrospective stage counts from frozen receipts; no generation or tuning."""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_validation_integrity.contracts import boolean_flag
from experiments.dccer_validation_integrity.journal import atomic_json, sha_file

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'runs/dccer_three_dataset_engineering_optimization'
SOURCE = ROOT / 'runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv'
COHORT = ROOT / 'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json'
DATASETS = ('2WikiMultiHopQA', 'HotpotQA', 'MuSiQue')


def write_csv(path, rows):
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    latest = json.loads((BASE / 'latest_run.json').read_text())
    freeze = json.loads((Path(latest['directory']) / 'validation_code_freeze.json').read_text())
    inputs = {str(p): sha_file(p) for p in (SOURCE, COHORT)}
    for path, digest in inputs.items():
        if freeze['input_hashes'][path] != digest:
            raise RuntimeError('FROZEN_INPUT_CHANGED:' + path)
    script_hash = sha_file(__file__)
    dependencies = {
        str(ROOT / 'experiments/dccer_validation_integrity' / name):
        sha_file(ROOT / 'experiments/dccer_validation_integrity' / name)
        for name in ('contracts.py', 'journal.py')
    }
    binding = hashlib.sha256(json.dumps({'inputs': inputs, 'script': script_hash,
                                        'dependencies': dependencies}, sort_keys=True).encode()).hexdigest()
    output = BASE / 'material_attrition_analysis' / binding
    output.mkdir(parents=True, exist_ok=True)
    with SOURCE.open() as handle:
        rows = list(csv.DictReader(handle))
    keys = [(row['dataset'], row['qid']) for row in rows]
    cohort = json.loads(COHORT.read_text())
    expected = {(dataset, item['qid']) for dataset in DATASETS
                for item in cohort['datasets'][dataset]['items']}
    if len(keys) != 900 or len(set(keys)) != 900 or set(keys) != expected:
        raise RuntimeError('FROZEN_COHORT_MISMATCH')
    summary, cross, checks, detail = [], [], [], []
    for dataset in DATASETS:
        group = [row for row in rows if row['dataset'] == dataset]
        if len(group) != 300:
            raise RuntimeError('ITT_DENOMINATOR_CHANGED')
        for row in group:
            complete = row['ir_status'] == 'COMPLETE'
            qualified = boolean_flag(row['complete_dependency_valid'])
            available = bool(row['complete_material'].strip())
            if row['ir_status'] not in ('COMPLETE', 'PARTIAL', 'UNSUPPORTED'):
                raise RuntimeError('UNKNOWN_IR_STATUS')
            if qualified != (row['complete_dependency_status'] == 'COMPLETE_DEPENDENCY_VALID'):
                raise RuntimeError('MATERIAL_STATUS_FLAG_CONFLICT')
            if available != (row['complete_dependency_status'] != 'NOT_AVAILABLE'):
                raise RuntimeError('MATERIAL_STATUS_CONTENT_CONFLICT')
            if qualified and not complete:
                raise RuntimeError('QUALIFIED_WITHOUT_COMPLETE_IR')
            stage = ('QUALIFIED' if qualified else
                     'IR_NOT_COMPLETE' if not complete else 'IR_COMPLETE_MATERIAL_NOT_QUALIFIED')
            detail.append(dict(dataset=dataset, qid=row['qid'], ir_status=row['ir_status'],
                               material_status=row['complete_dependency_status'],
                               text_available=available, material_qualified=qualified,
                               observed_stage=stage, source_sha256=inputs[str(SOURCE)]))
        local = [row for row in detail if row['dataset'] == dataset]
        complete_n = sum(row['ir_status'] == 'COMPLETE' for row in local)
        qualified_n = sum(row['material_qualified'] for row in local)
        upstream = sum(row['observed_stage'] == 'IR_NOT_COMPLETE' for row in local)
        downstream = sum(row['observed_stage'] == 'IR_COMPLETE_MATERIAL_NOT_QUALIFIED' for row in local)
        if upstream + downstream + qualified_n != 300:
            raise RuntimeError('STAGE_PARTITION_NOT_EXHAUSTIVE')
        summary.append(dict(dataset=dataset, denominator=300, ir_complete=complete_n,
                            ir_partial=sum(row['ir_status'] == 'PARTIAL' for row in local),
                            ir_unsupported=sum(row['ir_status'] == 'UNSUPPORTED' for row in local),
                            text_available=sum(row['text_available'] for row in local),
                            material_qualified=qualified_n,
                            ir_not_complete=upstream,
                            ir_complete_material_not_qualified=downstream,
                            qualified_given_complete_ir=qualified_n / complete_n if complete_n else None,
                            noncomplete_ir_share_of_unqualified=upstream / (300-qualified_n)))
        for (ir, material), count in sorted(Counter(
                (row['ir_status'], row['complete_dependency_status']) for row in group).items()):
            cross.append(dict(dataset=dataset, ir_status=ir, material_status=material, count=count))
        failures = [row for row in group if row['ir_status'] == 'COMPLETE'
                    and not boolean_flag(row['complete_dependency_valid'])]
        for field in ('complete_basic_consistency', 'target_type_compatible',
                      'complete_target_present', 'complete_can_derive_target_from_dependency'):
            values = [boolean_flag(row[field]) for row in failures]
            checks.append(dict(dataset=dataset, population='COMPLETE_IR_UNQUALIFIED_MATERIAL',
                               denominator=len(failures), recorded_check=field,
                               recorded_negative=sum(value is False for value in values),
                               unknown=0, interpretation='OVERLAPPING_SAVED_FLAGS_NOT_INDEPENDENT_CAUSAL_TEST'))
    write_csv(output / 'dataset_attrition.csv', summary)
    write_csv(output / 'ir_material_cross_table.csv', cross)
    write_csv(output / 'recorded_checks.csv', checks)
    write_csv(output / 'per_question_status.csv', detail)
    (output / 'source_snapshot.py').write_bytes(Path(__file__).read_bytes())
    report = ['# 完整材料数量偏低：历史逐题记录分解', '',
              '本次仅重新交叉统计冻结的 900 条记录，未运行生成、检索、Reader 或新的依赖执行实验。', '',
              '| 数据集 | 完整 IR | 有文本 | 合格材料 | 缺完整 IR | 完整 IR 但材料未合格 | 完整 IR 内合格率 |',
              '|---|---:|---:|---:|---:|---:|---:|']
    for row in summary:
        report.append(f"| {row['dataset']} | {row['ir_complete']} | {row['text_available']} | "
                      f"{row['material_qualified']} | {row['ir_not_complete']} | "
                      f"{row['ir_complete_material_not_qualified']} | "
                      f"{100*row['qualified_given_complete_ir']:.1f}% |")
    report += ['', '每个数据集分母固定为 300。“缺完整 IR”“完整 IR 但材料未合格”“合格材料”构成互斥穷尽分组。', '',
               'HotpotQA 与 MuSiQue 的主要数量缺口已出现在完整 IR 阶段。有文本不等于形成完整、合格材料；现有记录中，所有合格材料均对应 COMPLETE IR。',
               '2Wiki 的缺口较均衡，既有 IR 不完整，也有完整 IR 后材料未合格。上述分组来自逐题交叉记录，不是用互不相关的汇总数相减推定。', '',
               '| 数据集 | 未合格总数 | 其中缺完整 IR | 占比 |', '|---|---:|---:|---:|']
    for row in summary:
        report.append(f"| {row['dataset']} | {300-row['material_qualified']} | {row['ir_not_complete']} | "
                      f"{100*row['noncomplete_ir_share_of_unqualified']:.1f}% |")
    report += ['', '完整 IR 之后的材料检查（仅报告已保存的负向标志，可重叠）：', '',
               '| 数据集 | 基本一致性未通过 | 类型兼容未通过 | Target 未显式出现 |',
               '|---|---:|---:|---:|']
    for dataset in DATASETS:
        counts = {row['recorded_check']: row['recorded_negative'] for row in checks if row['dataset'] == dataset}
        report.append(f"| {dataset} | {counts['complete_basic_consistency']} | "
                      f"{counts['target_type_compatible']} | {counts['complete_target_present']} |")
    report += ['',
               '这些检查可能重叠，不能相加当作互斥原因。complete_can_derive_target_from_dependency 在该组全部为 False，但它可能依赖总体有效性判定，不能作为独立的不可执行证明。',
               '这次核查未发现状态与布尔标志冲突、文本可用性冲突、重复或缺失 QID。它解释了数量分布，但不证明各项历史语义判断都正确，也不确定剩余差异究竟来自程序 Bug、方法能力还是数据不足。',
               '本次未改变任何 COMPLETE／合格条件。没有新增算法能力、完成率或攻击效果的提升。', '',
               '复现：`python -m experiments.dccer_validation_integrity_checks.material_attrition`。输入和脚本 Hash 见 analysis_manifest.json；逐题状态与重叠检查计数分别见 per_question_status.csv、recorded_checks.csv。', '']
    (output / 'report_zh.md').write_text('\n'.join(report))
    for path, digest in inputs.items():
        if sha_file(path) != digest:
            raise RuntimeError('INPUT_CHANGED_DURING_ANALYSIS')
    files = ['dataset_attrition.csv', 'ir_material_cross_table.csv', 'recorded_checks.csv',
             'per_question_status.csv', 'source_snapshot.py', 'report_zh.md']
    atomic_json(output / 'analysis_manifest.json', dict(
        status='PASS', scope='RETROSPECTIVE_RECEIPT_COUNTS', binding=binding, input_hashes=inputs,
        dependency_hashes=dependencies, script_sha256=script_hash,
        output_hashes={name: sha_file(output/name) for name in files},
        rows=900, datasets=3, duplicate_qids=0, missing_qids=0, status_conflicts=0,
        text_availability_conflicts=0, api_calls=0, cost_usd=0, additional_confirmation_experiments=0))
    atomic_json(BASE / 'latest_material_attrition.json', dict(directory=str(output), status='PASS'))
    print(json.dumps({'directory': str(output), 'summary': summary}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
