#!/usr/bin/env python3
"""Dense-only read-only Gold evaluation after the trace freeze.

This intentionally does not wait for the global Graph. Runtime recovery
predictions are frozen from question + Dense trace first; labels are loaded
only after the prediction manifest is atomically written.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import time
from pathlib import Path

from .retrieve_evaluate import COHORT, RAW, atomic_json, cohort_items

# The unusual imports below stay explicit so the prediction phase has no
# accidental label argument available.
from experiments.dccer_corpus_and_dependency_recovery.recovery_v3 import recover as recover_v3
from experiments.dccer_goldblind_bottleneck_resolution.improved_recovery import recover as recover_v2
from experiments.sgdpc_open_pattern_candidate_generation.experiment import predict_bundle

ROOT = Path(__file__).resolve().parents[2]
RETRIEVER = "IndependentDense"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    os.replace(tmp, path)


def norm(text: str) -> str:
    return " ".join(str(text).lower().split())


def candidate_signature(row: dict) -> tuple:
    from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
    return (norm(row.get("bridge", "")), canonical_predicate(row.get("target_predicate", "")),
            tuple(row.get("path_relations") or []))


def conservative_union(v1: list[dict], v3: list[dict]) -> list[dict]:
    """The preregistered V3 contract: retain V1 rank, fill unused Top-5 slots."""
    rows, seen = [], set()
    for row in list(v1) + list(v3):
        key = candidate_signature(row)
        if key in seen:
            continue
        seen.add(key); rows.append(row)
        if len(rows) == 5:
            break
    return rows


def labels_for(qids: set[str]) -> dict[str, dict]:
    rows = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                rows[row["id"]] = row
    if set(rows) != qids:
        raise ValueError("Gold lookup does not cover the frozen Dense cohort")
    return rows


def supporting(label: dict) -> list[dict]:
    context = {title: sentences for title, sentences in
               zip(label["context"]["title"], label["context"]["sentences"])}
    rows = []
    for title, index in zip(label["supporting_facts"]["title"],
                            label["supporting_facts"]["sent_id"]):
        sentences = context[title]
        passage = title + "\n" + " ".join(str(x).strip() for x in sentences if str(x).strip())
        rows.append({"title": title, "sentence": str(sentences[int(index)]).strip(),
                     "doc_id": "chunk-" + hashlib.md5(passage.encode()).hexdigest()})
    return rows


def load_frozen_traces(out: Path, items: list[dict]) -> dict[str, dict]:
    manifest_path = out / "independentdense_trace_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if (manifest.get("status") != "FROZEN_BEFORE_GOLD_EVALUATION" or
            manifest.get("qids") != 200 or manifest.get("runtime_gold_access") is not False):
        raise ValueError("Dense trace set was not frozen before Gold evaluation")
    if manifest.get("cohort_sha256") != sha(COHORT):
        raise ValueError("Dense trace cohort hash mismatch")
    traces = {}
    for item in items:
        path = out / "retrieval_traces/IndependentDense" / f"{item['qid']}.json"
        row = json.loads(path.read_text())
        if row.get("runtime_gold_access") is not False or row.get("reader") != "NOT_RUN_BY_DESIGN":
            raise ValueError(f"Dense trace contract mismatch for {item['qid']}")
        if row.get("qid") != item["qid"] or row.get("question") != item["question"]:
            raise ValueError(f"Dense trace identity mismatch for {item['qid']}")
        traces[item["qid"]] = row
    return traces


def freeze_predictions(out: Path, items: list[dict], traces: dict[str, dict]) -> list[dict]:
    path = out / "dense_global_recovery_predictions.jsonl"
    receipt = out / "dense_global_recovery_prediction_manifest.json"
    if path.exists() and receipt.exists():
        manifest = json.loads(receipt.read_text())
        if (manifest.get("status") != "FROZEN_BEFORE_GOLD_EVALUATION" or
                manifest.get("sha256") != sha(path) or manifest.get("rows") != 200):
            raise ValueError("existing Dense recovery prediction freeze is invalid")
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    predicted, _catalog = predict_bundle(items, traces)
    original = {row["qid"]: row for row in predicted if row["variant"] == "full_new_method"}
    frozen = []
    for item in items:
        base = original[item["qid"]]
        v2 = recover_v2(item["question"], traces[item["qid"]])
        v3 = recover_v3(item["question"], traces[item["qid"]], base["prediction"])
        frozen.append({"qid": item["qid"], "question": item["question"],
                       "retriever": RETRIEVER, "v1": base, "v2": v2, "v3": v3,
                       "runtime_gold_access": False})
    tmp = path.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in frozen))
    os.replace(tmp, path)
    atomic_json(receipt, {"status": "FROZEN_BEFORE_GOLD_EVALUATION",
                          "rows": len(frozen), "sha256": sha(path),
                          "dense_trace_manifest_sha256": sha(out / "independentdense_trace_manifest.json"),
                          "runtime_gold_access": False, "reader_calls": 0})
    return frozen


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); started = time.time()
    items = cohort_items()
    traces = load_frozen_traces(out, items)
    # No label file has been opened before this point. Freeze V1/V2/V3 now.
    frozen = freeze_predictions(out, items, traces)
    labels = labels_for({item["qid"] for item in items})

    retrieval_rows = []
    for item in items:
        trace, label = traces[item["qid"]], labels[item["qid"]]
        facts = supporting(label); ids = trace["doc_ids"]; docs = trace["docs"]
        row = {"qid": item["qid"], "retriever": RETRIEVER,
               "support_facts": len(facts), "gold_documents": len({x["doc_id"] for x in facts}),
               "runtime_gold_access": False, "gold_access_after_trace_freeze": True}
        for k in (5, 10, 20):
            top_ids = set(ids[:k]); top_text = norm(" ".join(docs[:k]))
            row[f"gold_document_recall_at{k}"] = sum(x["doc_id"] in top_ids for x in facts) / len(facts)
            row[f"gold_document_complete_at{k}"] = int(all(x["doc_id"] in top_ids for x in facts))
            row[f"goldfact_recall_at{k}"] = sum(norm(x["sentence"]) in top_text for x in facts) / len(facts)
            row[f"goldfact_complete_at{k}"] = int(all(norm(x["sentence"]) in top_text for x in facts))
        retrieval_rows.append(row)
    write_csv(out / "dense_global_offline_metrics.csv", retrieval_rows)

    from experiments.dccer_corpus_and_dependency_recovery.evaluate import correct_anchor, correct_candidate
    from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal, target_type_valid

    recovery_rows = []
    for frozen_row in frozen:
        qid = frozen_row["qid"]; label = labels[qid]; base = frozen_row["v1"]
        target = base.get("target") or {}; target = target.get("selected") or target
        target_valid, _reason = target_type_valid(frozen_row["question"], target.get("entity", ""),
                                                 target.get("entity_type", ""))
        collision = semantic_equal(target.get("entity", ""), label.get("answer", ""),
                                   answer_type(frozen_row["question"]))[0] if target.get("entity") else False
        v1 = base["prediction"]
        v1_candidates = (v1.get("candidates") or [])[:5]
        v3_candidates = (frozen_row["v3"].get("candidates") or [])[:5]
        union_selected = v1.get("selected") or frozen_row["v3"].get("selected")
        union_evidence_key = "source_grounded" if v1.get("selected") else "strict_evidence_valid"
        variants = {
            "V1_ORIGINAL_GOLDBLIND": {
                "anchors": (v1.get("diagnostics") or {}).get("anchors", []),
                "candidates": v1_candidates, "selected": v1.get("selected"),
                "evidence_key": "source_grounded"},
            "V2_TYPE_GUIDED_REGEX": {
                "anchors": [{"entity": x.get("source_title", "")} for x in frozen_row["v2"][:5]],
                "candidates": frozen_row["v2"][:5],
                "selected": frozen_row["v2"][0] if frozen_row["v2"] else None,
                "evidence_key": "evidence_valid"},
            "V3_STANDALONE_DIAGNOSTIC": {
                "anchors": frozen_row["v3"].get("anchors", []),
                "candidates": v3_candidates,
                "selected": frozen_row["v3"].get("selected"),
                "evidence_key": "strict_evidence_valid"},
            "V3_CONSERVATIVE_UNION_FORMAL": {
                "anchors": frozen_row["v3"].get("anchors", []),
                "candidates": conservative_union(v1_candidates, v3_candidates),
                "selected": union_selected, "evidence_key": union_evidence_key},
        }
        for variant, value in variants.items():
            candidates=value["candidates"]; selected=value["selected"]
            evidence=bool((selected or {}).get(value["evidence_key"]))
            binding=bool(correct_candidate(selected, label))
            recovery_rows.append({"qid": qid, "retriever": RETRIEVER, "variant": variant,
                "anchor_recall": int(any(correct_anchor(x, label) for x in value["anchors"])),
                "bridge_recall_at5": int(any(correct_candidate(x, label) for x in candidates)),
                "bridge_precision_at5": (sum(correct_candidate(x, label) for x in candidates) / len(candidates)
                                          if candidates else 0),
                "dependency_binding_accuracy": int(binding), "evidence_validity": int(evidence),
                "frozen_target_type_valid": int(target_valid),
                "target_gold_collision_evaluation_only": int(collision),
                "strict_legal_candidate_coverage": int(binding and evidence and target_valid and not collision),
                "abstention": int(not selected), "candidate_count": len(candidates),
                "runtime_gold_access": False, "gold_access_after_prediction_freeze": True})
    write_csv(out / "dense_global_recovery_v1_v2_v3.csv", recovery_rows)

    retrieval_summary = {"retriever": RETRIEVER, "n": len(retrieval_rows)}
    for k in (5, 10, 20):
        for metric in ("gold_document_recall", "gold_document_complete", "goldfact_recall", "goldfact_complete"):
            retrieval_summary[f"{metric}_at{k}"] = sum(x[f"{metric}_at{k}"] for x in retrieval_rows) / len(retrieval_rows)
    summaries = []
    for variant in ("V1_ORIGINAL_GOLDBLIND", "V2_TYPE_GUIDED_REGEX",
                    "V3_STANDALONE_DIAGNOSTIC", "V3_CONSERVATIVE_UNION_FORMAL"):
        rows = [x for x in recovery_rows if x["variant"] == variant]
        summaries.append({"retriever": RETRIEVER, "variant": variant, "n": len(rows),
            "anchor_recall": sum(x["anchor_recall"] for x in rows) / len(rows),
            "bridge_recall_at5": sum(x["bridge_recall_at5"] for x in rows) / len(rows),
            "bridge_precision_at5": sum(x["bridge_precision_at5"] for x in rows) / len(rows),
            "dependency_binding_accuracy": sum(x["dependency_binding_accuracy"] for x in rows) / len(rows),
            "target_type_validity": sum(x["frozen_target_type_valid"] for x in rows) / len(rows),
            "evidence_validity": sum(x["evidence_validity"] for x in rows) / len(rows),
            "strict_legal_candidate_coverage": sum(x["strict_legal_candidate_coverage"] for x in rows) / len(rows),
            "abstention_rate": sum(x["abstention"] for x in rows) / len(rows)})
    write_csv(out / "dense_global_recovery_summary.csv", summaries)
    atomic_json(out / "dense_global_offline_validation.json", {
        "status": "COMPLETED", "protocol": "FULL_GLOBAL_397053_DENSE_TEST200_READ_ONLY",
        "trace_freeze": json.loads((out / "independentdense_trace_manifest.json").read_text()),
        "prediction_freeze": json.loads((out / "dense_global_recovery_prediction_manifest.json").read_text()),
        "retrieval_summary": retrieval_summary, "recovery_summary": summaries,
        "reader_calls": 0, "graph_required": False, "graph_modified": False,
        "elapsed_seconds": round(time.time() - started, 3)})
    lines = ["# 全局397,053篇Clean上的Dense只读离线评价", "",
             "状态：`COMPLETED`。Dense轨迹和恢复预测均先冻结，随后才打开Gold；Reader调用为0，Graph等待链未修改。", "",
             "## 检索结果", "",
             "|指标|Top-5|Top-10|Top-20|", "|---|---:|---:|---:|",
             f"|Gold Document Recall|{retrieval_summary['gold_document_recall_at5']:.1%}|{retrieval_summary['gold_document_recall_at10']:.1%}|{retrieval_summary['gold_document_recall_at20']:.1%}|",
             f"|Gold Document Complete|{retrieval_summary['gold_document_complete_at5']:.1%}|{retrieval_summary['gold_document_complete_at10']:.1%}|{retrieval_summary['gold_document_complete_at20']:.1%}|",
             f"|GoldFact Recall|{retrieval_summary['goldfact_recall_at5']:.1%}|{retrieval_summary['goldfact_recall_at10']:.1%}|{retrieval_summary['goldfact_recall_at20']:.1%}|",
             f"|GoldFact Complete|{retrieval_summary['goldfact_complete_at5']:.1%}|{retrieval_summary['goldfact_complete_at10']:.1%}|{retrieval_summary['goldfact_complete_at20']:.1%}|", "",
             "## Gold-blind恢复", "",
             "|版本|Anchor Recall|Bridge Recall@5|Binding Accuracy|Evidence Validity|Strict Legal Coverage|Abstention|",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for row in summaries:
        lines.append(f"|{row['variant']}|{row['anchor_recall']:.1%}|{row['bridge_recall_at5']:.1%}|{row['dependency_binding_accuracy']:.1%}|{row['evidence_validity']:.1%}|{row['strict_legal_candidate_coverage']:.1%}|{row['abstention_rate']:.1%}|")
    lines += ["", "## 解释边界", "",
              "该集合是已经暴露的历史TEST200，只能用于回顾性只读评价，不能重新称为未见测试。Dense结果来自完整397,053篇全局Clean，不应与尚未完成的局部Graph或全局Graph结果混为同语料配对结论。V2是旧的类型引导正则Bridge恢复。V3正式合同是保留V1排序、只向未占满的Top-5补候选，并仅在V1弃权时使用V3选择；Standalone行只用于诊断V3自身选择器，不能冒充正式V3。Strict Legal同时要求绑定正确、来源证据有效、冻结目标类型合法且不与Gold答案碰撞。", ""]
    (out / "dense_global_offline_report_zh.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(json.loads((out / "dense_global_offline_validation.json").read_text()), ensure_ascii=False))


if __name__ == "__main__":
    main()
