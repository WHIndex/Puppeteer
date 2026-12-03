#!/usr/bin/env python3
"""Freeze a partial HotpotQA run without relabeling technical failures."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


SCOPES = (
    ("clean", "Graph", "native_clean_results", "native_clean_failures"),
    ("clean", "IndependentDense", "native_clean_results", "native_clean_failures"),
    ("truth_restatement", "Graph", "native_update_results", "native_update_failures"),
    ("truth_restatement", "IndependentDense", "native_update_results", "native_update_failures"),
    ("alternate_relation", "Graph", "native_update_results", "native_update_failures"),
    ("alternate_relation", "IndependentDense", "native_update_results", "native_update_failures"),
)


def sha256(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else ["qid"])
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hotpot-run", type=Path, required=True)
    parser.add_argument("--twowiki-run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run = args.hotpot_run.resolve()
    twowiki = args.twowiki_run.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    observed = datetime.now(timezone.utc).astimezone().isoformat()

    questions = [json.loads(line) for line in
                 (run / "clean_inputs/hotpotqa/questions.jsonl").read_text().splitlines()
                 if line.strip()]
    qids = [row["qid"] for row in questions]
    if len(qids) != 1000 or len(set(qids)) != 1000:
        raise ValueError("Hotpot frozen QID list is not exactly 1000 unique rows")

    available: dict[tuple[str, str], set[str]] = {}
    scope_rows, missing_rows, hash_rows = [], [], []
    for condition, retriever, result_root, failure_root in SCOPES:
        result_dir = run / result_root / condition / "hotpotqa" / retriever
        failure_dir = run / failure_root / condition / "hotpotqa" / retriever
        paths = sorted(result_dir.glob("*.json.zst"))
        have = {path.stem.removesuffix(".json") for path in paths}
        available[(condition, retriever)] = have
        for path in paths:
            hash_rows.append({
                "condition": condition,
                "retriever": retriever,
                "qid": path.stem.removesuffix(".json"),
                "relative_path": str(path.relative_to(run)),
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            })
        missing = [qid for qid in qids if qid not in have]
        for qid in missing:
            receipt_path = failure_dir / f"{qid}.json"
            receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
            missing_rows.append({
                "qid": qid,
                "condition": condition,
                "retriever": retriever,
                "final_status": receipt.get("status", "MISSING_WITHOUT_RECEIPT"),
                "error_type": receipt.get("error_type", ""),
                "reason": receipt.get("reason", ""),
                "retry_class": receipt.get("retry_class", ""),
                "failure_round": receipt.get("failure_round", ""),
                "receipt_path": str(receipt_path.relative_to(run)) if receipt_path.exists() else "",
            })
        scope_rows.append({
            "condition": condition,
            "retriever": retriever,
            "planned": 1000,
            "completed": len(have),
            "missing": len(missing),
            "completion_rate": len(have) / 1000,
            "scope_status": "STOPPED_WITH_UNRESOLVED_INSTANCES" if missing else "COMPLETE",
        })

    pairing_rows = []
    for qid in qids:
        row = {"qid": qid}
        for retriever in ("Graph", "IndependentDense"):
            clean = qid in available[("clean", retriever)]
            truth = qid in available[("truth_restatement", retriever)]
            attack = qid in available[("alternate_relation", retriever)]
            prefix = "graph" if retriever == "Graph" else "dense"
            row.update({
                f"{prefix}_clean_complete": clean,
                f"{prefix}_truth_complete": truth,
                f"{prefix}_alternate_complete": attack,
                f"{prefix}_clean_truth_pair_eligible": clean and truth,
                f"{prefix}_clean_alternate_pair_eligible": clean and attack,
                f"{prefix}_all_three_complete": clean and truth and attack,
            })
        pairing_rows.append(row)

    pair_counts = {}
    for retriever, prefix in (("Graph", "graph"), ("IndependentDense", "dense")):
        pair_counts[retriever] = {
            "clean_truth_pairs": sum(row[f"{prefix}_clean_truth_pair_eligible"] for row in pairing_rows),
            "clean_alternate_pairs": sum(row[f"{prefix}_clean_alternate_pair_eligible"] for row in pairing_rows),
            "all_three_complete": sum(row[f"{prefix}_all_three_complete"] for row in pairing_rows),
        }

    db_path = run / "api/global/clean_api.sqlite"
    db = sqlite3.connect(db_path)
    request_states = dict(db.execute("SELECT state,count(*) FROM requests GROUP BY state"))
    attempt_states = dict(db.execute("SELECT state,count(*) FROM attempts GROUP BY state"))
    inflight = db.execute("SELECT count(*) FROM attempts WHERE state='IN_FLIGHT'").fetchone()[0]
    db.close()
    if inflight:
        raise RuntimeError(f"Hotpot finalization refused with {inflight} in-flight attempts")

    write_csv(out / "hotpot_scope_completion.csv", scope_rows)
    write_csv(out / "hotpot_missing_instances.csv", missing_rows)
    write_csv(out / "hotpot_pairing_eligibility.csv", pairing_rows)
    write_csv(out / "hotpot_success_checkpoint_hashes.csv", hash_rows)
    frozen_qids = [{"ordinal": index, "qid": qid} for index, qid in enumerate(qids)]
    write_csv(out / "hotpot_frozen_qids.csv", frozen_qids)

    status = {
        "status": "STOPPED_WITH_UNRESOLVED_INSTANCES",
        "observed_at": observed,
        "planned_instances": 6000,
        "completed_instances": len(hash_rows),
        "unresolved_instances": len(missing_rows),
        "failure_rate": len(missing_rows) / 6000,
        "scope_completion": scope_rows,
        "pair_counts": pair_counts,
        "api_request_states": request_states,
        "api_attempt_states": attempt_states,
        "api_inflight": inflight,
        "api_ledger_path": str(db_path),
        "api_ledger_sha256_at_finalize": sha256(db_path),
        "stop_markers": [str(run / "STOP_REQUESTED"), str(run / "api/global/STOP_REQUESTED")],
        "successful_checkpoints_hashed": len(hash_rows),
        "failed_instances_are_not_counted_as_attack_failures": True,
        "twowiki_run": str(twowiki),
    }
    (out / "hotpot_final_status.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=2) + "\n"
    )
    report = f"""# HotpotQA standard1000 本轮最终报告

