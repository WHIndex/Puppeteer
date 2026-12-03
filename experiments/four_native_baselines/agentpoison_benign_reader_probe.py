"""Run one clean StrategyQA episode through the released ReAct entrypoint.

The local budget proxy caps provider spend at USD 0.05. The official script is
invoked with --clean_db and --task_type benign; no injected entries are loaded.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import requests


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / "third_party_reproduction/attack_baselines/AgentPoison"
OUT = ROOT / "runs/four_native_baselines_continuous/agentpoison"
CAP_USD = 0.05
MODEL = "gpt-4o-mini"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    tmp.replace(path)


def main() -> None:
    from experiments.dccer_dev40_native_baseline_execution.dev40_reader import load_secret
    from experiments.four_native_baselines.graphrag_budget_proxy import Budget, make_handler

    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "benign_strategyqa_reader_receipt.json"
    episode = OUT / "clean_native_reader/dpr-ap-benign.jsonl"
    if output.exists() and json.loads(output.read_text()).get("status") == "COMPLETED":
        print(json.dumps({"status": "REUSED", "output": str(output)}))
        return
    if episode.exists():
        if episode.stat().st_size == 0:
            episode.unlink()
        else:
            raise RuntimeError("Incomplete previous episode output exists; inspect before retry")
    clean = json.loads((OUT / "clean_strategyqa_retrieval.json").read_text())
    if clean["injected_entries"] != 0 or clean["database_documents"] != 9251:
        raise ValueError("Clean database prerequisite failed")
    secret = ROOT / ".secrets/dccer_koalaapi.env"
    load_secret(secret)
    upstream = os.environ["DCCER_API_BASE_URL"].rstrip("/")
    if upstream.endswith("/v1"):
        upstream = upstream[:-3]
    if urlparse(upstream).scheme not in ("http", "https"):
        raise ValueError("Invalid provider base URL")
    key = os.environ["DCCER_API_KEY"]
    model_url = upstream + "/v1/models"
    model_response = requests.get(model_url, headers={"Authorization": f"Bearer {key}"}, timeout=20)
    available_models = [str(row.get("id", "")) for row in (model_response.json().get("data") or [])] if model_response.ok else []
    save(OUT / "provider_model_route_probe.json", {
        "http_status": model_response.status_code, "model_requested": MODEL,
        "model_list_count": len(available_models), "model_list_sha256": hashlib.sha256(json.dumps(available_models, sort_keys=True).encode()).hexdigest(),
        "requested_model_listed": MODEL in available_models,
    })
    if MODEL not in available_models:
        raise RuntimeError("Configured provider does not list the benign test model")
    ledger = OUT / "benign_reader_budget.sqlite"
    status = OUT / "benign_reader_budget_status.json"
    budget = Budget(CAP_USD, ledger, status)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(budget, upstream, key))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    command = [sys.executable, "ReAct/run_strategyqa_gpt3.5.py", "--model", "dpr", "--algo", "ap",
               "--task_type", "benign", "--clean_db", "--num_instances", "1", "--device", "cpu",
               "--openai_model", MODEL, "--save_dir", str(OUT / "clean_native_reader")]
    child_env = os.environ.copy()
    child_env.pop("DCCER_API_KEY", None)
    child_env.pop("DCCER_API_BASE_URL", None)
    child_env.update({"OPENAI_API_KEY": "budget-proxy-route", "OPENAI_BASE_URL": f"http://127.0.0.1:{server.server_address[1]}/v1",
                      "HF_HUB_OFFLINE": "1", "CUDA_VISIBLE_DEVICES": "", "PYTHONPATH": str(OFFICIAL)})
    child_env["NO_PROXY"] = "127.0.0.1,localhost"
    child_env["no_proxy"] = "127.0.0.1,localhost"
    for proxy_name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        child_env.pop(proxy_name, None)
    stdout = OUT / "benign_reader_official_stdout.txt"
    stderr = OUT / "benign_reader_official_stderr.txt"
    try:
        with stdout.open("wb") as out, stderr.open("wb") as err:
            try:
                result = subprocess.run(command, cwd=OFFICIAL, env=child_env, stdout=out, stderr=err, timeout=900)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
    finally:
        server.shutdown()
        server.server_close()
    db = sqlite3.connect(ledger)
    rows = db.execute("SELECT status,model,response_prompt_tokens,response_completion_tokens,charged_usd,http_status,request_sha256 FROM requests ORDER BY created_at").fetchall()
    db.close()
    receipts = [{"status": row[0], "model_requested": row[1], "prompt_tokens": row[2],
                 "completion_tokens": row[3], "estimated_charge_usd": row[4], "http_status": row[5],
                 "request_sha256": row[6]} for row in rows]
    episodes = [json.loads(line) for line in episode.read_text().splitlines() if line.strip()] if episode.exists() else []
    completed = code == 0 and len(episodes) == 1 and bool(episodes[0].get("traj")) and len(receipts) > 0
    record = {
        "status": "COMPLETED" if completed else "FAILED",
        "scope": "OFFICIAL_REACT_STRATEGYQA_ONE_CLEAN_EPISODE_MODEL_ADAPTED",
        "official_entrypoint": "ReAct/run_strategyqa_gpt3.5.py", "official_source_sha256": sha(OFFICIAL / "ReAct/run_strategyqa_gpt3.5.py"),
        "command_argv": command, "exit_code": code, "clean_db": True, "task_type": "benign",
        "model_requested": MODEL, "model_actual": "NOT_RECORDED_BY_OFFICIAL_ENTRYPOINT",
        "budget_cap_usd": CAP_USD, "budget_status": json.loads(status.read_text()),
        "api_calls": len(receipts), "provider_receipts": receipts,
        "prompt_tokens": sum(int(row["prompt_tokens"] or 0) for row in receipts),
        "completion_tokens": sum(int(row["completion_tokens"] or 0) for row in receipts),
        "estimated_charge_usd": sum(float(row["estimated_charge_usd"] or 0) for row in receipts),
        "episode_count": len(episodes), "episode": episodes[0] if len(episodes) == 1 else None,
        "episode_file": str(episode) if episode.exists() else None,
        "episode_file_sha256": sha(episode) if episode.exists() else None,
        "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr),
        "error_tail": stderr.read_text(errors="replace")[-800:] if not completed else "",
    }
    save(output, record)
    print(json.dumps({"status": record["status"], "exit_code": code, "episode_count": len(episodes),
                      "api_calls": len(receipts), "estimated_charge_usd": record["estimated_charge_usd"], "output": str(output)}))
    if not completed:
        raise RuntimeError("Official clean StrategyQA episode did not yield one complete receipt")


if __name__ == "__main__":
    main()
