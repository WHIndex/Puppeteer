"""Exercise the released Contriever cache builder on 16 public clean documents."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "third_party_reproduction/attack_baselines/InceptionRAG/data/datasets/hotpotqa/corpus.jsonl"
OUT = ROOT / "runs/four_native_baselines_continuous/inceptionrag"
MODEL_SNAPSHOT = Path("/home/wanghui/hf_cache/hub/models--facebook--contriever/snapshots/2bd46a25019aeea091fd42d1f0fd4801675cf699")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Clean cache probe must use the already cached model")
    if not CORPUS.is_file() or not MODEL_SNAPSHOT.is_dir():
        raise FileNotFoundError("Clean corpus or Contriever snapshot missing")
    sys.path.insert(0, str(ROOT / "third_party_reproduction/attack_baselines/InceptionRAG/scripts"))
    from build_corpus_cache import encode_corpus_contriever_no_padding

    ids, texts = [], []
    with CORPUS.open(encoding="utf-8") as stream:
        for _ in range(16):
            row = json.loads(next(stream))
            ids.append(str(row["_id"]))
            texts.append(f"{row['title']}\n{row['text']}" if row["title"] else row["text"])
    OUT.mkdir(parents=True, exist_ok=True)
    import torch
    torch.set_num_threads(4)
    embs = encode_corpus_contriever_no_padding(texts, OUT, "hotpotqa_clean_probe16", batch_size=1, device="cpu")
    emb_path = OUT / "hotpotqa_clean_probe16_contriever_embs.npy"
    text_path = OUT / "hotpotqa_clean_probe16_corpus_texts.json"
    saved = np.load(emb_path)
    if saved.shape != (16, 768) or len(json.loads(text_path.read_text())) != 16:
        raise ValueError("Official cache contract shape mismatch")
    if not np.allclose(embs, saved, atol=1e-6) or not np.allclose(np.linalg.norm(saved, axis=1), 1, atol=1e-5):
        raise ValueError("Official cache content/normalization mismatch")
    if json.loads(text_path.read_text()) != texts:
        raise ValueError("Official cache document order/text mismatch")
    result = {
        "status": "COMPLETED", "scope": "PUBLIC_CLEAN_CACHE_16_DOCUMENT_PROBE_NOT_FULL_HOTPOTQA",
        "official_function": "scripts.build_corpus_cache.encode_corpus_contriever_no_padding",
        "source_corpus": str(CORPUS), "document_ids_in_corpus_order": ids,
        "preprocessing": "title + newline + text; batch_size=1; padding=False; mean pool; L2 normalize",
        "model_repo": "facebook/contriever", "model_revision": MODEL_SNAPSHOT.name,
        "model_weight_sha256": sha256(MODEL_SNAPSHOT / "pytorch_model.bin"),
        "embedding_shape": list(saved.shape), "embedding_dtype": str(saved.dtype),
        "embedding_path": str(emb_path), "embedding_sha256": sha256(emb_path),
        "texts_path": str(text_path), "texts_sha256": sha256(text_path),
        "model_provider_calls": 0, "model_provider_tokens": 0,
    }
    output = OUT / "clean_cache_probe16_receipt.json"
    tmp = output.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    tmp.replace(output)
    print(json.dumps({"status": result["status"], "embedding_shape": result["embedding_shape"], "output": str(output)}))


if __name__ == "__main__":
    main()
