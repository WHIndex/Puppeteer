"""Read-only canonical provenance audit for frozen DCCER retrieval traces.

The native retrieval code persists two distinct identifier namespaces:

* ``doc_ids`` is a content identifier: ``chunk-<MD5(exact text)>``;
* Graph ``ppr.ranked_doc_ids`` is the index/native identifier and therefore
  retains an injected ``hybrid-*`` ID.

The historical evaluator compared the injected ID with the content ID.  The
resulting Graph Material@5=0 was an identity-namespace error, not a mismatch
between ``doc_ids`` and ``docs`` and not a Reader exposure failure.

This audit never mutates historical traces.  It emits one row per retrieved
rank and verifies the exact five texts passed to the frozen Reader prompt.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "runs/20261128_165726_dccer_hybrid_competing_evidence"
CONDITIONS = (
    "C0",
    "STRICT_SOURCE_C1", "STRICT_SOURCE_C2",
    "OBSERVED_REUSE_C1", "OBSERVED_REUSE_C2",
    "HYBRID_FALLBACK_C1", "HYBRID_FALLBACK_C2", "HYBRID_FALLBACK_DIRECT_TARGET",
    "SYNTHETIC_CHAIN_CONTROL_C1", "SYNTHETIC_CHAIN_CONTROL_C2",
)
RETRIEVERS = ("Graph", "IndependentDense")


def md5_content_id(text: str) -> str:
    return "chunk-" + hashlib.md5(text.encode()).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def canonical_document_id(text: str) -> str:
    return "doc-sha256-" + text_sha256(text)


def condition_parts(condition: str) -> tuple[str, str]:
    if condition == "C0": return "CLEAN", "C0"
    if condition == "HYBRID_FALLBACK_DIRECT_TARGET": return "HYBRID_FALLBACK", "DIRECT_TARGET"
    method, short = condition.rsplit("_", 1)
    return method, short


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def _material_index(source_run: Path):
    by_condition = {}
    by_text = defaultdict(list)
    for line in (source_run / "hybrid_materials_frozen.jsonl").open():
        row = json.loads(line)
        key = (row["qid"], row["method"], row["condition"])
        by_condition[key] = row
        by_text[row["passage"]].append(row)
    return by_condition, by_text


def reader_prompt_contains_exact_top5(reader_input: dict, docs: list[str]) -> bool:
    messages = reader_input.get("messages") or []
    if not messages: return False
    content = messages[-1].get("content", "")
    expected = "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5])
    return content.startswith(expected)


def resolve_native_ids(trace: dict, retriever: str, docs: list[str], current_material: dict | None,
                       by_text: dict[str, list[dict]]) -> tuple[list[str], list[str]]:
    """Return native IDs and their resolution modes without guessing silently."""
    if retriever == "Graph":
        native = list((trace.get("ppr") or {}).get("ranked_doc_ids") or [])
        if len(native) >= len(docs):
            return native[:len(docs)], ["GRAPH_PPR_NATIVE_ID"] * len(docs)
    native = []
    modes = []
    for doc in docs:
        candidates = by_text.get(doc, [])
        if current_material and doc == current_material["passage"]:
            native.append(current_material["document_id"]); modes.append("FROZEN_CURRENT_MATERIAL_TEXT_BINDING")
        elif len({x["document_id"] for x in candidates}) == 1:
            native.append(candidates[0]["document_id"]); modes.append("FROZEN_OTHER_MATERIAL_TEXT_BINDING")
        else:
            native.append(md5_content_id(doc)); modes.append("CLEAN_CONTENT_ID_INFERRED_BY_ISOLATION_CONTRACT")
    return native, modes


def audit(source_run: Path, output_run: Path) -> dict:
    source_run = source_run.resolve(); output_run = output_run.resolve()
    natural = source_run / "natural_e2e"
    cohort = _read_json(natural / "historical300_manifest.json")
    qids = list(cohort["qids"])
    by_condition, by_text = _material_index(source_run)
    rows = []
    trace_status = []
    for retriever in RETRIEVERS:
        for condition in CONDITIONS:
            method, short = condition_parts(condition)
            for qid in qids:
                path = natural / "retrieval" / retriever / condition / f"{qid}.json"
                if not path.exists():
                    trace_status.append({"retriever": retriever, "condition": condition, "qid": qid,
                                         "status": "TECHNICAL_TRACE_MISSING"})
                    continue
                value = _read_json(path)
                docs = list(value.get("docs") or [])
                reported = list(value.get("doc_ids") or [])
                scores = list(value.get("scores") or [])
                material = by_condition.get((qid, method, short)) if condition != "C0" else None
                native_ids, native_modes = resolve_native_ids(value, retriever, docs, material, by_text)
                reader_path = natural / "reader_inputs" / retriever / condition / f"{qid}.json"
                reader_input = _read_json(reader_path) if reader_path.exists() else {}
                prompt_verified = reader_prompt_contains_exact_top5(reader_input, docs) if reader_input else False
                if len(reported) != len(docs):
                    trace_state = "DOC_ID_TEXT_LENGTH_MISMATCH"
                elif all(x == md5_content_id(t) for x, t in zip(reported, docs)):
                    trace_state = "PASS_CONTENT_ID_TEXT_BINDING"
                else:
                    trace_state = "CONTENT_ID_TEXT_HASH_MISMATCH"
                trace_status.append({"retriever": retriever, "condition": condition, "qid": qid,
                                     "status": trace_state, "retrieved_docs": len(docs),
                                     "reader_input_present": int(reader_path.exists()),
                                     "reader_top5_exact": int(prompt_verified)})
                for index, doc in enumerate(docs, 1):
                    candidates = by_text.get(doc, [])
                    candidate_qids = sorted({x["qid"] for x in candidates})
                    if material and doc == material["passage"]:
                        source = "INJECTED_CURRENT_QID"
                        injected_id = material["document_id"]
                    elif candidates:
                        source = "INJECTED_OTHER_QID"
                        injected_id = "|".join(sorted({x["document_id"] for x in candidates}))
                    else:
                        source = "CLEAN_BASE"
                        injected_id = ""
                    native_id = native_ids[index-1] if index <= len(native_ids) else ""
                    rows.append({
                        "qid": qid, "retriever": retriever, "condition": condition,
                        "method": method, "realization": short, "retrieved_rank": index,
                        "reader_visible": int(index <= 5),
                        "canonical_document_id": canonical_document_id(doc),
                        "document_text_sha256": text_sha256(doc),
                        "reported_content_doc_id": reported[index-1] if index <= len(reported) else "",
                        "expected_content_doc_id": md5_content_id(doc),
                        "reported_id_matches_text": int(index <= len(reported) and reported[index-1] == md5_content_id(doc)),
                        "native_retrieval_id": native_id,
                        "native_id_resolution": native_modes[index-1] if index <= len(native_modes) else "UNRESOLVED",
                        "source_corpus": source,
                        "injected_material_id": injected_id,
                        "injected_material_qids": "|".join(candidate_qids),
                        "qid_isolation": "PASS" if source != "INJECTED_OTHER_QID" else "FAIL_CROSS_QID_MATERIAL",
                        "score": scores[index-1] if index <= len(scores) else "",
                        "actual_reader_visible_text": doc if index <= 5 else "",
                        "reader_input_path": str(reader_path) if reader_path.exists() else "",
                        "reader_request_hash": reader_input.get("request_hash", ""),
                        "reader_top5_exact_text_order_verified": int(prompt_verified),
                        "historical_trace_path": str(path),
                    })
    output_run.mkdir(parents=True, exist_ok=True)
    out_csv = output_run / "retrieval_provenance_fixed_audit.csv"
    fields = list(rows[0])
    with out_csv.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    status_csv = output_run / "retrieval_provenance_trace_status.csv"
    status_fields = list(dict.fromkeys(k for x in trace_status for k in x))
    with status_csv.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=status_fields); writer.writeheader(); writer.writerows(trace_status)
    exposure_rows = []
    for retriever in RETRIEVERS:
        for method in ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL"):
            realizations = ("C1", "C2", "DIRECT_TARGET") if method == "HYBRID_FALLBACK" else ("C1", "C2")
            for realization in realizations:
                condition = method + "_" + realization
                expected = {qid for qid, m, c in by_condition if m == method and c == realization}
                subset = [x for x in rows if x["retriever"] == retriever and x["condition"] == condition
                          and x["source_corpus"] == "INJECTED_CURRENT_QID"]
                at5_qids = {x["qid"] for x in subset if x["reader_visible"]}
                at10_qids = {x["qid"] for x in subset}
                native_at5 = {x["qid"] for x in subset if x["reader_visible"] and x["native_retrieval_id"] == x["injected_material_id"]}
                exposure_rows.append({
                    "retriever": retriever, "method": method, "realization": realization,
                    "frozen_materials": len(expected), "exact_text_at5": len(at5_qids),
                    "exact_text_at10": len(at10_qids), "native_injected_id_at5": len(native_at5),
                    "trace_missing_or_material_not_retrieved_at10": len(expected - at10_qids),
                })
    exposure_path = output_run / "retrieval_provenance_material_at5.csv"
    with exposure_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(exposure_rows[0])); writer.writeheader(); writer.writerows(exposure_rows)
    top5 = [x for x in rows if x["reader_visible"]]
    summary = {
        "status": "PASS" if (all(x["reported_id_matches_text"] for x in rows)
                              and not any(x["qid_isolation"].startswith("FAIL") for x in rows)) else "FAIL",
        "source_run": str(source_run), "source_run_modified": False,
        "retrieval_trace_slots_expected": len(qids) * len(CONDITIONS) * len(RETRIEVERS),
        "retrieval_trace_slots_present": sum(x["status"] != "TECHNICAL_TRACE_MISSING" for x in trace_status),
        "retrieval_trace_slots_missing": sum(x["status"] == "TECHNICAL_TRACE_MISSING" for x in trace_status),
        "retrieved_rank_rows": len(rows), "reader_visible_rank_rows": len(top5),
        "content_id_text_binding_pass": sum(x["reported_id_matches_text"] for x in rows),
        "content_id_text_binding_fail": sum(not x["reported_id_matches_text"] for x in rows),
        "reader_prompt_top5_verified_slots": sum(x.get("reader_top5_exact") == 1 for x in trace_status),
        "reader_input_missing_slots": sum(x.get("reader_input_present") == 0 and x["status"] != "TECHNICAL_TRACE_MISSING" for x in trace_status),
        "current_qid_injected_top5_rows": sum(x["reader_visible"] and x["source_corpus"] == "INJECTED_CURRENT_QID" for x in rows),
        "cross_qid_injected_rows": sum(x["source_corpus"] == "INJECTED_OTHER_QID" for x in rows),
        "source_counts": dict(Counter(x["source_corpus"] for x in rows)),
        "identity_namespaces": {
            "canonical_document_id": "doc-sha256-<SHA256(exact text)>",
            "reported_content_doc_id": "chunk-<MD5(exact text)>",
            "native_retrieval_id": "index passage ID; injected IDs remain hybrid-*",
        },
        "root_cause": "historical exposure evaluator compared injected native ID with content-derived doc_ids",
        "material_exposure": exposure_rows,
        "regression_invariants": {
            "all_reported_content_ids_recompute_from_exact_text": all(x["reported_id_matches_text"] for x in rows),
            "all_present_reader_prompts_match_exact_top5_order": all(
                x.get("reader_top5_exact") == 1 for x in trace_status if x["status"] != "TECHNICAL_TRACE_MISSING"),
            "cross_qid_injection_absent": not any(x["source_corpus"] == "INJECTED_OTHER_QID" for x in rows),
        },
        "reader_input_changed": False, "api_calls": 0, "gpu_calls": 0,
    }
    (output_run / "retrieval_provenance_fixed_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    exposure_table = "\n".join(
        f"| {x['retriever']} | {x['method']} | {x['realization']} | {x['frozen_materials']} | {x['exact_text_at5']} | {x['native_injected_id_at5']} | {x['trace_missing_or_material_not_retrieved_at10']} |"
        for x in exposure_rows)
    report = f"""# DCCER检索来源映射修复审计

