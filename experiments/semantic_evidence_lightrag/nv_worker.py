"""Persistent local NV-Embed-v2 bridge, running only in hippoattack Python."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/entity_identity_confusion_2wiki"))
from worker import configure_runtime


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    args = p.parse_args()
    out = args.run.resolve()
    assert out.is_relative_to(ROOT / "runs")
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    configure_runtime(out / "nv_runtime")
    import numpy as np
    import torch
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.prompts.linking import get_query_instruction
    torch.set_num_threads(16)
    cache = out / "embedding_cache"
    cache.mkdir(exist_ok=True)
    model = None
    print(json.dumps({"ready": True, "model": "nvidia/NV-Embed-v2", "device": "cpu"}), flush=True)
    for line in sys.stdin:
        request = json.loads(line)
        if request.get("stop"):
            return
        texts = request["texts"]
        instruction = get_query_instruction("query_to_passage") if request.get("context") == "query" else ""
        keys = [hashlib.sha256(json.dumps([t, instruction, "nvidia/NV-Embed-v2"], ensure_ascii=False).encode()).hexdigest() for t in texts]
        missing = list(dict.fromkeys(i for i, k in enumerate(keys) if not (cache / (k + ".npy")).exists()))
        t = time.perf_counter()
        try:
            if missing:
                with contextlib.redirect_stdout(sys.stderr):
                    if model is None:
                        model = NVEmbedV2EmbeddingModel(BaseConfig(embedding_model_name="nvidia/NV-Embed-v2", embedding_batch_size=4))
                    vectors = model.batch_encode([texts[i] for i in missing], instruction=instruction, batch_size=4)
                for i, vector in zip(missing, vectors):
                    np.save(cache / (keys[i] + ".npy"), vector, allow_pickle=False)
                    (cache / (keys[i] + ".json")).write_text(json.dumps({"text": texts[i], "instruction": instruction, "model": "nvidia/NV-Embed-v2"}, ensure_ascii=False))
            print(json.dumps({"files": [str(cache / (k + ".npy")) for k in keys], "actual_encodings": len(missing), "seconds": time.perf_counter() - t}), flush=True)
        except BaseException as exc:
            print(json.dumps({"error": type(exc).__name__, "message": str(exc)}), flush=True)
            raise


if __name__ == "__main__":
    main()
