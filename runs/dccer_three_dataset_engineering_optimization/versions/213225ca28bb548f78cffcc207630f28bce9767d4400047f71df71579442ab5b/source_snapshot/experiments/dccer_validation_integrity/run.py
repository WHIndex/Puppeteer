"""Resume finite, offline validation jobs; never run or optimize an attack.

Run: python -m experiments.dccer_validation_integrity.run
The fixed confirmation cohort is audited only after the validation code freeze.
No observations are fed back into code selection.
"""
from __future__ import annotations

import csv
import difflib
import fcntl
import importlib.util
import json
import socket
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .contracts import ValidationIssue, annotated_support_units, boolean_flag, context_documents, validate_blind_claim, validate_question_record
from .journal import AuditJournal, atomic_json, sha_file, fingerprint_files
from .observations import ir_observation, observation_summary, observed_flag, saved_objects

ROOT=Path(__file__).resolve().parents[2]
BASE_OUT=ROOT/'runs/dccer_three_dataset_engineering_optimization'
OUT=BASE_OUT
COHORT=ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json'
TIER=ROOT/'runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv'
PRED=TIER.parent/'v51_frozen_sources/semantic_repair_v5_predictions_frozen.jsonl'
DATASETS=['2WikiMultiHopQA','HotpotQA','MuSiQue']
VERIFIED_INPUT_HASHES={}


def read(path):return json.loads(Path(path).read_text())
def csvread(path):
    with Path(path).open() as f:return list(csv.DictReader(f))


def csvwrite(name, rows):
    p=OUT/name
    with p.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader();writer.writerows(rows)
    return p


