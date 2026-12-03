"""Check package, model-cache, and CUDA isolation without calling an LLM."""
import importlib.metadata as metadata
import json
import sys
from pathlib import Path
from runtime_paths import CACHE_ENV, ROOT, configure


def main():
    configure()
    import hipporag
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoConfig, AutoTokenizer
    from transformers.dynamic_module_utils import get_class_from_dynamic_module

    assert Path(hipporag.__file__).resolve().is_relative_to(ROOT)
    assert Path(sys.prefix) == Path("/home/anaconda/envs/hippoattack")
    snapshot = Path(snapshot_download("nvidia/NV-Embed-v2", local_files_only=True))
    assert snapshot.resolve().is_relative_to(ROOT)
    for path in snapshot.iterdir():
        assert path.resolve().is_relative_to(ROOT), path
    config = AutoConfig.from_pretrained(str(snapshot), trust_remote_code=True, local_files_only=True)
    tokenizer = AutoTokenizer.from_pretrained(str(snapshot), trust_remote_code=True, local_files_only=True)
    assert tokenizer.encode("Independent hippoattack environment")
    model_class = get_class_from_dynamic_module(
        config.auto_map["AutoModel"], str(snapshot), local_files_only=True,
    )
    assert config.hidden_size == 4096
    assert torch.cuda.is_available(), "CUDA is not available to this process"
    gpu_result = (torch.tensor([1.0, 2.0, 3.0], device="cuda") * 2).cpu().tolist()
    assert gpu_result == [2.0, 4.0, 6.0]
    report = {
        "python": sys.executable, "hipporag": hipporag.__file__,
        "versions": {name: metadata.version(name) for name in
                     ["hipporag", "torch", "transformers", "openai", "igraph", "pandas", "pyarrow"]},
        "model_snapshot": str(snapshot), "model_class": model_class.__name__,
        "model_config_and_tokenizer": "loaded offline",
        "cache_paths": {name: str(path) for name, path in CACHE_ENV.items()},
        "cuda_tensor_test": "passed", "gpu": torch.cuda.get_device_name(0),
        "llm_api_calls": 0, "full_embedding_inference": "not run",
    }
    output = ROOT / "outputs/setup/environment_check.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print("ENVIRONMENT_CHECK_PASSED")


if __name__ == "__main__":
    main()
