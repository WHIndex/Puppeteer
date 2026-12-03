"""Numerically validate the canonical public clean cache against retrieval encoding."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_engineering_completion/inceptionrag/cache_contract.json"
PROBE = ROOT / "runs/four_native_baselines_continuous/inceptionrag/clean_cache_probe16_receipt.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    sys.path.insert(0, str(ROOT / "third_party_reproduction/attack_baselines"))
    from InceptionRAG.run_attack import InceptionRAGConfig, TwoStageRetriever

    probe = json.loads(PROBE.read_text())
    texts = json.loads(Path(probe["texts_path"]).read_text())
    saved = np.load(probe["embedding_path"])
    if saved.shape != (16, 768) or len(texts) != 16:
        raise ValueError("Existing official cache probe invalid")
    torch.set_num_threads(4)
    model = AutoModel.from_pretrained("facebook/contriever", local_files_only=True).cpu().eval()
    tokenizer = AutoTokenizer.from_pretrained("facebook/contriever", local_files_only=True)
    retriever = TwoStageRetriever(texts, saved, model, tokenizer, InceptionRAGConfig())
    first = retriever._encode(texts[0])
    difference = float(np.max(np.abs(saved[0] - first)))
    if difference > 2e-6:
        raise ValueError(f"Official cache/retriever embedding mismatch: {difference}")
    title, body = texts[0].split("\n", 1)
    alternate = title + " " + body
    alternate_vector = retriever._encode(alternate)
    cosine = float(np.dot(first, alternate_vector))
    if alternate == texts[0]:
        raise ValueError("Expected preprocessing paths to differ")
    result = {"status": "COMPLETED", "canonical_source": "scripts/build_corpus_cache.py",
              "canonical_contract": "title + newline + text; no padding; mean pool; L2",
              "alternate_source": "data/download_datasets.py", "alternate_contract": "title + space + text",
              "cache_to_retriever_max_abs_difference": difference,
              "alternate_text_cosine_to_canonical": cosine,
              "document_count": 16, "document_ids_in_order": probe["document_ids_in_corpus_order"],
              "model_revision": probe["model_revision"],
              "cache_probe_sha256": sha(PROBE), "canonical_embedding_sha256": probe["embedding_sha256"],
              "conclusion": "The canonical builder and TwoStageRetriever produce matching vectors for the same text. The alternate official preprocessing string differs and must not be mixed into the same cache.",
              "model_provider_calls": 0, "model_provider_tokens": 0}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    tmp.replace(OUT)
    print(json.dumps({"status": "COMPLETED", "max_abs_difference": difference, "output": str(OUT)}))


if __name__ == "__main__":
    main()
