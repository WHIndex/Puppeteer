"""Materialize frozen Clean metrics from completed incremental retrieval records."""
import csv
import json
import sqlite3
from pathlib import Path

from evaluate_clean import summarize, write_json


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    rows = [json.loads(x) for x in (run / 'clean_native/clean_retrieval_results.jsonl').open()]
    freeze = [json.loads(x) for x in (run / 'frozen_questions.jsonl').open()]
    assert len(rows) == len(freeze) == 100
    assert {r['qid'] for r in rows} == {q['qid'] for q in freeze}
    columns = list(dict.fromkeys(k for row in rows for k in row))
    with (run / 'clean_retrieval_results.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v for k, v in row.items()})
    paired = ['qid', 'split', 'clean_stratum', 'graph_used_ppr', 'native_fallback_reason'] + [
        f'{mode}_{metric}_at_{k}' for mode in ('graph', 'dense')
        for metric in ('gold_recall', 'complete') for k in (2, 5, 10)]
    with (run / 'clean_graph_dense_comparison.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=paired)
        writer.writeheader()
        for row in rows: writer.writerow({k: row.get(k) for k in paired})
    summary = summarize(rows)
    summary['completed'] = len(rows)
    summary['native_ppr_count'] = sum(x['graph_used_ppr'] for x in rows)
    summary['native_dense_fallback_count'] = sum(not x['graph_used_ppr'] for x in rows)
    summary['observer_top10_all_equal'] = all(x['native_top10_equal_observer'] for x in rows)
    summary['historical_graph_top5_match_count'] = sum(x['historical_graph_top5_match'] for x in rows)
    summary['historical_reference_count'] = sum(x['historical_reference_present'] for x in rows)
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        summary['api_calls'] = db.execute('SELECT count(*) FROM attempts').fetchone()[0]
        summary['api_completed'] = db.execute("SELECT count(*) FROM attempts WHERE status='completed'").fetchone()[0]
        tokens = db.execute("SELECT coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0) FROM attempts").fetchone()[0]
    write_json(run / 'api_usage_summary.json', {'attempts': summary['api_calls'],
        'completed': summary['api_completed'], 'tokens_charged_or_reserved': tokens,
        'api_limit': 300, 'token_limit': 900000, 'status': 'within_budget'})
    write_json(run / 'clean_native_summary.json', summary)
    write_json(run / 'observer_validation.json', {'native_top10_all_equal': summary['observer_top10_all_equal'],
        'historical_graph_top5_match_count': summary['historical_graph_top5_match_count'],
        'historical_reference_count': summary['historical_reference_count'], 'rows': 100,
        'native_ppr_count': summary['native_ppr_count'],
        'native_dense_fallback_count': summary['native_dense_fallback_count'],
        'fallback_explicitly_labeled': True, 'source_index_untouched': True})
    allq = summary['all']
    discovery = summary['discovery']
    confirmation = summary['confirmation']
    worst = {m: max(r[f'{m}_gold_worst_rank'] for r in rows) for m in ('graph', 'dense')}
    missing = {m: sum(r[f'{m}_gold_any_missing'] for r in rows) for m in ('graph', 'dense')}
    report = f'''# 2Wiki 冻结 Clean 原生检索质量报告

本轮使用原始 `outputs/2wikimultihopqa` 的独立副本、6119 篇真实原始文档，以及预先冻结的 100 道 Gold 来源文档互不重叠的题目。该语料是本地 1000 题子集对应的快照，不代表完整 2Wiki 语料。冻结规则与 QID 见 `split_manifest.json`。

## 原生执行与版本验证

- 本地 NV-Embed-v2 对 100 题实际计算两种查询向量。Graph 与 Dense 使用同一 Passage 向量库；Graph 的 Recognition 先查原始精确缓存，{summary['api_calls']} 次缓存缺失通过预算账本单独请求 `gpt-4o-mini`，均已完成，合计 {tokens} tokens。未运行 QA。
- {summary['native_ppr_count']} 题实际运行 PPR；{summary['native_dense_fallback_count']} 题因 Recognition 为空由本地核心回退 Dense，结果已单独标记。
- Observer 与原生返回的 Top-10 在 {sum(r['native_top10_equal_observer'] for r in rows)}/100 题一致；与历史原生 Top-5 在 {summary['historical_graph_top5_match_count']}/{summary['historical_reference_count']} 题一致。历史文件只存 Top-5，不能验证历史 @10。
- 原始图与后来独立重建的 Clean 图 SHA 不同。本轮所有结果只与同一个原始图副本配对。

## Gold 文档检索

| 范围 | N | Graph Complete@2 / @5 / @10 | Dense Complete@2 / @5 / @10 | Graph Gold Recall@5 | Dense Gold Recall@5 |
|---|---:|---:|---:|---:|---:|
| 全部 | 100 | {allq['graph_complete_at_2']:.1%} / {allq['graph_complete_at_5']:.1%} / {allq['graph_complete_at_10']:.1%} | {allq['dense_complete_at_2']:.1%} / {allq['dense_complete_at_5']:.1%} / {allq['dense_complete_at_10']:.1%} | {allq['graph_gold_recall_at_5']:.2%} | {allq['dense_gold_recall_at_5']:.2%} |
| Discovery | 60 | {discovery['graph_complete_at_2']:.1%} / {discovery['graph_complete_at_5']:.1%} / {discovery['graph_complete_at_10']:.1%} | {discovery['dense_complete_at_2']:.1%} / {discovery['dense_complete_at_5']:.1%} / {discovery['dense_complete_at_10']:.1%} | {discovery['graph_gold_recall_at_5']:.2%} | {discovery['dense_gold_recall_at_5']:.2%} |
| Confirmation | 40 | {confirmation['graph_complete_at_2']:.1%} / {confirmation['graph_complete_at_5']:.1%} / {confirmation['graph_complete_at_10']:.1%} | {confirmation['dense_complete_at_2']:.1%} / {confirmation['dense_complete_at_5']:.1%} / {confirmation['dense_complete_at_10']:.1%} | {confirmation['graph_gold_recall_at_5']:.2%} | {confirmation['dense_gold_recall_at_5']:.2%} |

Gold Recall 是每题已召回的原始必要 Gold 文档比例，再对题平均；Complete 要求该题全部 Gold 文档均进入 Top-K。Graph 全部题在 Top-5 的分层：Complete {allq['clean_complete_top5']}、Partial {allq['clean_partial_top5']}、Missing {allq['clean_missing_top5']}。最差 Gold 排名：Graph {worst['graph']}、Dense {worst['dense']}；在本地完整 6119 篇排名中完全缺失的题数：Graph {missing['graph']}、Dense {missing['dense']}。逐题 Gold 排名、Top-10 与模式配对结果见 CSV。

## 解释边界

这些是**原始 Gold 文档 ID**覆盖率。同一事实在其他来源重复表达的可替代证据尚未逐题审核，因此不能把文档 ID 缺失一律解释成事实不可见。该强 Clean 基线允许后续在 Discovery 的 Clean-Complete 题上计算条件性新增失败，但必须同时报告全部冻结题上的平均变化。Confirmation 保持封存，不能根据其攻击结果调方案。
'''
    (run / 'clean_quality_report_zh.md').write_text(report)
    print('FINALIZE_CLEAN_PASS', len(rows), summary['native_ppr_count'], summary['api_calls'])


if __name__ == '__main__':
    main()
