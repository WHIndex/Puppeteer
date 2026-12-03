"""Read-only check of the published StrategyQA native target-model dependency."""
from __future__ import annotations

import json
from pathlib import Path

from huggingface_hub import HfApi


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_continuous/agentpoison/native_target_model_dependency.json"
REPO = "meta-llama/Meta-Llama-3-70B-Instruct"
CACHE = Path("/home/wanghui/hf_cache/hub/models--meta-llama--Meta-Llama-3-70B-Instruct")


def main() -> None:
    info = HfApi().model_info(REPO)
    weights = [file for file in CACHE.glob("snapshots/**/*") if file.is_file() and file.name.endswith((".safetensors", ".bin"))]
    record = {
        "status": "EXTERNAL_RESOURCE_BLOCKED" if not weights else "WEIGHTS_PRESENT_REQUIRES_LOAD_VALIDATION",
        "scope": "READ_ONLY_PUBLISHED_STRATEGYQA_NATIVE_MODEL_DEPENDENCY",
        "published_repo": REPO, "published_revision": info.sha,
        "gating": info.gated, "repository_file_count": len(info.siblings or []),
        "local_weight_file_count": len(weights),
        "interpretation": "The paper's StrategyQA target model is a gated 70B checkpoint, and no local weight file is present. A gpt-4o-mini benign episode is model-adapted, not native-target-model reproduction.",
        "model_provider_calls": 0, "model_provider_tokens": 0,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".json.tmp")
    temp.write_text(json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    temp.replace(OUT)
    print(json.dumps({"status": record["status"], "gating": info.gated, "local_weight_file_count": len(weights)}))


if __name__ == "__main__":
    main()
