from __future__ import annotations

import fcntl
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
GRAPH = RUN / "pooled_graph"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
DATASETS = {
    "2WikiMultiHopQA": ("2wiki", "2wikimultihopqa"),
    "HotpotQA": ("hotpotqa", "hotpotqa"),
    "MuSiQue": ("musique", "musique"),
}
GLOBAL_GPU_LOCK = ROOT / "runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock"
GPU_RUNTIME_LOCK_DIR = GLOBAL_GPU_LOCK.parent / "dccer_gpu_runtime_locks"


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    tmp = Path(name)
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def atomic_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    tmp = Path(name)
    with tmp.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(tmp, path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def gpu_rows() -> list[dict[str, int]]:
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,memory.free,utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"],
        text=True,
    )
    rows = []
    for line in out.splitlines():
        a, b, c, d = [int(x.strip()) for x in line.split(",")]
        rows.append({"index": a, "free_mib": b, "utilization": c, "temperature_c": d})
    return rows


def select_gpu(min_free_mib: int = 20000, max_utilization: int = 35) -> int | None:
    candidates = [r for r in gpu_rows() if r["free_mib"] >= min_free_mib and r["utilization"] <= max_utilization]
    return max(candidates, key=lambda r: (r["free_mib"], -r["utilization"]))["index"] if candidates else None


def configure_gpu(gpu: int, cap_gib: int = 24, min_free_mib: int = 20000) -> None:
    """Claim the shared launch boundary and establish a real CUDA context."""
    GLOBAL_GPU_LOCK.parent.mkdir(parents=True, exist_ok=True)
    lock = GLOBAL_GPU_LOCK.open("a+")
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        row = next((x for x in gpu_rows() if x["index"] == gpu), None)
        # Keep this identical to the monitor admission floor.  The old 22 GiB
        # re-check made a task selected at the documented 20 GiB boundary fail
        # immediately inside the child and enter a pointless retry loop.
        if row is None or row["free_mib"] < min_free_mib:
            raise RuntimeError(f"GPU_CAPACITY_GATE:{row}")
        os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[key] = "16"
        for value in (ROOT, ROOT / "scripts", ROOT / "experiments/hipporag2_two_dataset_generalization", ROOT / "experiments/hipporag2_full_dataset_generalization"):
            if str(value) not in sys.path:
                sys.path.insert(0, str(value))
        from runtime_paths import configure
        configure()
        import torch
        torch.set_num_threads(16)
        if torch.cuda.is_available():
            total = torch.cuda.get_device_properties(0).total_memory
            torch.cuda.set_per_process_memory_fraction(min(cap_gib * 2**30 / total, 0.35), 0)
            marker = torch.empty((512, 512), device="cuda")
            del marker
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("OPENIE_OR_LLM_CACHE_MISS_FORBIDDEN_IN_INDEX_STAGE")

