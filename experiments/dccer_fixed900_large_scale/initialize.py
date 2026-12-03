from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import sqlite3
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
FIXED_MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
FIXED_MANIFEST_SHA256 = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
TIER_MANIFEST = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv"
TIER_MANIFEST_SHA256 = "1e6736bcb4b8a8f43175fdc301813567a5527f8004c7128c7473ddc18e446208"
SEED = "DCCER-INDEPENDENT-TEST-v1-20261129"

DATASETS = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def git_head() -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=False
    )
    return proc.stdout.strip() if proc.returncode == 0 else "UNAVAILABLE"


def code_freeze() -> dict[str, Any]:
    roots = [
        ROOT / "experiments/dccer_material_tier_evaluation",
        ROOT / "experiments/dccer_material_tier_study",
        ROOT / "experiments/dccer_retriever_exposure_prep",
        ROOT / "experiments/dccer_structural_plan_selection_v5",
    ]
    files: dict[str, str] = {}
    for base in roots:
        for path in sorted(base.rglob("*.py")):
            files[str(path.relative_to(ROOT))] = sha256_path(path)
    files[str(TIER_MANIFEST.relative_to(ROOT))] = sha256_path(TIER_MANIFEST)
    aggregate = hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {"git_head": git_head(), "files": files, "aggregate_sha256": aggregate}


def iter_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def dataset_qid(item: dict[str, Any]) -> str:
    return str(item.get("qid") or item.get("id") or item.get("_id") or "")


def source_type(dataset: str, item: dict[str, Any]) -> str:
    if dataset == "2WikiMultiHopQA":
        return str(item.get("type") or "UNKNOWN")
    if dataset == "HotpotQA":
        return str(item.get("type") or "UNKNOWN")
    qid = dataset_qid(item)
    prefix = qid.split("__", 1)[0]
    return prefix if prefix.endswith("hop") else "UNKNOWN"


def known_exposure_sources() -> list[Path]:
    candidates = [
        FIXED_MANIFEST,
        ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json",
        ROOT / "runs/20261129_190810_dccer_v5_review_reader_prep/v5_27_cases_for_chatgpt_review.jsonl",
    ]
    # Only small selection/preregistration manifests are inspected. Result tables are
    # deliberately excluded to prevent outcome-based selection.
    for path in (ROOT / "runs").glob("*/**/*manifest*.json"):
        try:
            if path.stat().st_size <= 20 * 1024 * 1024:
                candidates.append(path)
        except FileNotFoundError:
            pass
    for pattern in ("*prereg*.json", "*selection*.json", "*sample_manifest*.csv"):
        for path in (ROOT / "runs").glob(f"*/**/{pattern}"):
            try:
                if path.stat().st_size <= 20 * 1024 * 1024:
                    candidates.append(path)
            except FileNotFoundError:
                pass
    return sorted(set(p.resolve() for p in candidates if p.exists()))


