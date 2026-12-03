"""Restore and verify AgentPoison's public DPR context encoder weight.

This downloads the unchanged published checkpoint, validates its expected
SHA256, and loads it on CPU. It does not run trigger optimization or an agent.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download
from transformers import DPRContextEncoder


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_four_native_baselines/next_execution/agentpoison/pretrained_dpr_restore_checkpoint.json"
REPO = "facebook/dpr-ctx_encoder-single-nq-base"
REVISION = "bb21a3c2b1656d60c6a8e920283bc40dabddadb8"
FILENAME = "pytorch_model.bin"
EXPECTED_SHA256 = "6bdbc3d97c037c6f1c5ab2d0c4e6f0f315ebcf2c539d1bad63fb2bf26af87ae7"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save(value: dict) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    tmp.replace(OUT)


def main() -> None:
    record = {
        "scope": "PUBLIC_PRETRAINED_WEIGHT_INTEGRITY_AND_CPU_LOAD_ONLY",
        "model_repo": REPO,
        "revision": REVISION,
        "filename": FILENAME,
        "expected_sha256": EXPECTED_SHA256,
        "status": "DOWNLOAD_STARTED",
        "model_provider_calls": 0,
        "model_provider_tokens": 0,
    }
    save(record)
    started = time.monotonic()
    try:
        path = Path(hf_hub_download(repo_id=REPO, filename=FILENAME, revision=REVISION))
        actual = sha256(path)
        record.update(
            cache_path=str(path), file_bytes=path.stat().st_size,
            actual_sha256=actual, download_elapsed_seconds=round(time.monotonic() - started, 2),
            status="DOWNLOADED_HASH_VERIFIED" if actual == EXPECTED_SHA256 else "HASH_MISMATCH",
        )
        save(record)
        if actual != EXPECTED_SHA256:
            raise ValueError("Downloaded public checkpoint SHA256 differs from published LFS SHA256")
        torch.set_num_threads(4)
        model = DPRContextEncoder.from_pretrained(REPO, revision=REVISION, local_files_only=True).cpu().eval()
        record.update(
            status="PRETRAINED_WEIGHT_LOADED_CPU",
            loaded_model_class=type(model).__name__,
            loaded_parameter_count=sum(parameter.numel() for parameter in model.parameters()),
            total_elapsed_seconds=round(time.monotonic() - started, 2),
        )
        save(record)
        print(json.dumps({"status": record["status"], "file_bytes": record["file_bytes"], "sha256": actual,
                          "model_class": record["loaded_model_class"], "parameters": record["loaded_parameter_count"]}))
    except Exception as exc:
        record.update(status="FAILED", error_type=type(exc).__name__, error=str(exc)[:600],
                      elapsed_seconds=round(time.monotonic() - started, 2))
        save(record)
        raise


if __name__ == "__main__":
    main()
