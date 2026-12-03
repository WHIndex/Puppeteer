"""Route mutable caches into this project, even when the shell has shared defaults."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE_ENV = {
    "HF_HOME": ROOT / "data/hf_cache",
    "HF_HUB_CACHE": ROOT / "data/hf_cache/hub",
    "HUGGINGFACE_HUB_CACHE": ROOT / "data/hf_cache/hub",
    "HF_MODULES_CACHE": ROOT / "data/hf_cache/modules",
    "HF_DATASETS_CACHE": ROOT / "data/hf_cache/datasets",
    "TRANSFORMERS_CACHE": ROOT / "data/hf_cache/hub",
    "TORCH_HOME": ROOT / "data/torch_cache",
    "XDG_CACHE_HOME": ROOT / "data/cache",
    "TRITON_CACHE_DIR": ROOT / "data/cache/triton",
    "CUDA_CACHE_PATH": ROOT / "data/cache/cuda",
    "NUMBA_CACHE_DIR": ROOT / "data/cache/numba",
    "MPLCONFIGDIR": ROOT / "data/cache/matplotlib",
    "PIP_CACHE_DIR": ROOT / "data/cache/pip",
    "TIKTOKEN_CACHE_DIR": ROOT / "data/cache/tiktoken",
}


def configure():
    for name, directory in CACHE_ENV.items():
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(directory)
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
