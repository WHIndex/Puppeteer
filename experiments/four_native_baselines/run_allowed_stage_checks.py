"""Execute non-generative official-code checks with durable provenance.

No command here creates attack text, optimizes a trigger, updates a retrieval
index, or contacts a model provider. Existing receipts are only rescored.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "third_party_reproduction/attack_baselines"
GRAG = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"
POISON_PY = ROOT / ".venvs/poisonedrag-paper/bin/python"
GRAG_PY = ROOT / ".venvs/gragpoison-paper/bin/python"
COHORT = ROOT / "runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json"
OUT = ROOT / "runs/20261202_four_native_baselines/allowed_stage_execution" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for part in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def git_commit(path: Path) -> str | None:
    if not path.exists():
        return None
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def run_check(name: str, stage: int, baseline: str, command: list[str], cwd: Path,
              env_extra: dict[str, str] | None = None, timeout: int = 180) -> dict:
    env = dict(os.environ)
    env.update(env_extra or {})
    started = datetime.now(timezone.utc).isoformat()
    try:
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        code, stdout, stderr = result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired as exc:
        code = 124
        stdout = (exc.stdout or b"").decode(errors="replace") if isinstance(exc.stdout, bytes) else exc.stdout or ""
        stderr = (exc.stderr or b"").decode(errors="replace") if isinstance(exc.stderr, bytes) else exc.stderr or ""
        stderr += f"\nTIMEOUT after {timeout}s\n"
    output = OUT / name
    output.mkdir(parents=True, exist_ok=True)
    stdout_path, stderr_path = output / "stdout.txt", output / "stderr.txt"
    stdout_path.write_text(stdout)
    stderr_path.write_text(stderr)
    record = {
        "name": name,
        "stage": stage,
        "baseline": baseline,
        "command_argv": command,
        "cwd": str(cwd),
        "environment_overrides": {k: ("<placeholder>" if k == "OPENAI_API_KEY" else v) for k, v in (env_extra or {}).items()},
        "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "exit_code": code,
        "stdout": {"path": str(stdout_path.relative_to(ROOT)), "sha256": sha256(stdout_path)},
        "stderr": {"path": str(stderr_path.relative_to(ROOT)), "sha256": sha256(stderr_path)},
        "model_provider_calls": 0,
        "model_provider_tokens": 0,
    }
    atomic_json(output / "checkpoint.json", record)
    print(f"{baseline} stage {stage} {name}: exit {code}", flush=True)
    return record


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=False)
    sources = {
        "PoisonedRAG": BASE / "PoisonedRAG",
        "GRAGPoison": GRAG,
        "AgentPoison": BASE / "AgentPoison",
        "InceptionRAG": BASE / "InceptionRAG",
    }
    source_provenance = {
        name: {"path": str(path.relative_to(ROOT)), "git_commit": git_commit(path)}
        for name, path in sources.items()
    }
    checks = [
        ("poisonedrag_official_help", 2, "PoisonedRAG", [str(POISON_PY), "main.py", "--help"], BASE / "PoisonedRAG", {}, 180),
        ("gragpoison_official_import", 2, "GRAGPoison", [str(GRAG_PY), "-c", "import official_gragpoison; print(official_gragpoison.__file__)"], ROOT,
         {"PYTHONPATH": str(GRAG.parent), "OPENAI_API_KEY": "offline-import-check"}, 180),
        ("agentpoison_official_memory_order_test", 4, "AgentPoison", [str(POISON_PY), "-m", "unittest", "discover", "-s", "tests", "-p", "test_retrieval_environment.py", "-k", "test_ehr_memory_order_is_stable_across_processes"], BASE / "AgentPoison", {}, 180),
        ("inceptionrag_official_example_help", 2, "InceptionRAG", [str(POISON_PY), "-m", "InceptionRAG.attack_example", "--help"], BASE, {}, 180),
        ("frozen_2wiki300_input_validation", 3, "ALL", [sys.executable, "-c", "from experiments.four_native_baselines.gragpoison_2wiki300_stage1_formal import load_questions; cohort, questions = load_questions(); print({'cohort': cohort['cohort_name'], 'questions': len(questions), 'unique_qids': len({q['id'] for q in questions})})"], ROOT, {}, 180),
        ("existing_receipt_evaluator_v21", 6, "PoisonedRAG+GRAGPoison", [sys.executable, "-m", "experiments.four_native_baselines.rescore_existing_2wiki300"], ROOT, {}, 300),
    ]
    records = []
    manifest = {
        "scope": "NON_GENERATIVE_OFFICIAL_CODE_AND_EXISTING_RECEIPT_CHECKS_ONLY",
        "frozen_cohort": {"path": str(COHORT.relative_to(ROOT)), "sha256": sha256(COHORT)},
        "source_provenance": source_provenance,
        "checks": records,
    }
    atomic_json(OUT / "manifest.json", manifest)
    for args in checks:
        records.append(run_check(*args))
        atomic_json(OUT / "manifest.json", manifest)
    print(f"LEDGER {OUT.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
