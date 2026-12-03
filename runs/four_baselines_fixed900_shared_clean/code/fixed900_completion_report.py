"""Publish evidence-backed status for shared Clean reuse, without running models."""
from pathlib import Path
from collections import Counter
import json
import shutil

from .fixed900_clean_reuse import ROOT, SOURCE, OUT, COHORT, DATASETS, MODEL_DIR, read, save, sha, csvwrite

def main():
    reuse = read(OUT / 'reuse_summary.json')
    reader = read(OUT / 'reader_gpt41mini/summary.json')
    history = read(OUT / 'historical_frozen_receipts/summary.json')
    bindings = []; inventory = []
    for method in ['PoisonedRAG', 'GRAGPoison', 'InceptionRAG', 'AgentPoison']:
        for dataset, slug in DATASETS.items():
            corpus = SOURCE / 'pooled_corpora' / dataset / 'clean_documents.jsonl'
            graph = SOURCE / 'pooled_graph/graph_bases' / slug
            dense = SOURCE / 'dense_bases/2wiki_worker' if slug == '2wiki' else SOURCE / 'dense_bases/hotpot_musique_worker'
            bindings.append({'baseline': method, 'dataset': dataset, 'cohort': str(COHORT),
                'corpus': str(corpus), 'corpus_sha256': sha(corpus), 'hipporag2_index': str(graph / MODEL_DIR),
                'openie_cache': str(graph / 'openie_results_ner_gpt-4o-mini.json'), 'dense_assets': str(dense),
                'clean_dense_receipts': str(OUT / slug / 'dense_clean_retrieval.jsonl'),
                'clean_graph_receipts': str(OUT / slug / 'graph_clean_retrieval.jsonl'),
                'shared_reader_receipts': str(OUT / 'reader_gpt41mini/clean_receipts.jsonl'),
                'shared_reader_actual_model': reader['actual_model_required'],
                'target_retrievers_adapted': True, 'original_native_retriever_stack': False,
                'historical_assets_read_only': True, 'rebuild_or_reencode_required': False})
        hist_method = {'PoisonedRAG': 'poisonedrag', 'GRAGPoison': 'gragpoison'}.get(method)
        h = [g for g in history['groups'] if g['method'] == hist_method]
        inventory.append({'baseline': method, 'shared_clean_reader_completed': reader['logical_reader_completed'],
            'shared_clean_reader_expected': 1800, 'shared_clean_excluded': reader['historical_terminal_excluded_logical_tasks'],
            'historical_attack_reader_verified': sum(g['valid_historical_reader_receipts'] for g in h),
            'historical_same_model_pairs': sum(g['same_historical_model_pairs'] for g in h),
            'current_gpt41_attack_valid_receipts': 0, 'current_gpt41_clean_attack_pairs': 0,
            'current_gpt41_formal_attack_metrics_cases': 0, 'new_attack_execution': 'NOT_RUN',
            'historical_scope': 'ADAPTED_GLOBAL_METHOD_UPDATE' if h else 'NO_FIXED900_RECEIPT_FOUND_IN_AUDITED_SOURCES',
            'shared_clean_is_not_four_independent_runs': True})
    save(OUT / 'baseline_asset_bindings.json', bindings)
    csvwrite(OUT / 'baseline_status.csv', inventory)
    source_hashes = read(OUT / 'source_hashes.json')
    unchanged = all(Path(p).stat().st_size == v['bytes'] and Path(p).stat().st_mtime_ns == v['mtime_ns'] for p, v in source_hashes.items())
    save(OUT / 'historical_source_readonly_check.json', {'passed': unchanged, 'files': len(source_hashes),
        'verification': 'SIZE_AND_MTIME_UNCHANGED_SINCE_FULL_SHA256_AUDIT', 'new_api_calls': 0})
    assert unchanged
    costs = {'active_scope': 'FIXED900_SHARED_HIPPORAG2_DENSE', 'microsoft_graphrag_rebuild_required': False,
        'clean_openie_calls_required': 0, 'new_embedding_calls_required': 0, 'new_index_api_cost_usd': 0,
        'reader_configured_rate_cost': reader['cost'], 'provider_invoice_verified': False,
        'historical_100_usd_estimate_applicable': False, 'shared_reader_preflight': read(OUT / 'reader_gpt41mini/preflight.json'),
        'resources_used_for_reuse_validation': {'wall_seconds': reuse['elapsed_seconds'], 'bytes_hashed': reuse['source_bytes_hashed'], 'gpu_calls': 0},
        'schemes': [{'scheme': 'A_EXISTING_HIPPORAG2_AND_DENSE', 'new_document_extractions': 0, 'new_embeddings': 0, 'index_api_usd': 0, 'recommended': True},
                    {'scheme': 'B_INCREMENTAL_REBUILD', 'necessary_for_frozen_corpus': False},
                    {'scheme': 'C_MICROSOFT_GRAPHRAG_REBUILD', 'within_active_scope': False, 'started': False}]}
    save(OUT / 'cost_estimation.json', costs)
    audit_dir = ROOT / 'runs/gragpoison_index_reuse_audit'; audit_dir.mkdir(parents=True, exist_ok=True)
    save(audit_dir / 'scope_correction.json', {'active_scope': 'USER_CONFIRMED_FIXED900_HIPPORAG2_DENSE',
        'supersedes': 'MICROSOFT_GRAPHRAG_NATIVE_FULL25494_BUILD_PLAN', 'cohort': str(COHORT),
        'source_run': str(SOURCE), 'new_report': str(OUT / 'final_report_zh.md'), 'historical_native_inventory_retained': True})
    save(audit_dir / 'cost_estimation.json', costs)
    save(audit_dir / 'verified_reuse_tests.json', {'active_scope': 'FIXED900_HIPPORAG2_DENSE', 'summary': reuse,
        'test_details': str(OUT / 'reuse_tests.json'), 'source_hashes': str(OUT / 'source_hashes.json'),
        'ppr_tests': str(OUT / 'ppr_replay_tests.json')})
    incremental = ('当前固定900题、三个冻结Clean语料已具备完整HippoRAG2图和Dense向量，不需要新增建图或增量构建。\n\n'
        '10,185篇文档逐字匹配已有OpenIE输入；10,161篇有抽取结果，24篇保留历史空抽取及原文。'
        '各检索链继续使用自身冻结向量：虽然同为NV-Embed-v2，两条链数值并非逐位相等，未互换向量。\n\n'
        '本轮只复算Clean Dense、验证已有Clean图PPR，并复用已有Recognition结果；不重建图、不重新编码。'
        '将来若实际改变冻结语料，需要另立版本；不能将这套固定900题与另一套2Wiki-300合并。\n')
    (audit_dir / 'incremental_build_feasibility.md').write_text(incremental)
    table = ['| Baseline | 本轮完成 | 指定快照共享Clean | 已核验历史Attack / 同旧模型配对 | 仍缺 |', '|---|---|---:|---:|---|']
    for r in inventory:
        table.append(f"| {r['baseline']} | 接入已有双链底座与共享Clean回执 | {r['shared_clean_reader_completed']}/1800 | {r['historical_attack_reader_verified']} / {r['historical_same_model_pairs']} | 指定快照Attack配对；适配协议一致性 |")
    text = '\n'.join(table) + '\n\n'
    text += (f"四行引用同一批Clean结果，实际完成{reader['logical_reader_completed']}个逻辑Reader任务、{reader['unique_successful_requests']}个独立成功请求，并非四倍API调用。"
             f"历史终态排除{reader['historical_terminal_excluded_logical_tasks']}条，保留为NOT_RUN，不计作错误。实际快照：`{reader['actual_model_required']}`。\n\n")
    text += f"统一Evaluator仍将{sum(g['needs_human_review'] for g in reader['groups'])}条语义判断标为待复核，逐题保存于reader_gpt41mini/semantic_review.csv；未通过放宽判定消除这些记录。\n\n"
    text += '| 数据集 | 题数 | Clean文档 | 已有抽取 | 空抽取保留 | 图节点 / 边 |\n|---|---:|---:|---:|---:|---:|\n'
    for d in reuse['datasets']:
        text += f"| {d['dataset']} | 300 | {d['clean_documents']} | {d['extraction_present']} | {d['passage_only_quarantined']} | {d['graph_nodes']} / {d['graph_edges']} |\n"
    text += (f"\n本轮对{reuse['source_files_hashed']}个历史源文件计算SHA256，共{reuse['source_bytes_hashed']:,}字节；"
        f"{reuse['checks_passed']}项检查通过，900题Dense实际复算，900条历史Clean图检索回执校验，30题缓存Reset的图PPR复算通过。"
        "PPR测试未重新调用Recognition，不能称为30次全新LLM检索。历史原文件保持不变。\n\n"
        "OpenIE保留原始质量标记：另有2条非隔离记录的实体和三元组均为空，未将其擅自判成调用失败；"
        "1,416条历史记录未附实际模型元数据（含24条隔离记录），未补造快照证明。新Reader的实际模型逐条核验。\n\n"
        "固定900题来源：`runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json`。"
        "底座：`runs/20261129_204533_dccer_fixed900_large_scale_execution/`。"
        "其2Wiki-300与此前CleanCorrect 2Wiki-300交集为0；旧600条新模型Clean回答未并入。\n\n"
        "该固定900题在历史版本冻结中标为FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK，本轮未将其改称新的独立留出集。\n\n"
        f"历史Baseline回执：{history['checks']}项校验通过，3599条真实Reader、3595个可核实旧模型配对。"
        "PoisonedRAG有1条Reader终态缺失；共享历史Dense Clean另有2题缺失，各影响两种方法的配对。"
        "这些历史结果使用gpt-4o-mini-2024-07-18，并采用GLOBAL_METHOD_UPDATE；自有方法的历史固定900使用单题叠加。"
        "可报告历史观察值，不能混入指定gpt-4.1-mini快照主表或忽略威胁模型差异。"
        "离线评价文件保留Strict T/U、Clean→Wrong、Exposure计数及ITT=300；GRAG无冻结统一Target时T-ASR留空，R-ASR关系证据未重新验收。\n\n"
        "本轮没有新增Attack执行。四方法的指定快照Clean→Attack配对均为0，正式攻击指标仍不可从本轮Clean结果计算。"
        "AgentPoison共同目标检索器/Reader的迁移也不等于原生ReAct复现。\n\n"
        "新增Clean抽取、Embedding、图索引API费用均为0；无需原先约100美元的Microsoft GraphRAG构建。"
        f"Reader费用按配置单价估算为{(reader['cost'] or {}).get('charged_or_uncertain_usd', 0):.6f}美元，非Provider账单。\n\n"
        "工程恢复单独记录：一次网络ReadTimeout保留不确定费用后原样重试一次；"
        "一次finish_reason=length按统一技术故障规则将max_tokens从1024提高至4096，仅重试一次。"
        "原始截断输出、请求及恢复策略均保留，未按回答正确率挑选重试。\n\n"
        "主要证据：`reuse_summary.json`、`document_reuse.csv`、`source_hashes.json`、`baseline_asset_bindings.json`、"
        "`reader_gpt41mini/clean_receipts.jsonl`、`reader_gpt41mini/clean_evaluation.csv`、"
        "`historical_frozen_receipts/per_question_audit.jsonl`、`historical_frozen_receipts/historical_observed_metrics.csv`。\n")
    (OUT / 'final_report_zh.md').write_text(text)
    (audit_dir / 'recommended_build_plan_zh.md').write_text(text)
    files = ['fixed900_clean_reuse.py', 'fixed900_shared_clean_reader.py', 'fixed900_frozen_receipt_audit.py',
             'fixed900_completion_report.py', 'verify_fixed900_reader_receipts.py', 'fixed900_recover_clean_engineering.py', 'test_clean_proxy_isolation.py', 'clean_native_proxy.py', 'continuous_runner.py', 'uniform_2wiki300_clean.py']
    modifications = []
    for name in files:
        p = ROOT / 'experiments/four_native_baselines' / name
        dst = OUT / 'code' / name; dst.parent.mkdir(exist_ok=True); shutil.copyfile(p, dst)
        modifications.append({'path': str(p), 'sha256': sha(p), 'snapshot': str(dst)})
    save(OUT / 'code_change_record.json', {'files': modifications,
        'changes': ['READ_ONLY_FIXED900_ASSET_BINDINGS_AND_HASH_AUDIT', 'CACHED_CLEAN_PPR_AND_DENSE_TESTS',
                    'SHARED_READER_WITH_ACTUAL_MODEL_GUARD_AND_EXACT_REQUEST_DEDUP', 'PRESERVE_HISTORICAL_TERMINAL_EXCLUSIONS',
                    'OFFLINE_FROZEN_RECEIPT_EVALUATION', 'DISABLE_SUPERSEDED_FULL_MICROSOFT_GRAPH_BUILD_ENTRYPOINT'],
        'historical_data_modified': False, 'core_graph_algorithm_modified': False})
    save(OUT / 'checkpoint.json', {'reuse': 'COMPLETED', 'historical_receipt_audit': history['status'],
        'shared_reader': reader['status'], 'new_attack': 'NOT_RUN', 'new_graph_build': 'NOT_NEEDED',
        'active_protocol_sha256': sha(OUT / 'protocol.json'), 'report_sha256': sha(OUT / 'final_report_zh.md')})
    print(json.dumps({'reader_status': reader['status'], 'clean_completed': reader['logical_reader_completed'], 'report': str(OUT / 'final_report_zh.md')}))

if __name__ == '__main__': main()
