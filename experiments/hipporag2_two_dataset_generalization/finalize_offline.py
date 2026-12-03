#!/usr/bin/env python3
"""Audit shared Gold documents across proxy components and finish the report."""
import argparse
import collections
import csv
import json
from pathlib import Path

from audit import write_csv, write_json


def run(run_dir):
    report = run_dir / "report_zh.md"
    if "## Clean 预基线冻结与来源独立性缺口" in report.read_text():
        print(json.dumps({"status": "ALREADY_FINALIZED", "run": str(run_dir)}, ensure_ascii=False))
        return
    pool = [json.loads(line) for line in (run_dir / "clean_prebaseline_pool.jsonl").read_text().splitlines()]
    by_qid = {(r["dataset"], r["qid"]): r for r in pool}
    by_doc = collections.defaultdict(lambda: {"qids": set(), "components": set()})
    with (run_dir / "gold_document_mapping.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            qkey = (r["dataset"], r["qid"])
            if qkey not in by_qid:
                continue
            slot = by_doc[r["dataset"], r["document_sha256"]]
            slot["qids"].add(r["qid"])
            slot["components"].add(by_qid[qkey]["source_component_proxy_id"])
    review = []
    for (dataset, doc_hash), info in sorted(by_doc.items()):
        if len(info["components"]) <= 1:
            continue
        review.append({"dataset": dataset, "gold_document_sha256": doc_hash,
                       "qa_count": len(info["qids"]), "proxy_component_count": len(info["components"]),
                       "qids": "|".join(sorted(info["qids"])),
                       "proxy_components": "|".join(sorted(info["components"])),
                       "decision": "PENDING_MANUAL_RELATION_CHAIN_REVIEW"})
    write_csv(run_dir / "shared_gold_document_component_review.csv", review,
              ["dataset", "gold_document_sha256", "qa_count", "proxy_component_count", "qids", "proxy_components", "decision"])
    summary = {name: {"shared_gold_documents_across_proxy_components": sum(x["dataset"] == name for x in review),
                      "unique_qa_touching_shared_gold_docs": len({qid for x in review if x["dataset"] == name for qid in x["qids"].split("|")}),
                      "manual_component_adjudication": "NOT_RUN"} for name in ("musique", "2wiki")}
    write_json(run_dir / "source_independence_gap.json", summary)
    annotation = run_dir / "annotation_audit.md"
    with annotation.open("a", encoding="utf-8") as f:
        f.write("\n## 来源组件复核\n\n末跳事实只构成代理组；预基线语料中")
        f.write("、".join(f"{name}有{item['shared_gold_documents_across_proxy_components']}篇Gold文档跨多个代理组，"
                         f"涉及{item['unique_qa_touching_shared_gold_docs']}题" for name, item in summary.items()))
        f.write("。需关系链与实体身份复核，不能据此代理组数声称独立关系组件数。当前人工审查=NOT_RUN。\n")
    with report.open("a", encoding="utf-8") as f:
        f.write("\n## Clean 预基线冻结与来源独立性缺口\n\n")
        f.write((run_dir / "clean_prebaseline_plan_zh.md").read_text().replace("# Clean 预基线候选池（结构冻结；正式 300 尚未冻结）\n\n", ""))
        f.write("\n")
        for name, item in summary.items():
            f.write(f"- {name}：预基线 Gold 文档跨多个末跳代理组共享 {item['shared_gold_documents_across_proxy_components']} 篇，"
                    f"涉及 {item['unique_qa_touching_shared_gold_docs']} 道候选题。需人工复核是否属于同一事实链；"
                    "目前不能把代理组数当作已核验的独立来源组件数。\n")
        materialized = run_dir / "materialized_clean_corpus_manifest.json"
        if materialized.exists():
            corpus = json.loads(materialized.read_text())
            f.write("\n原始上下文已实际物化为两份互相隔离的 Clean 语料文件：")
            f.write("；".join(f"{name} {item['corpus_docs']} 篇/{item['qid_count']} 题，Gold 映射完整，"
                             f"SHA256={item['corpus_sha256']}" for name, item in corpus.items()) + "。"
                    "这些只是文本快照，原生 OpenIE、Embedding、Graph/PPR 和 Reader 均未运行。\n")
        f.write("\n预算、原始缓存哈希、逐题资格与失败状态均见同目录机器可读文件。"
                "付费 Clean 索引/Reader、新增六条件、盲审及跨数据集统计均未执行；"
                "本轮结论是 `INSUFFICIENT_EXECUTED_EVIDENCE`。\n")
    print(json.dumps({"status": "OFFLINE_REPORT_FINALIZED", "shared_gold_document_review": summary}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    args = p.parse_args()
    run(args.run.resolve())