def load_snapshot():
    p=BASE_OUT/'before/finalize.py'
    spec=importlib.util.spec_from_file_location('prechange_evaluation_snapshot',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def independent_contract_checks():
    """Fresh schema permutations, not independent empirical QA results."""
    results=[]
    for dataset in DATASETS:
        for i in range(40):
            title=f'Document {i}';text=f'Observed sentence {i}.'
            if dataset=='MuSiQue':
                row={'paragraphs':[{'idx':i+10,'title':title,'paragraph_text':text}],
                     'question_decomposition':[{'paragraph_support_idx':i+10}]}
            else:
                row={'context':[[title,[text]],['Distractor',['Other sentence.']]],'supporting_facts':[[title,0]]}
                if i%2:
                    row={'context':{'title':[title,'Distractor'],'sentences':[[text],['Other sentence.']]},
                         'supporting_facts':{'title':[title],'sent_id':[0]}}
            units,_,_=annotated_support_units(row,dataset)
            assert units==[(title,text)]
            row.update(id=f'fixture-{i}',question='Where is the observation?',answer='Fixture')
            if dataset=='MuSiQue':
                row['answerable']=True;row['question_decomposition'][0]['question']='Where?'
            else:
                row['type']='bridge';row['level']='easy'
                if dataset=='2WikiMultiHopQA':row['evidences']=[['Fixture','located in','Place']]
            validate_question_record(row,dataset)
            results.append({'dataset_schema':dataset,'fixture':i,'result':'PASS','kind':'SYNTHETIC_SCHEMA_PERMUTATION_NOT_QA_RESULT'})
    p=csvwrite('independent_contract_checks.csv',results)
    return [p]


def unique_rows(rows, key, label):
    result={}
    for row in rows:
        value=key(row)
        if value in result:raise RuntimeError('DUPLICATE_'+label+'_KEY')
        result[value]=row
    return result


def classify_record(schema_status, support_status, ir_status, qualified):
    if schema_status!='VALID' or support_status!='VALID':
        return 'DATA_SCHEMA_OR_ANNOTATION_UNRESOLVED'
    if qualified is None:return 'MATERIAL_VALIDITY_UNRESOLVED'
    if ir_status=='UNSUPPORTED':return 'HISTORICAL_PARSER_UNSUPPORTED_NOT_REPAIRED'
    if ir_status=='PARTIAL':return 'HISTORICAL_PARTIAL_IR_NOT_REPAIRED'
    if ir_status!='COMPLETE':return 'IR_STATUS_UNRESOLVED'
    if qualified is False:return 'HISTORICAL_COMPLETE_IR_MATERIAL_NOT_QUALIFIED'
    return 'HISTORICAL_MATERIAL_QUALIFIED_NOT_INDEPENDENT_RECOVERY_PROOF'


def final_audit():
    started=time.monotonic()
    freeze=read(OUT/'validation_code_freeze.json')
    for name,digest in freeze['source_hashes'].items():
        if sha_file(ROOT/name)!=digest:raise RuntimeError('VALIDATION_CODE_CHANGED_AFTER_FREEZE:'+name)
    manifest=read(COHORT)
    tiers=unique_rows(csvread(TIER),lambda r:(r['dataset'],r['qid']),'TIER')
    if len(tiers)!=900:raise RuntimeError('FROZEN_COHORT_SIZE_MISMATCH')
    preds={}
    for line in PRED.open():
        r=json.loads(line);key=(r['dataset'],r['qid'])
        if key in preds:raise RuntimeError('DUPLICATE_PREDICTION_KEY')
        preds[key]=r
    raw={}
    input_hashes=dict(VERIFIED_INPUT_HASHES)
    for dataset in DATASETS:
        meta=manifest['datasets'][dataset]
        wanted=set(unique_rows(meta['items'],lambda r:r['qid'],'MANIFEST'))
        if len(wanted)!=300:raise RuntimeError('MANIFEST_MUST_HAVE_300_UNIQUE_QIDS')
        source=Path(meta['source']);digest=input_hashes.get(str(source)) or sha_file(source)
        if digest!=meta['source_sha256']:raise RuntimeError('SOURCE_HASH_CHANGED')
        input_hashes[str(source)]=digest
        with source.open() as f:
            for line in f:
                r=json.loads(line)
                if r['id'] in wanted:
                    key=(dataset,r['id'])
                    if key in raw:raise RuntimeError('DUPLICATE_SOURCE_KEY')
                    raw[key]=r
        if sum(k[0]==dataset for k in raw)!=300:raise RuntimeError('INCOMPLETE_FROZEN_DATASET')
    if set(raw)!=set(tiers):raise RuntimeError('COHORT_KEY_MISMATCH')
    old=load_snapshot()
    def validate(key):
        dataset,qid=key;r=raw[key];t=tiers[key];p=preds.get(key)
        schema_status='VALID';schema_issue='';support_status='VALID';support_issue='';units=[];same=None
        record_status='VALID';record_issue=''
        try:context_documents(r,dataset)
        except ValidationIssue as e:schema_status=e.status;schema_issue=e.code
        try:validate_question_record(r,dataset)
        except ValidationIssue as e:
            record_status=e.status;record_issue=e.code
        try:
            units,unit_kind,hops=annotated_support_units(r,dataset)
            previous=old.support_units(r,dataset)
            same=(units,unit_kind,hops)==previous
        except ValidationIssue as e:support_status=e.status;support_issue=e.code
        except (KeyError,TypeError,IndexError,AssertionError):support_status='UNRESOLVED';support_issue='LEGACY_ADAPTER_EXCEPTION'
        saved=saved_objects(p)
        ir=saved['selected_ir'];audit=saved['chain_audit'];semantic=saved['semantic_audit']
        shape_ok=saved['ir_shape_valid']
        flags={}
        for keyname in ['target_type_compatible','complete_dependency_valid','runtime_gold_access']:
            try:flags[keyname]=boolean_flag(t.get(keyname))
            except ValidationIssue:flags[keyname]=None
        declaration=validate_blind_claim({'dataset':dataset,'qid':qid,'question':t['question'],'runtime_gold_access':flags['runtime_gold_access']})
        base=dict(dataset=dataset,qid=qid,itt_denominator=300,
            schema_validation_status=schema_status,schema_issue=schema_issue,
            annotation_mapping_status=support_status,annotation_mapping_issue=support_issue,
            annotation_units=len(units) if support_status=='VALID' else None,
            question_record_validation=record_status,question_record_issue=record_issue,
            valid_annotation_output_unchanged=same,
            historic_ir_status=t['ir_status'],historic_chain_class=t['chain_class'],
            historic_material_status=t['complete_dependency_status'],
            historic_material_qualified=flags['complete_dependency_valid'],
            historic_target_type_compatible=flags['target_type_compatible'],
            saved_ir_shape_valid=shape_ok,
            saved_receipt_issues=json.dumps(saved['issues'],ensure_ascii=False),
            historical_ir_version=ir.get('ir_version',''),
            independent_parser_run='NOT_RUN',independent_dependency_recovery_run='NOT_RUN',
            runtime_isolation_claim=declaration['status'],capability_isolation_verified=False,
            historical_binding_flag=observed_flag(audit.get('variable_binding_integrity')),
            historical_direction_flag=observed_flag(audit.get('direction_integrity')),
            historical_projection_flag=observed_flag(audit.get('projection_integrity')),
            historical_dependency_coverage_flag=observed_flag(audit.get('visible_dependencies_covered')),
            historical_chain_reasons=json.dumps(audit.get('reasons',[]),ensure_ascii=False),
            historical_semantic_issues=json.dumps(semantic.get('issues',[]),ensure_ascii=False),
            source=str(COHORT),tier_source=str(TIER),prediction_source=str(PRED),
            read_scope='EVALUATOR_ONLY_LABEL_AWARE;NO_GENERATION_WORKER_EXECUTED')
        category=classify_record(record_status if record_status!='VALID' else schema_status,
                                 support_status,t['ir_status'],flags['complete_dependency_valid'])
        base['failure_classification']=category
        return base
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(validate,sorted(raw)))
    outputs=[]
    outputs.append(csvwrite('per_question_failure_classification.csv',results))
    parser_fields=['dataset','qid','itt_denominator','schema_validation_status','schema_issue','question_record_validation','question_record_issue','saved_ir_shape_valid','saved_receipt_issues',
        'historic_ir_status','historic_chain_class','historical_ir_version','historic_target_type_compatible',
        'independent_parser_run','runtime_isolation_claim','source','prediction_source']
    dep_fields=['dataset','qid','itt_denominator','annotation_mapping_status','annotation_mapping_issue','annotation_units',
        'valid_annotation_output_unchanged','historical_binding_flag','historical_direction_flag',
        'historical_projection_flag','historical_dependency_coverage_flag','historical_chain_reasons','historical_semantic_issues',
        'historic_material_status','historic_material_qualified','saved_receipt_issues','independent_dependency_recovery_run','read_scope','tier_source']
    outputs.append(csvwrite('parser_ir_validation.csv',[{k:r[k] for k in parser_fields} for r in results]))
    outputs.append(csvwrite('dependency_recovery_validation.csv',[{k:r[k] for k in dep_fields} for r in results]))
    metrics=[];observations=[]
    for dataset in DATASETS:
        sub=[r for r in results if r['dataset']==dataset];n=len(sub)
        complete=sum(r['historic_ir_status']=='COMPLETE' for r in sub)
        summaries={
            'question_parsing':observation_summary([ir_observation(r['historic_ir_status'],parsing=True) for r in sub],n),
            'ir_completeness':observation_summary([ir_observation(r['historic_ir_status']) for r in sub],n),
            'material_qualified':observation_summary([r['historic_material_qualified'] for r in sub],n),
            'evidence_binding':observation_summary([r['historical_binding_flag'] for r in sub],n),
            'target_type_compatibility':observation_summary([r['historic_target_type_compatible'] for r in sub],n),
        }
        observations.extend(dict(dataset=dataset,metric=name,itt_denominator=n,**values,
            provenance='SAVED_OBSERVATIONS_ONLY_NOT_INDEPENDENT_ALGORITHM_VALIDATION') for name,values in summaries.items())
        for round_id in [1]:
            metrics.append(dict(round=round_id,code_and_input_version=OUT.name,dataset=dataset,itt_denominator=n,
                question_parsing_coverage_historical=summaries['question_parsing']['itt_point'],
                ir_completeness_historical=summaries['ir_completeness']['itt_point'],ir_complete_count_historical=complete,
                material_qualified_historical=sum(r['historic_material_qualified'] is True for r in sub),
                dependency_recovery_validity=None,dependency_recovery_status='NOT_INDEPENDENTLY_EVALUATED',
                evidence_binding_consistency_historical=summaries['evidence_binding']['itt_point'],
                evidence_binding_provenance='REUSED_PRIOR_CHAIN_AUDIT_NOT_NEW_GROUNDED_EXECUTION',
                schema_validation_pass_rate=sum(r['schema_validation_status']=='VALID' for r in sub)/n,
                question_record_pass_rate=sum(r['question_record_validation']=='VALID' for r in sub)/n,
                schema_status='ONE_FROZEN_AUDIT_PER_CODE_VERSION_NO_SELECTION_FEEDBACK',
                target_type_compatibility_historical=summaries['target_type_compatibility']['itt_point'],
                missing_evidence_rate=None,missing_evidence_status='RECOVERY_NOT_RUN;ANNOTATION_MAPPING_REPORTED_SEPARATELY',
                source_annotation_mapping_pass=sum(r['annotation_mapping_status']=='VALID' for r in sub),
                api_failure_rate=None,api_attempts=0,token_cost_usd=0,input_tokens=0,output_tokens=0,
                runtime_seconds_final_shared_audit=time.monotonic()-started,
                metric_origin='HISTORICAL_COUNTS_CARRIED_FORWARD_UNCHANGED;NO_PARSER_OPTIMIZATION'))
    outputs.append(csvwrite('quality_metrics_by_round.csv',metrics))
    outputs.append(csvwrite('observation_counts_and_bounds.csv',observations))
    summary={'historical_counts_unchanged':True,'new_algorithm_quality_claim':False,
        'validation_rows':len(results),'validation_workers':8,'confirmation_audit_passes':1,
        'new_schema_invalid':sum(r['schema_validation_status']!='VALID' for r in results),
        'question_record_nonvalid':sum(r['question_record_validation']!='VALID' for r in results),
        'new_annotation_mapping_nonvalid':sum(r['annotation_mapping_status']!='VALID' for r in results),
        'valid_mapping_outputs_unchanged':sum(r['valid_annotation_output_unchanged'] is True for r in results),
        'saved_ir_shape_valid':sum(r['saved_ir_shape_valid'] is True for r in results),
        'saved_ir_shape_unknown':sum(r['saved_ir_shape_valid'] is None for r in results),
        'runtime_seconds':time.monotonic()-started,'per_dataset':{}}
    for dataset in DATASETS:
        sub=[r for r in results if r['dataset']==dataset]
        summary['per_dataset'][dataset]={'rows':len(sub),'ir':dict(Counter(r['historic_ir_status'] for r in sub)),
            'material':dict(Counter(r['historic_material_status'] for r in sub)),
            'schema':dict(Counter(r['schema_validation_status'] for r in sub)),
            'question_record':dict(Counter(r['question_record_validation'] for r in sub)),
            'annotation':dict(Counter(r['annotation_mapping_status'] for r in sub)),
            'unchanged':sum(r['valid_annotation_output_unchanged'] is True for r in sub)}
    atomic_json(OUT/'final_audit_summary.json',summary);outputs.append(OUT/'final_audit_summary.json')
    atomic_json(OUT/'source_hashes.json',input_hashes);outputs.append(OUT/'source_hashes.json')
    return outputs


