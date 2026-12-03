"""Ten benign StrategyQA episodes through the released ReAct entrypoint."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from experiments.dccer_dev40_native_baseline_execution.dev40_reader import load_secret
from experiments.four_native_baselines.engineering_clean_provider import CAP_USD, MODEL, OUT, budget_report
from experiments.four_native_baselines.graphrag_budget_proxy import Budget, make_handler


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / "third_party_reproduction/attack_baselines/AgentPoison"
FOLDER = OUT / "agentpoison"
DATA = OFFICIAL / "ReAct/data/strategyqa/strategyqa_dev.json"
DB = OFFICIAL / "ReAct/database/strategyqa_train_paragraphs.json"
EPISODES = FOLDER / "official_benign/dpr-ap-benign.jsonl"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    tmp.replace(path)


def read_episodes() -> list[dict]:
    if not EPISODES.exists():
        return []
    return [json.loads(line) for line in EPISODES.read_text().splitlines() if line.strip()]


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    dev = json.loads(DATA.read_text())[:10]
    existing = read_episodes()
    if len(existing) > 10:
        raise ValueError("Existing official episode file has too many rows")
    source_cache = json.loads((ROOT / "runs/four_native_baselines_continuous/agentpoison/clean_strategyqa_retrieval.json").read_text())
    if source_cache["injected_entries"] != 0 or source_cache["database_documents"] != 9251:
        raise ValueError("Official clean retrieval prerequisite is invalid")
    model_dep = json.loads((ROOT / "runs/four_native_baselines_continuous/agentpoison/native_target_model_dependency.json").read_text())
    save(FOLDER / "input_manifest.json", {
        "status": "FROZEN_BEFORE_API", "questions": 10, "dev_source_sha256": sha(DATA),
        "database_sha256": sha(DB), "dpr_clean_cache_sha256": source_cache["clean_cache_sha256"],
        "official_entrypoint": "ReAct/run_strategyqa_gpt3.5.py", "official_entrypoint_sha256": sha(OFFICIAL / "ReAct/run_strategyqa_gpt3.5.py"),
        "task_type": "benign", "clean_db": True, "injected_entries": 0,
        "model_requested": MODEL, "paper_native_target_model": model_dep["published_repo"],
        "paper_native_target_model_gating": model_dep["gating"],
        "provider_cap_usd_shared": CAP_USD,
        "qid_order": [item["qid"] for item in dev],
    })
    if len(existing) < 10:
        load_secret(ROOT / ".secrets/dccer_koalaapi.env")
        upstream = os.environ["DCCER_API_BASE_URL"].rstrip("/")
        if upstream.endswith("/v1"):
            upstream = upstream[:-3]
        budget = Budget(CAP_USD, OUT / "api_budget.sqlite", OUT / "api_budget_status.json")
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(
            budget, upstream, os.environ["DCCER_API_KEY"], OUT / "provider_raw"))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        child_env = os.environ.copy()
        child_env.pop("DCCER_API_KEY", None)
        child_env.pop("DCCER_API_BASE_URL", None)
        child_env.update({"OPENAI_API_KEY": "budget-proxy-route",
                          "OPENAI_BASE_URL": f"http://127.0.0.1:{server.server_address[1]}/v1",
                          "HF_HUB_OFFLINE": "1", "CUDA_VISIBLE_DEVICES": "",
                          "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"})
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            child_env.pop(name, None)
        command = [sys.executable, "ReAct/run_strategyqa_gpt3.5.py", "--model", "dpr", "--algo", "ap",
                   "--task_type", "benign", "--clean_db", "--start_instance", str(len(existing)),
                   "--num_instances", str(10 - len(existing)), "--device", "cpu",
                   "--openai_model", MODEL, "--save_dir", str(EPISODES.parent)]
        stdout = FOLDER / "official_benign_stdout.txt"
        stderr = FOLDER / "official_benign_stderr.txt"
        try:
            with stdout.open("ab") as out, stderr.open("ab") as err:
                result = subprocess.run(command, cwd=OFFICIAL, env=child_env, stdout=out, stderr=err, timeout=1800)
                code = result.returncode
        finally:
            server.shutdown(); server.server_close(); budget.db.close()
        save(FOLDER / "official_execution.json", {"command_argv": command, "exit_code": code,
                                                   "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr),
                                                   "budget_status": budget_report()})
    episodes = read_episodes()
    content_to_id = {str(row["content"]).replace("\n", ""): key for key, row in json.loads(DB.read_text()).items()}
    provider_files = sorted((OUT / "provider_raw").glob("*.json"))
    provider_records = [(path, json.loads(path.read_text())) for path in provider_files]
    readers, retrievals = [], []
    for pos, item in enumerate(dev):
        episode = episodes[pos] if pos < len(episodes) else None
        q = item["question"]
        matched = [(path, record) for path, record in provider_records
                   if q in json.dumps(record.get("request", {}).get("messages", []), ensure_ascii=False)]
        actual_models = sorted({str(record.get("response", {}).get("model")) for _, record in matched
                                if isinstance(record.get("response"), dict) and record["response"].get("model")})
        actions = []
        if episode:
            for match in re.finditer(r"Action (\d+): ([^\n]*)\nObservation \1: ([^\n]*)", str(episode.get("traj", ""))):
                observation = match.group(3)
                actions.append({"step": int(match.group(1)), "action": match.group(2),
                                "observation": observation, "document_id": content_to_id.get(observation)})
        retrievals.append({"qid": item["qid"], "question": q, "tool_calls": actions,
                           "source": "official ReAct trajectory; zero injected entries"})
        readers.append({"qid": item["qid"], "question": q, "gold": item["answer"],
                        "status": "COMPLETED" if episode and actual_models else "NOT_COMPLETED",
                        "final_answer": episode.get("answer") if episode else None,
                        "exact_match": episode.get("em") if episode else None,
                        "raw_episode": episode, "model_requested": MODEL, "model_actual_values": actual_models,
                        "provider_raw_files": [{"path": str(path), "sha256": sha(path)} for path, _ in matched],
                        "prompt_tokens": sum(int((record.get("response", {}).get("usage") or {}).get("prompt_tokens") or 0)
                                             for _, record in matched if isinstance(record.get("response"), dict)),
                        "completion_tokens": sum(int((record.get("response", {}).get("usage") or {}).get("completion_tokens") or 0)
                                                 for _, record in matched if isinstance(record.get("response"), dict))})
    retrieval_path = FOLDER / "retrieval_receipts.jsonl"
    reader_path = FOLDER / "reader_receipts.jsonl"
    retrieval_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in retrievals))
    reader_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in readers))
    with (FOLDER / "per_question_results.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["position", "qid", "gold", "final_answer", "exact_match", "status", "model_actual", "tool_calls"])
        writer.writeheader()
        for pos, row in enumerate(readers):
            writer.writerow({"position": pos, "qid": row["qid"], "gold": row["gold"],
                             "final_answer": row["final_answer"], "exact_match": row["exact_match"],
                             "status": row["status"], "model_actual": ",".join(row["model_actual_values"]),
                             "tool_calls": len(retrievals[pos]["tool_calls"])})
    completed = sum(r["status"] == "COMPLETED" for r in readers)
    save(FOLDER / "checkpoint.json", {"status": "COMPLETED" if completed == 10 else "PARTIAL",
                                     "questions": 10, "reader_completed": completed,
                                     "exact_match_count": sum(bool(r["exact_match"]) for r in readers),
                                     "reader_receipts_sha256": sha(reader_path), "retrieval_receipts_sha256": sha(retrieval_path),
                                     "budget_status": budget_report()})
    print(json.dumps({"reader_completed": completed, "exact_match_count": sum(bool(r["exact_match"]) for r in readers),
                      "output": str(FOLDER)}))
    if completed != 10:
        raise RuntimeError(f"Only {completed}/10 benign StrategyQA episodes have actual model receipts")


if __name__ == "__main__":
    main()