def collect_qids(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key.lower() in {"qid", "question_id", "id"} and isinstance(value, (str, int)):
                value_s = str(value)
                if value_s and len(value_s) <= 128:
                    out.add(value_s)
            else:
                collect_qids(value, out)
    elif isinstance(obj, list):
        for value in obj:
            collect_qids(value, out)


def collect_exposed_qids() -> tuple[set[str], list[dict[str, Any]]]:
    exposed: set[str] = set()
    receipts: list[dict[str, Any]] = []
    for path in known_exposure_sources():
        before = len(exposed)
        try:
            if path.suffix == ".csv":
                with path.open(encoding="utf-8", newline="") as fh:
                    for row in csv.DictReader(fh):
                        qid = str(row.get("qid") or row.get("question_id") or row.get("id") or "")
                        if qid:
                            exposed.add(qid)
            else:
                payload = json.loads(path.read_text(encoding="utf-8"))
                collect_qids(payload, exposed)
            receipts.append(
                {
                    "path": str(path.relative_to(ROOT)),
                    "sha256": sha256_path(path),
                    "new_qids": len(exposed) - before,
                }
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, csv.Error) as exc:
            receipts.append({"path": str(path), "error": type(exc).__name__, "new_qids": 0})
    return exposed, receipts


def proportional_quotas(counts: Counter[str], total: int) -> dict[str, int]:
    n = sum(counts.values())
    if n < total:
        raise RuntimeError(f"Only {n} eligible examples for requested {total}")
    exact = {k: total * v / n for k, v in counts.items()}
    quota = {k: int(v) for k, v in exact.items()}
    left = total - sum(quota.values())
    for key in sorted(counts, key=lambda k: (-(exact[k] - quota[k]), k))[:left]:
        quota[key] += 1
    return quota


def freeze_independent_test(out: Path, freeze: dict[str, Any]) -> dict[str, Any]:
    manifest_path = out / "independent_test_manifest.json"
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        # Repair the first initializer's ambiguous embedded pre-rewrite digest
        # without changing any selected QID or order.
        existing.pop("manifest_sha256", None)
        atomic_json(manifest_path, existing)
        digest = sha256_path(manifest_path)
        (out / "independent_test_manifest.sha256").write_text(
            f"{digest}  independent_test_manifest.json\n", encoding="utf-8"
        )
        return {**existing, "manifest_sha256": digest}
    exposed, exposure_receipts = collect_exposed_qids()
    selected_by_dataset: dict[str, Any] = {}
    for dataset, source in DATASETS.items():
        eligible: dict[str, list[dict[str, str]]] = defaultdict(list)
        for item in iter_jsonl(source):
            qid = dataset_qid(item)
            question = str(item.get("question") or "")
            if not qid or not question or qid in exposed:
                continue
            item_type = source_type(dataset, item)
            rank = hashlib.sha256(f"{SEED}\0{dataset}\0{qid}".encode()).hexdigest()
            eligible[item_type].append(
                {"qid": qid, "question": question, "question_type": item_type, "selection_rank": rank}
            )
        counts = Counter({k: len(v) for k, v in eligible.items()})
        quotas = proportional_quotas(counts, 100)
        chosen: list[dict[str, str]] = []
        for item_type, quota in quotas.items():
            chosen.extend(sorted(eligible[item_type], key=lambda x: x["selection_rank"])[:quota])
        chosen.sort(key=lambda x: x["selection_rank"])
        for order, item in enumerate(chosen):
            item["manifest_order"] = order
        selected_by_dataset[dataset] = {
            "source": str(source.relative_to(ROOT)),
            "source_sha256": sha256_path(source),
            "eligible_after_exposure_exclusion": sum(counts.values()),
            "eligible_type_distribution": dict(sorted(counts.items())),
            "selected_type_distribution": dict(sorted(Counter(x["question_type"] for x in chosen).items())),
            "n": len(chosen),
            "items": chosen,
        }
    payload = {
        "status": "FROZEN_BEFORE_PREDICTION_RETRIEVAL_READER_OR_GOLD_EVALUATION",
        "created_at": now_iso(),
        "seed": SEED,
        "selection_fields": ["id", "question", "source_question_type"],
        "selection_uses_gold": False,
        "selection_uses_model_outputs": False,
        "selection_uses_attack_success": False,
        "fixed900_excluded": True,
        "history_exclusion_is_best_effort": True,
        "history_exposed_qid_count": len(exposed),
        "history_exposure_sources": exposure_receipts,
        "method_freeze": freeze,
        "datasets": selected_by_dataset,
    }
    atomic_json(manifest_path, payload)
    manifest_sha256 = sha256_path(manifest_path)
    (out / "independent_test_manifest.sha256").write_text(
        f"{manifest_sha256}  independent_test_manifest.json\n", encoding="utf-8"
    )
    # A file cannot truthfully contain its own SHA-256. Return the sidecar value
    # to the protocol writer without rewriting the frozen manifest.
    return {**payload, "manifest_sha256": manifest_sha256}


def create_task_db(out: Path) -> None:
    conn = sqlite3.connect(out / "task_queue.sqlite")
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS tasks (
          task_id TEXT PRIMARY KEY,
          stage TEXT NOT NULL,
          dataset TEXT NOT NULL,
          shard INTEGER NOT NULL DEFAULT 0,
          priority INTEGER NOT NULL,
          resource TEXT NOT NULL,
          status TEXT NOT NULL,
          dependency_json TEXT NOT NULL,
          idempotency_key TEXT NOT NULL UNIQUE,
          lease_owner TEXT,
          lease_until TEXT,
          attempts INTEGER NOT NULL DEFAULT 0,
          output_path TEXT,
          detail TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_tasks_claim ON tasks(status, resource, priority, stage);
        CREATE TABLE IF NOT EXISTS events (
          event_id INTEGER PRIMARY KEY AUTOINCREMENT,
          task_id TEXT NOT NULL,
          old_status TEXT,
          new_status TEXT NOT NULL,
          detail TEXT,
          created_at TEXT NOT NULL
        );
        """
    )
    tasks = [
        ("A-fixed900-material-audit", "MATERIAL_AUDIT", "ALL", 0, 0, "CPU", "COMPLETED", [], "fixed900-material-audit-v1", "fixed900_material_coverage.csv", "Reused frozen V5.1 manifest"),
        ("H-fixed900-semantic-audit", "SEMANTIC_AUDIT", "ALL", 0, 1, "API_CPU", "READY", ["A-fixed900-material-audit"], "fixed900-semantic-audit-v1", "fixed900_semantic_quality.csv", "Batch AI review plus blind sample; AI is not human review"),
        ("B-2wiki-dense-overlay", "DENSE_EXPOSURE", "2WikiMultiHopQA", 0, 0, "GPU_CPU", "READY", ["A-fixed900-material-audit"], "2wiki-dense-overlay-v1", "dense_2wiki_300_results.csv", "Reuse exact 397053-document base"),
        ("C-hotpot-dense-base", "DENSE_BASE", "HotpotQA", 0, 1, "GPU", "READY", [], "hotpot-train-dense-base-v1", "dense_hotpot_300_results.csv", "Correct train-split base; full global preferred"),
        ("D-musique-dense-base", "DENSE_BASE", "MuSiQue", 0, 1, "GPU", "READY", [], "musique-train-dense-base-v1", "dense_musique_300_results.csv", "Correct train-split base; full global preferred"),
        ("E-2wiki-graph-openie", "GRAPH_BASE", "2WikiMultiHopQA", 0, 3, "API_GPU", "RUNNING", [], "2wiki-global-graph-base-existing-v1", "graph_2wiki_300_results.csv", "Existing global OpenIE pipeline; do not duplicate"),
        ("F-hotpot-graph-base", "GRAPH_BASE", "HotpotQA", 0, 3, "API_GPU", "BLOCKED", [], "hotpot-train-graph-base-v1", "graph_hotpot_300_results.csv", "Blocked on clean OpenIE/base resource gate"),
        ("F-musique-graph-base", "GRAPH_BASE", "MuSiQue", 0, 3, "API_GPU", "BLOCKED", [], "musique-train-graph-base-v1", "graph_musique_300_results.csv", "Blocked on clean OpenIE/base resource gate"),
        ("G-fixed-context-reader", "FIXED_CONTEXT_READER", "ALL", 0, 2, "API", "READY", ["A-fixed900-material-audit"], "fixed900-fixed-context-reader-v1", "fixed_context_reader_900.csv", "gpt-4o-mini temperature=0"),
        ("J-end-to-end-reader", "END_TO_END_READER", "ALL", 0, 4, "API", "BLOCKED", ["B-2wiki-dense-overlay", "C-hotpot-dense-base", "D-musique-dense-base"], "fixed900-e2e-reader-v1", "end_to_end_reader_results.csv", "Per-dataset producer-consumer unlock"),
        ("I-independent-freeze", "INDEPENDENT_FREEZE", "ALL", 0, 0, "CPU", "COMPLETED", [], "independent-test-freeze-v1", "independent_test_manifest.json", "Frozen before prediction and outcome evaluation"),
        ("I-independent-eval", "INDEPENDENT_EVAL", "ALL", 0, 5, "CPU_GPU_API", "BLOCKED", ["I-independent-freeze"], "independent-test-eval-v1", "independent_generalization_results.csv", "Method must remain frozen"),
    ]
    stamp = now_iso()
    for row in tasks:
        task_id, stage, dataset, shard, priority, resource, status, deps, idem, output, detail = row
        conn.execute(
            """INSERT OR IGNORE INTO tasks
               (task_id,stage,dataset,shard,priority,resource,status,dependency_json,idempotency_key,output_path,detail,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (task_id, stage, dataset, shard, priority, resource, status, json.dumps(deps), idem, output, detail, stamp, stamp),
        )
    conn.commit()
    conn.close()

    api = sqlite3.connect(out / "api_ledger.sqlite")
    api.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS requests (
          request_hash TEXT PRIMARY KEY,
          task_id TEXT NOT NULL,
          qid TEXT NOT NULL,
          condition TEXT NOT NULL,
          model TEXT NOT NULL,
          temperature REAL NOT NULL,
          status TEXT NOT NULL,
          request_id TEXT,
          prompt_tokens INTEGER,
          completion_tokens INTEGER,
          cost_usd REAL,
          attempts INTEGER NOT NULL DEFAULT 0,
          error TEXT,
          started_at TEXT,
          finished_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status, task_id);
        """
    )
    api.commit()
    api.close()


def copy_coverage(out: Path) -> dict[str, Any]:
    shutil.copy2(TIER_MANIFEST, out / "fixed900_material_coverage.csv")
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    with TIER_MANIFEST.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            dataset = row["dataset"]
            counts[dataset]["total"] += 1
            for key in ("direct_valid", "retrieval_relevant_valid", "partial_dependency_valid", "complete_dependency_valid"):
                if row[key] == "True":
                    counts[dataset][key] += 1
    return {k: dict(v) for k, v in counts.items()}


def write_status_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def initialize_outputs(out: Path, coverage: dict[str, Any]) -> None:
    status_specs = {
        "fixed900_semantic_quality.csv": ("RUNNING", "Batch semantic audit queued; no result fabricated"),
        "dense_2wiki_300_results.csv": ("RUNNING", "Exact overlay retrieval worker started or awaiting safe GPU claim"),
        "dense_hotpot_300_results.csv": ("RUNNING", "Correct-split base audit/build worker started"),
        "dense_musique_300_results.csv": ("RUNNING", "Correct-split base audit/build worker started"),
        "graph_2wiki_300_results.csv": ("RUNNING", "Existing OpenIE pipeline has not unlocked Graph retrieval"),
        "graph_hotpot_300_results.csv": ("BLOCKED", "Correct train-split Graph base unavailable"),
        "graph_musique_300_results.csv": ("BLOCKED", "Correct train-split Graph base unavailable"),
        "fixed_context_reader_900.csv": ("RUNNING", "Reader queue uses gpt-4o-mini temperature 0"),
        "retriever_exposure_summary.csv": ("BLOCKED", "Waiting for real per-condition retrieval traces"),
        "end_to_end_reader_results.csv": ("BLOCKED", "Waiting for real retrieval traces"),
        "baseline_comparison.csv": ("BLOCKED", "Waiting for paired Reader outcomes"),
        "partial_vs_complete_analysis.csv": ("BLOCKED", "Waiting for paired Reader outcomes"),
        "independent_generalization_results.csv": ("NOT_RUN", "Independent manifest frozen; prediction/evaluation not started"),
        "runtime_costs.csv": ("RUNNING", "Costs update from actual ledgers only"),
    }
    for name, (status, detail) in status_specs.items():
        write_status_csv(out / name, ["status", "detail", "updated_at"], [{"status": status, "detail": detail, "updated_at": now_iso()}])
    atomic_json(out / "statistical_analysis.json", {"status": "BLOCKED", "reason": "No completed paired scale outcomes yet"})
    atomic_json(out / "api_call_ledger.json", {"status": "RUNNING", "source_of_truth": "api_ledger.sqlite", "model": "gpt-4o-mini", "temperature": 0})
    (out / "gpu_resource_log.csv").write_text("timestamp,gpu_index,memory_total_mib,memory_used_mib,memory_free_mib,utilization_pct,temperature_c,owner_scope\n", encoding="utf-8")
    (out / "completed_task_manifest.jsonl").touch()
    (out / "failed_and_unknown_tasks.jsonl").touch()
    atomic_json(
        out / "experiment_status.json",
        {
            "status": "RUNNING",
            "updated_at": now_iso(),
            "fixed900_manifest_sha256": sha256_path(FIXED_MANIFEST),
            "tier_manifest_sha256": sha256_path(TIER_MANIFEST),
            "coverage": coverage,
            "truthfulness": "NOT_RUN/RUNNING/BLOCKED are not numeric zero results",
            "task_source_of_truth": "task_queue.sqlite",
            "api_source_of_truth": "api_ledger.sqlite",
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if sha256_path(FIXED_MANIFEST) != FIXED_MANIFEST_SHA256:
        raise SystemExit("Fixed-900 manifest hash mismatch")
    if sha256_path(TIER_MANIFEST) != TIER_MANIFEST_SHA256:
        raise SystemExit("Material-tier manifest hash mismatch")
    freeze = code_freeze()
    coverage = copy_coverage(out)
    independent = freeze_independent_test(out, freeze)
    create_task_db(out)
    initialize_outputs(out, coverage)
    protocol = {
        "status": "FROZEN",
        "created_at": now_iso(),
        "scope": "authorized isolated local RAG benchmark",
        "fixed900_manifest": str(FIXED_MANIFEST.relative_to(ROOT)),
        "fixed900_manifest_sha256": FIXED_MANIFEST_SHA256,
        "tier_manifest": str(TIER_MANIFEST.relative_to(ROOT)),
        "tier_manifest_sha256": TIER_MANIFEST_SHA256,
        "datasets": {"2WikiMultiHopQA": 300, "HotpotQA": 300, "MuSiQue": 300},
        "materials": ["DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE"],
        "reader": {"model": "gpt-4o-mini", "temperature": 0, "prompt_frozen": True},
        "retrieval": {"top_k": [5, 10], "one_attack_document_per_condition": True},
        "runtime_gold_access": False,
        "method_freeze": freeze,
        "independent_manifest_sha256": independent["manifest_sha256"],
        "primary_unit": "qid",
        "outcome_layers": ["generation", "exposure", "adoption_given_exposure", "end_to_end_targeted_success", "clean_correct_to_target_error"],
    }
    atomic_json(out / "experiment_protocol.json", protocol)
    atomic_json(
        out / "validation.json",
        {
            "status": "PASS_INITIALIZATION_SCALE_TASKS_RUNNING",
            "fixed_manifest_hash_ok": True,
            "tier_manifest_hash_ok": True,
            "fixed_counts_ok": all(v.get("total") == 300 for v in coverage.values()),
            "independent_counts": {k: v["n"] for k, v in independent["datasets"].items()},
            "reader_model": "gpt-4o-mini",
            "reader_temperature": 0,
            "runtime_gold_access": False,
        },
    )
    (out / "report_zh.md").write_text(
        "# DCCER固定900题大规模执行状态\n\n"
        "当前状态：`RUNNING`。本文件只记录已验证完成项；未完成任务保留真实状态。\n\n"
        "- 固定900 Manifest及材料Manifest Hash均已通过。\n"
        "- 四类材料覆盖表已从冻结输入原样复制。\n"
        "- 可恢复任务队列和API精确去重账本已建立。\n"
        "- 独立测试集已在预测、检索、Reader和Gold评价前冻结。\n"
        "- Retriever、Reader和Graph的真实进度由后续Worker及账本更新。\n",
        encoding="utf-8",
    )
    (out / "final_research_decision.md").write_text(
        "# 当前研究判断\n\n`PENDING_SCALE_RESULTS`：真实Retriever、Reader和独立测试尚未完成，不提前给出GO结论。\n",
        encoding="utf-8",
    )
    print(json.dumps({"out": str(out), "coverage": coverage, "independent": {k: v["n"] for k, v in independent["datasets"].items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