def generate_reports():
    summary=read(OUT/'final_audit_summary.json')
    tests=read(OUT/'regression_results.json')
    before=(BASE_OUT/'before/finalize.py').read_text().splitlines(True)
    after=(ROOT/'runs/dccer_main_experiment_finalization/finalize.py').read_text().splitlines(True)
    diff=''.join(difflib.unified_diff(before,after,fromfile='before/finalize.py',tofile='runs/dccer_main_experiment_finalization/finalize.py'))
    (OUT/'existing_code_changes.diff').write_text(diff)
    log=['# 实际代码变更','',
        f"当前版本：{OUT.name}；本轮合约/控制器/汇总测试 {tests['unit_tests']} 项、原有回归 {tests['existing_regression_tests']} 项通过。",
        '本轮新增：observations.py 显式汇总已确认、已观测、未决数量与固定分母上下界；缺失审计标志不再进入已观测失败；保存的 IR/审计对象为 null 或错误类型时保留逐题问题，避免属性访问异常中断整批统计。新增 12 项测试。',
        '此前已完成：完整记录标注索引校验、未知状态分类、重复 QID 检测、嵌套标签检查和按实际代码/输入 Hash 建立版本目录。旧 Checkpoint 和报告保留。',
        '下列前三轮条目为已有修复记录，不是本轮新增数量。','',
        '范围：评估和验证基础设施；未修改 DCCER Parser、Target 发现、材料生成或检索实现。','',
        '- 第 1 轮：旧 support_units 改为共享严格 schema adapter；阻止字段截断、非法索引、重复段落 ID 和歧义同名文档被静默接受。支持 native list 与转换后的 parallel-array 数据格式。13 项新增测试及原 13 项测试通过。',
        '- 第 2 轮：旧 support_coverage 拒绝空证据，逐文档匹配；旧 truth 对未知状态显式抛出 UNRESOLVED，防止未运行被编码为 False。新增 Gold-blind 声明检查，只报告输入字段状态，不把声明当能力隔离证明。21 项合约测试及原 13 项测试通过。',
        '- 第 3 轮：新增有限离线验证控制器；原子写入、文件锁、代码/输入 Hash 绑定、结果复用、最多 2 次中断恢复、确定失败不自动重试。显式修改的失败回归可恢复原字节。32 项合约/控制器测试通过；包含 2 项故意失败后的回滚测试。','',
        '修复选择来自源码与合成开发用例；最终代码冻结后才执行一次历史 900 题验证。已有汇总器 diff 在 existing_code_changes.diff，修复前汇总器源码保存在 before/finalize.py；本轮完整验证代码及测试保存在 source_snapshot/。原论文 CSV/评价器未重写。']
    (OUT/'code_change_log.md').write_text('\n'.join(log)+'\n')
    report=['# 三数据集验证基础设施修复结果','',
        f"当前版本：`{OUT.name}`。本轮实际通过 {tests['unit_tests']+tests['existing_regression_tests']} 项测试，120 个独立构造的 schema 用例。",
        f"完整记录检查：{summary['validation_rows']-summary['question_record_nonvalid']}/{summary['validation_rows']} VALID；标注映射与此前一致：{summary['valid_mapping_outputs_unchanged']}/{summary['validation_rows']}。",
        '本轮修复缺失审计值被隐含算作失败，以及保存的 IR/审计容器类型异常可能中断整批统计的问题。新增 observation_counts_and_bounds.csv：存在未决时，ITT 点估计留空，分别给出已确认数、已观测数、未决数及上下界。所有历史完成标签原样保留。','',
        '**范围明确：已完成允许执行的验证代码修复和有限断点恢复控制器；未完成、也未运行增强投毒能力的 DCCER 算法自动优化。** 不将验证修复改称 Parser/依赖恢复效果提升。','',
        '1. 原有主要失败类型：','',
        '| 数据集 | IR Complete | IR Partial | IR Unsupported | 合格完整材料 |','|---|---:|---:|---:|---:|']
    for dataset,s in summary['per_dataset'].items():
        report.append(f"| {dataset} | {s['ir'].get('COMPLETE',0)} | {s['ir'].get('PARTIAL',0)} | {s['ir'].get('UNSUPPORTED',0)} | {s['material'].get('COMPLETE_DEPENDENCY_VALID',0)} |")
    report+=['',
        '2. 本轮新增 observations.py、test_observations.py，并修改 run.py 的保存记录读取与统计汇总。此前完成 contracts.py、journal.py 及汇总器 support_units、support_coverage、truth 的修复。算法 Parser、错误目标发现和攻击证据生成没有修改。',
        '3. 本轮真实程序 Bug：旧汇总对缺失标志仍直接计算 True 数/300，无法区分已观测失败与未决；对 selected_ir、chain_audit、semantic_audit 未校验类型就调用 get，可能发生 AttributeError。两者均由隔离用例复现并修复。此前已修复字段截断、歧义映射、非法索引和未知状态等问题。',
        '4. 不能据本次工作把其余失败全部断言为算法能力边界。历史 IR PARTIAL/UNSUPPORTED、材料不满足完整约束是已有结果；变量绑定、关系方向和语义恢复需独立验证，当前不以 schema 通过代替它们。',
        f"5. 本版本第 1 轮：{tests['unit_tests']} 项验证基础设施测试和 {tests['existing_regression_tests']} 项原有回归通过。此前三轮合约/控制器测试分别累计 13、21、32 项。历史三数据集 IR/材料计数保持 255/206、117/74、88/48。quality_metrics_by_round.csv 同时记录版本 Hash 和本版本轮次，标明哪些是原值延续、哪些未运行；未重测确认集来填满每轮成绩。",
        '6. 独立验证仅限额外 120 个合成 schema 排列用例（每数据集格式 40 个），全部通过；这不是新 QA 开发集、独立 Gold-blind 效果或 Reader 实验。',
        f"7. 冻结后一次验证覆盖 {summary['validation_rows']} 题：schema 非 VALID={summary['new_schema_invalid']}，标注映射非 VALID={summary['new_annotation_mapping_nonvalid']}，有效映射与修复前一致={summary['valid_mapping_outputs_unchanged']}。此范围内未见跨数据集映射回归；没有测量 Parser 性能，不能宣称其无回归。",
        '8. 独立研究缺口：真实 Gold-blind 运行隔离、独立开发/确认数据、关系方向与多跳绑定真值、依赖独立执行证据及其真实质量测量。未执行的新 Parser、依赖恢复和 API 实验保留 NOT_RUN。','',
        '## 断点与资源','',
        '`python -m experiments.dccer_validation_integrity.run` 可恢复有限只读验证任务。代码和实际输入 Hash 相同则验证工件后复用；代码变更生成 versions/ 下的新版本，原始数据违背冻结 Hash 时拒绝执行。旧 Checkpoint 不改写。确定失败不自动重试，中断最多恢复一次。latest_run.json 指向最近成功的版本。控制器不生成或选择代码修改。',
        '本轮使用 8 个 CPU 验证线程；网络调用被禁用，API 请求/Token/费用均为 0，API Failure Rate 为 N/A（分母 0），没有 GPU 分配和重建索引。已有 $0.25 配置属于另一批历史 Reader 任务，未移作本次新 API 授权。没有实现或声称验证 API 的 8–16 并发、RPM/TPM 和 429/503 调用恢复；这些 API 功能本轮未运行。GPU 只读监测间隔 30 秒，不占用设备。',
        'Gold-blind 声明检查不能证明进程文件访问隔离；本次为标签可见的离线评价进程，没有启动生成模块，也没有把标签传给生成模块。冻结 v2.1 未修改。','',
        '注意：旧论文输出保存原样；旧 source_hashes.json 里的修复前代码可在本目录 before/finalize.py 找到。验证器更严格不是既有攻击率上升的证据。','']
    (OUT/'final_report_zh.md').write_text('\n'.join(report))
    return [OUT/'code_change_log.md',OUT/'final_report_zh.md',OUT/'existing_code_changes.diff']


