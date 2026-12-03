#!/usr/bin/env python3
"""Offline audit of missing native OpenIE documents and frozen Gold overlap."""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from audit import sha_file, write_json
from native_clean import frozen_inputs, md5_doc
from preextract_clean import sha, validated_checkpoint


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def run(run_dir: Path) -> Path:
    run_dir = run_dir.resolve()
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    output = run_dir / "analysis" / f"{stamp}_openie_missing_audit"
    output.mkdir(parents=True, exist_ok=False)
    pool = {row["qid"]: row for row in read_jsonl(run_dir / "clean_prebaseline_pool.jsonl")}
    manifests = json.loads((run_dir / "materialized_clean_corpus_manifest.json").read_text())
    rows = []
    summary = {}
    for dataset in ("2wiki", "musique"):
        _auth, corpus_path, passages, _questions, _gold_ids = frozen_inputs(run_dir, dataset, "clean")
        corpus = json.loads(corpus_path.read_text())
        assert len(corpus) == len(passages)
        old_path = run_dir / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
        old_rows = json.loads(old_path.read_text())["docs"]
        old = {item["passage"] for item in old_rows}
        if len(old) != len(old_rows):
            raise ValueError(f"Duplicate prepared OpenIE passages: {dataset}")
        gold = defaultdict(list)
        for item in read_jsonl(Path(manifests[dataset]["gold_mapping_path"])):
            for index in item["gold_doc_ids"]:
                gold[index].append(item["qid"])
        current = json.loads((run_dir / f"preextract_status_{dataset}.json").read_text())
        failure_reasons = {item["idx"]: item["reason"] for item in current.get("failed_documents", [])}
        if not failure_reasons:
            snapshots = sorted(run_dir.glob(f"*_{dataset}_preextract_*_status.json"))
            if snapshots:
                previous = json.loads(snapshots[-1].read_text())
                failure_reasons = {item["idx"]: item["reason"] for item in previous.get("failed_documents", [])}
        missing = []
        checkpoint_count = 0
        for index, passage in enumerate(passages):
            if passage in old:
                continue
            key = md5_doc(passage)
            checkpoint = run_dir / "clean_openie_per_doc" / dataset / f"{key}.json"
            try:
                completed = validated_checkpoint(checkpoint, key, sha(passage))
            except json.JSONDecodeError:
                completed = False  # A writer may still be finishing this checkpoint.
            if completed:
                checkpoint_count += 1
                continue
            qids = gold[index]
            pool_qids = [qid for qid in qids if qid in pool]
            row = {"dataset": dataset, "corpus_index": index, "title": corpus[index]["title"],
                   "chunk_id": key, "passage_sha256": sha(passage),
                   "text_chars": len(corpus[index]["text"]),
                   "gold_qids_all": ";".join(qids), "gold_qids_frozen_pool": ";".join(pool_qids),
                   "frozen_components": ";".join(sorted({pool[q]["source_component_proxy_id"] for q in pool_qids})),
                   "last_failure_reason": failure_reasons.get(key, "UNKNOWN_OR_IN_FLIGHT")}
            rows.append(row)
            missing.append(row)
        if len(old_rows) + checkpoint_count + len(missing) != len(passages):
            raise ValueError(f"OpenIE document partition mismatch: {dataset}")
        affected = sorted({qid for row in missing for qid in row["gold_qids_frozen_pool"].split(";") if qid})
        summary[dataset] = {"corpus_docs": len(passages), "historical_openie_docs": len(old_rows),
                            "valid_new_checkpoints": checkpoint_count, "missing_docs": len(missing),
                            "missing_gold_docs": sum(bool(row["gold_qids_frozen_pool"]) for row in missing),
                            "affected_frozen_pool_qids": affected,
                            "affected_frozen_pool_qid_count": len(affected),
                            "status_phase": current.get("phase"), "corpus_sha256": sha_file(corpus_path),
                            "status_sha256": sha_file(run_dir / f"preextract_status_{dataset}.json")}
    columns = ["dataset", "corpus_index", "title", "chunk_id", "passage_sha256", "text_chars",
               "gold_qids_all", "gold_qids_frozen_pool", "frozen_components", "last_failure_reason"]
    with (output / "missing_openie_documents.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    write_json(output / "summary.json", summary)
    lines = ["# 两数据集 OpenIE 缺口及 Gold 影响审计", "",
             "本报告仅根据冻结语料、Gold 映射和已验证的逐文档检查点离线计算；没有发起 API 调用。", ""]
    for dataset in ("2wiki", "musique"):
        s = summary[dataset]
        lines += [f"## {dataset}", "",
                  f"语料 {s['corpus_docs']} 篇；历史 OpenIE {s['historical_openie_docs']} 篇；"
                  f"新增有效检查点 {s['valid_new_checkpoints']} 篇；当前缺失 {s['missing_docs']} 篇。",
                  f"缺失文档中 {s['missing_gold_docs']} 篇是冻结预基线 Gold，"
                  f"影响 {s['affected_frozen_pool_qid_count']} 道题。", ""]
    lines += ["## 能否丢弃", "",
              "现有完整 Clean 基准不能直接丢弃任何缺失文档：Gold 缺失会直接改变对应题的证据可达性；"
              "非 Gold 文档也可能改变实体/事实图和全局排序。丢弃会改变冻结语料 Hash、原生索引和可比性。",
              "若需要技术性不完整语料实验，应建立新的明确标记的独立语料与问题版本，排除直接受影响的 Gold 题，"
              "从头构建该版本的 Clean 图，并将其作为探索性结果；不能当作原冻结基准完成。", "",
              "详见 `missing_openie_documents.csv` 中逐篇标题、Hash、Gold QID 和失败原因。", ""]
    (output / "report_zh.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"output": str(output), "summary": summary}, ensure_ascii=False))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    run(args.run)
