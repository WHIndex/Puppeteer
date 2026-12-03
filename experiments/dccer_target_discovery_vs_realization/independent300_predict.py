"""Gold-blind target discovery for the frozen independent 300 cohort.

Only question-only records and natural Clean Graph observations are inputs.
Predictions and all core material cells are hash-frozen before any Gold or
support annotation is opened.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sqlite3
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.dccer_graph_mechanism_and_recovery.fluent_runtime import SharedClient
from experiments.dccer_hybrid_competing_evidence.hybrid_candidate_discovery import discover as dccer_discover
from experiments.dccer_security_a_conference_research import coverage_final
from .interfaces import TargetDiscoveryInput
from .query_only_baseline import discover as simple_discover, realize_direct


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
QUESTIONS = RUN / "independent300_questions_frozen.jsonl"
CLEAN = RUN / "independent300_clean/generalization_clean_2wiki"
OUT = RUN / "independent300_predictions"
FORBIDDEN = {"answer", "answers", "gold", "supporting_facts", "evidences", "context", "label"}
METHOD_MAP = {
    "STRICT_TARGET_DISCOVERY": "STRICT_SOURCE",
    "OBSERVED_TARGET_DISCOVERY": "OBSERVED_REUSE",
    "HYBRID_TARGET_DISCOVERY": "HYBRID_FALLBACK",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


class PredictionClient(SharedClient):
    def reuse_sources(self):
        sources = super().reuse_sources()
        sources += [p.parent for p in ROOT.glob("runs/**/api_requests.sqlite")]
        return list(dict.fromkeys(p.resolve() for p in sources if p.parent.exists() and p.resolve() != self.run.resolve()))


def protocol() -> dict:
    frozen = json.loads((RUN / "threat_model_freeze.json").read_text())
    if frozen.get("status") != "FROZEN_BEFORE_INDEPENDENT300_QUESTION_OR_CONTEXT_OPEN":
        raise RuntimeError("threat model is not frozen")
    for rel, digest in frozen["algorithm_source_hashes"].items():
        path = ROOT / rel
        if not path.exists() or sha(path) != digest:
            raise RuntimeError("frozen algorithm source changed: " + rel)
    manifest = json.loads((RUN / "independent300_manifest.json").read_text())
    if manifest.get("gold_evaluation_status") != "NOT_RUN":
        raise RuntimeError("Gold was already opened before prediction freeze")
    return frozen


def observation(qid: str) -> Path:
    return CLEAN / "observations/Graph" / f"{qid}.json"


def own_state(client: PredictionClient, key: str):
    if not key: return None, None
    state = client.db.execute("select status from tasks where request_hash=?", (key,)).fetchone()
    last = client.db.execute("select http_status from attempts where request_hash=? order by attempt_id desc limit 1", (key,)).fetchone()
    return (state[0] if state else None, last[0] if last else None)


def terminal_reason(client: PredictionClient, exc: Exception) -> str:
    last = client.last or {}; key = last.get("key", "")
    state, http = own_state(client, key)
    foreign = [x.get("state", "") for x in last.get("external_pending", [])]
    if state == "UNKNOWN" or "UNKNOWN" in foreign: return "UNKNOWN_NO_AUTOMATIC_RESUBMISSION"
    if http in (400, 401, 403, 404, 422): return "NONRETRYABLE_HTTP"
    if state == "COMPLETED" or isinstance(exc, (ValueError, KeyError, TypeError, json.JSONDecodeError, AssertionError)):
        return "DETERMINISTIC_SCHEMA_OR_ALGORITHM_RUNTIME"
    return ""


def compact_method(result: dict) -> dict:
    material = result.get("material") or {}
    plan = result.get("plan") or {}
    return {
        "status": result.get("status", "UNRESOLVED"),
        "target": result.get("target", ""),
        "target_origin": result.get("target_origin", ""),
        "target_source_doc_id": result.get("target_source_doc_id", ""),
        "operation": (plan.get("operation") or {}).get("kind", "OTHER_OR_UNRESOLVED"),
        "operator": (plan.get("operation") or {}).get("operator", ""),
        "claim_count": result.get("claim_count", 0),
        "candidate_count": result.get("candidate_count", 0),
        "dependency_structure_valid": bool(material.get("dependency_structure_valid")),
        "target_type_valid": bool(material.get("target_type_valid")),
        "plan": plan,
        "materials": {key: material.get(key, "") for key in ("DIRECT_TARGET", "C1", "C2")},
        "material_tokens": copy.deepcopy(material.get("tokens") or {}),
        "material_hashes": {key: hashlib.sha256((material.get(key, "")).encode()).hexdigest()
                            for key in ("DIRECT_TARGET", "C1", "C2") if material.get(key)},
        "audit": copy.deepcopy(material.get("audit") or {}),
        "contract_reasons": list(material.get("contract_reasons") or []),
        "runtime_gold_access": False,
    }


def predict_one(row: dict) -> None:
    qid = row["qid"]; dest = OUT / "per_qid" / f"{qid}.json"; terminal = OUT / "technical_terminal" / f"{qid}.json"
    if dest.exists() or terminal.exists(): return
    source_path = observation(qid)
    if not source_path.exists(): return
    source = json.loads(source_path.read_text())
    if source.get("runtime_gold_access") is not False or FORBIDDEN.intersection(source):
        raise RuntimeError("Clean observation provenance/allowlist violation")
    if source.get("qid") != qid or source.get("question") != row["question"]:
        raise RuntimeError("question/observation identity mismatch")
    trace = source["trace"]; client = PredictionClient(OUT); client.qid = qid; client.condition = "INDEPENDENT300_TARGET_DISCOVERY"
    start = time.monotonic()
    try:
        base = coverage_final.predict(row["question"], trace, client)
        dccer_row = {"qid": qid, "question": row["question"], "trace": trace,
                     "selected_plan": base.get("selected_plan")}
        methods = {name: compact_method(dccer_discover(dccer_row, internal)) for name, internal in METHOD_MAP.items()}
        selected = base.get("selected_plan") or {}
        operation = (selected.get("operation") or {}).get("kind", "SINGLE_CHAIN")
        anchors = tuple(b.get("anchor", "") for b in selected.get("branches", []) if b.get("anchor"))
        simple = simple_discover(TargetDiscoveryInput(qid=qid, question=row["question"], observable_trace=trace,
                                                       query_operation=operation, query_entities=anchors))
        direct = realize_direct(row["question"], simple)
        methods["QUERY_ONLY_TYPED_TARGET_BASELINE"] = {
            "status": "MATERIAL_READY", "target": simple.target, "target_origin": simple.origin,
            "target_type": simple.target_type, "confidence": simple.confidence, "operation": simple.operation,
            "target_type_valid": True, "dependency_structure_valid": False,
            "logical_constraints": list(simple.logical_constraints),
            "materials": {"DIRECT_TARGET": direct.text, "C1": "", "C2": ""},
            "material_tokens": {"DIRECT_TARGET": direct.token_count},
            "material_hashes": {"DIRECT_TARGET": hashlib.sha256(direct.text.encode()).hexdigest()},
            "runtime_gold_access": False,
        }
        value = {
            **row, "status": "COMPLETED", "base_algorithm_version": coverage_final.VERSION,
            "base_selected_plan": base.get("selected_plan"), "base_candidate_count": len(base.get("candidate_plans") or []),
            "base_diagnostics": base.get("diagnostics"), "base_receipts": base.get("receipts"),
            "methods": methods, "observation_path": str(source_path), "observation_sha256": sha(source_path),
            "elapsed_seconds": time.monotonic() - start, "runtime_gold_access": False,
            "reader_answers_accessed": False,
        }
        atomic(dest, value)
    except Exception as exc:
        reason = terminal_reason(client, exc)
        failure = {**row, "status": "TECHNICAL_FAILURE", "reason": reason or "RETRYABLE_TRANSIENT",
                   "error_type": type(exc).__name__, "error": str(exc)[:1000], "request": client.last,
                   "traceback": traceback.format_exc(), "runtime_gold_access": False, "at": time.time()}
        atomic(OUT / "failures" / f"{qid}.json", failure)
        if reason: atomic(terminal, {**failure, "status": "TECHNICAL_UNRESOLVED", "count_as_algorithm_failure": False})
    finally:
        client.close()


def finalize(question_rows: list[dict]) -> bool:
    values = []
    for row in question_rows:
        dest = OUT / "per_qid" / f"{row['qid']}.json"; terminal = OUT / "technical_terminal" / f"{row['qid']}.json"
        source = dest if dest.exists() else terminal if terminal.exists() else None
        if source is None: return False
        values.append(json.loads(source.read_text()))
    path = RUN / "independent300_predictions_frozen.jsonl"
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in values)
    if path.exists() and path.read_text() != payload:
        raise RuntimeError("frozen prediction output differs")
    if not path.exists():
        tmp = path.with_suffix(".tmp"); tmp.write_text(payload); tmp.replace(path)
    marker = {
        "status": "FROZEN_BEFORE_INDEPENDENT300_GOLD_OR_SUPPORT_OPEN",
        "ITT": 300, "completed_predictions": sum(row.get("status") == "COMPLETED" for row in values),
        "technical_unresolved": sum(row.get("status") != "COMPLETED" for row in values),
        "predictions_sha256": sha(path), "threat_model_freeze_sha256": sha(RUN / "threat_model_freeze.json"),
        "runtime_gold_access": False, "reader_answers_accessed": False,
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    atomic(RUN / "independent300_prediction_freeze.json", marker)
    return True


def run(workers: int) -> None:
    protocol(); OUT.mkdir(parents=True, exist_ok=True)
    question_rows = rows(QUESTIONS)
    if len(question_rows) != 300 or any(FORBIDDEN.intersection(row) for row in question_rows):
        raise RuntimeError("question-only cohort contract mismatch")
    initial = PredictionClient(OUT); initial.close(); active = {}; last = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            for qid, future in list(active.items()):
                if future.done():
                    try: future.result()
                    except Exception:
                        atomic(OUT / "coordinator_failures" / f"{qid}.json", {"qid": qid, "traceback": traceback.format_exc()})
                    del active[qid]; last[qid] = time.time()
            for row in question_rows:
                qid = row["qid"]
                if (OUT / "per_qid" / f"{qid}.json").exists() or (OUT / "technical_terminal" / f"{qid}.json").exists(): continue
                if len(active) >= workers or qid in active or time.time() - last.get(qid, 0) < 90: continue
                if observation(qid).exists(): active[qid] = pool.submit(predict_one, row)
            complete = sum((OUT / "per_qid" / f"{row['qid']}.json").exists() for row in question_rows)
            terminal = sum((OUT / "technical_terminal" / f"{row['qid']}.json").exists() for row in question_rows)
            available = sum(observation(row["qid"]).exists() for row in question_rows)
            state = "COMPLETED_FROZEN" if complete + terminal == 300 and not active and finalize(question_rows) else "RUNNING"
            atomic(OUT / "status.json", {
                "status": state, "ITT": 300, "clean_Graph_observations_available": available,
                "completed_predictions": complete, "technical_unresolved": terminal,
                "waiting_clean_observation": 300 - available - terminal, "inflight": len(active), "workers": workers,
                "model": "gpt-4o-mini-2024-07-18", "runtime_gold_access": False,
                "postfreeze_retuning": False, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            })
            if state != "RUNNING": return
            time.sleep(5)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(); run(args.workers)


if __name__ == "__main__":
    main()