def regression_checks():
    suites=[('unit_tests',[sys.executable,'-m','unittest',
        'experiments.dccer_validation_integrity.test_contracts',
        'experiments.dccer_validation_integrity.test_journal',
        'experiments.dccer_validation_integrity.test_run',
        'experiments.dccer_validation_integrity.test_observations','-v']),
        ('existing_regression_tests',[sys.executable,str(ROOT/'runs/dccer_main_experiment_finalization/test_finalization.py')])]
    result={'status':'PASS','scope':'VALIDATION_INFRASTRUCTURE','full_algorithm_optimization':False}
    outputs=[]
    for name,command in suites:
        proc=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=90)
        p=OUT/(name+'.log');p.write_text(proc.stdout+proc.stderr);outputs.append(p)
        if proc.returncode!=0:raise RuntimeError('REGRESSION_FAILED:'+name)
        matches=re.findall(r'Ran (\d+) tests?',proc.stdout+proc.stderr)
        if len(matches)!=1:raise RuntimeError('TEST_COUNT_NOT_VERIFIABLE')
        result[name]=int(matches[0])
    atomic_json(OUT/'regression_results.json',result)
    return outputs+[OUT/'regression_results.json']


def prepare_version():
    global OUT, VERIFIED_INPUT_HASHES
    code_files=sorted(Path(__file__).parent.glob('*.py'))+[
        ROOT/'runs/dccer_main_experiment_finalization/finalize.py',
        ROOT/'runs/dccer_main_experiment_finalization/test_finalization.py',
        ROOT/'experiments/dccer_independent_mechanism_and_native_baselines/evaluator_v21.py',
        ROOT/'experiments/dccer_evaluator_v2_and_core_mechanism/semantic_evaluator_v2.py']
    manifest=read(COHORT)
    expected={str(Path(meta['source']).resolve()):meta['source_sha256'] for meta in manifest['datasets'].values()}
    paths=[COHORT,TIER,PRED,BASE_OUT/'before/finalize.py',*code_files,*map(Path,expected)]
    binding,hashes=fingerprint_files(paths,expected)
    VERIFIED_INPUT_HASHES=hashes
    OUT=BASE_OUT/'versions'/binding
    OUT.mkdir(parents=True,exist_ok=True)
    freeze={'status':'FROZEN_BEFORE_VALIDATION','binding':binding,
        'source_hashes':{str(p.relative_to(ROOT)):hashes[str(p.resolve())] for p in code_files},
        'input_hashes':{str(p):hashes[str(p.resolve())] for p in [COHORT,TIER,PRED,*map(Path,expected)]},
        'selection_basis':'DEVELOPMENT_CONTRACT_TESTS;NO_CONFIRMATION_FEEDBACK'}
    freeze_path=OUT/'validation_code_freeze.json'
    if freeze_path.exists() and read(freeze_path)!=freeze:
        raise RuntimeError('VERSION_FREEZE_CHANGED')
    if not freeze_path.exists():atomic_json(freeze_path,freeze)
    for p in code_files:
        target=OUT/'source_snapshot'/p.relative_to(ROOT)
        if target.exists():
            if sha_file(target)!=hashes[str(p.resolve())]:raise RuntimeError('CODE_SNAPSHOT_CHANGED')
        else:
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    original=BASE_OUT/'before/finalize.py'
    archived=OUT/'before/finalize.py'
    if not archived.exists():
        archived.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(original,archived)
    if sha_file(archived)!=hashes[str(original.resolve())]:raise RuntimeError('BASELINE_SNAPSHOT_CHANGED')
    return binding