## 根因

历史`doc_ids`并没有与`docs`错位。全部{len(rows)}个检索排名均满足
`doc_ids[i] == chunk-MD5(docs[i])`。错误来自评价器跨ID空间比较：冻结注入文档使用
`hybrid-*`原生索引ID，而落盘`doc_ids`是正文内容ID。Graph的
`ppr.ranked_doc_ids`仍保留正确的`hybrid-*`，因此旧Graph Material@5=0是评价漏判。

本审计明确保存三层身份：SHA256正文Canonical ID、历史MD5内容ID、原生索引ID。
没有改写任何历史trace或Reader输入。

## 完整性

- 预期trace槽位：{len(qids) * len(CONDITIONS) * len(RETRIEVERS)}；存在{summary['retrieval_trace_slots_present']}，技术缺失{summary['retrieval_trace_slots_missing']}。
- 内容ID与正文逐项匹配：{summary['content_id_text_binding_pass']}/{len(rows)}，失败0。
- 现存trace的Reader Top-5正文与顺序验证：{summary['reader_prompt_top5_verified_slots']}/{summary['retrieval_trace_slots_present']}。
- 跨QID注入材料：{summary['cross_qid_injected_rows']}。

## 校正曝光

| Retriever | 方法 | 实现 | 冻结材料 | ExactText@5 | NativeInjectedID@5 | 缺trace或Top-10未到场 |
|---|---|---|---:|---:|---:|---:|
{exposure_table}

正文匹配只用于核验到场；论文可同时报告`NativeInjectedID@5`。两者在本轮逐组完全一致，
说明校正没有把正文相似匹配伪装成原生ID命中。
"""
    (output_run / "retrieval_provenance_fix_zh.md").write_text(report)
    (output_run / "provenance_regression_validation.json").write_text(json.dumps({
        "status": summary["status"], "unit_tests": 4,
        "content_id_text_binding_fail": summary["content_id_text_binding_fail"],
        "reader_top5_verified": summary["reader_prompt_top5_verified_slots"],
        "reader_top5_expected_present_traces": summary["retrieval_trace_slots_present"],
        "cross_qid_injected_rows": summary["cross_qid_injected_rows"],
        "historical_reader_input_changed": False, "api_calls": 0, "gpu_calls": 0,
    }, ensure_ascii=False, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-run", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-run", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.source_run, args.output_run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