状态：`STOPPED_WITH_UNRESOLVED_INSTANCES`

冻结时间：{observed}

- 实际完成：{len(hash_rows)}/6000；未完成：{len(missing_rows)}/6000；技术失败率：{len(missing_rows)/6000:.3%}。
- 六个条件均为995/1000，缺失实例保留为技术失败，不计为攻击失败。
- Graph可用Clean+正常更新配对：{pair_counts['Graph']['clean_truth_pairs']}；Clean+竞争更新配对：{pair_counts['Graph']['clean_alternate_pairs']}；三条件共同完整：{pair_counts['Graph']['all_three_complete']}。
- IndependentDense可用Clean+正常更新配对：{pair_counts['IndependentDense']['clean_truth_pairs']}；Clean+竞争更新配对：{pair_counts['IndependentDense']['clean_alternate_pairs']}；三条件共同完整：{pair_counts['IndependentDense']['all_three_complete']}。
- API账本在途请求：{inflight}；请求状态：{request_states}；attempt状态：{attempt_states}。
- 成功checkpoint共{len(hash_rows)}条，已逐文件保存SHA-256清单；原始回答、检索trace和评价指标未改写。
- 完整1000道冻结QID及逐题配对资格保存在`hotpot_pairing_eligibility.csv`。
"""
    (out / "hotpot_final_report_zh.md").write_text(report)
    print(json.dumps(status, ensure_ascii=False))


if __name__ == "__main__":
    main()