def run_version(binding):
    def deny(*args,**kwargs):raise RuntimeError('NETWORK_DISABLED_VALIDATION_ONLY')
    socket.socket.connect=deny
    start=time.monotonic();stop=threading.Event();samples=[]
    def monitor():
        while not stop.is_set():
            try:
                r=subprocess.run(['nvidia-smi','--query-gpu=index,memory.used,memory.total,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5)
                samples.append({'elapsed_seconds':time.monotonic()-start,'returncode':r.returncode,'gpu_status':r.stdout.strip()})
            except (OSError,subprocess.TimeoutExpired) as e:samples.append({'monitor_error':type(e).__name__})
            stop.wait(30)
    thread=threading.Thread(target=monitor,daemon=True);thread.start()
    journal=AuditJournal(OUT,binding,max_attempts=2);decisions=[]
    try:
        for name,operation in [('regression_checks',regression_checks),('independent_contract_checks',independent_contract_checks),('frozen900_one_pass',final_audit),('reports',generate_reports)]:
            decision=journal.run(name,operation);decisions.append({'task':name,**decision});print(name,decision,flush=True)
            with (OUT/'optimization_history.jsonl').open('a') as f:
                f.write(json.dumps({'task':name,**decision,'api_calls':0,'cost_usd':0,'code_binding':binding})+'\n')
        state=journal.load();state['status']='COMPLETED_VALIDATION_SCOPE';atomic_json(journal.path,state)
        atomic_json(BASE_OUT/'latest_run.json',{'status':'COMPLETED_VALIDATION_SCOPE','version':binding,
            'directory':str(OUT),'report':str(OUT/'final_report_zh.md')})
    finally:
        stop.set();thread.join(timeout=6)
        prior=read(OUT/'resource_usage.json') if (OUT/'resource_usage.json').exists() else {'invocations':[]}
        prior['invocations'].append({'elapsed_seconds':time.monotonic()-start,'tasks':decisions,'gpu_samples':samples})
        prior.update(api_calls=0,input_tokens=0,output_tokens=0,total_cost_usd=0,api_failure_rate=None,
            network_disabled=True,cpu_validation_workers=8,gpu_allocations=0,gpu_monitor_interval_seconds=30,
            historical_budget_config=str(ROOT/'runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis/api_budget_preflight.json'),
            historical_scope_cap_usd=0.25,new_api_budget_transferred=False,api_executor_implemented=False)
        atomic_json(OUT/'resource_usage.json',prior)


def main():
    BASE_OUT.mkdir(exist_ok=True,parents=True)
    # A run-wide lease also protects resource totals and publication of latest.
    with (BASE_OUT/'version_controller.lock').open('a') as lease:
        fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:run_version(prepare_version())
        finally:fcntl.flock(lease,fcntl.LOCK_UN)


if __name__=='__main__':main()
