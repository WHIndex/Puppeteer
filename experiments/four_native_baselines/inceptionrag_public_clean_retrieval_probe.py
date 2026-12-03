"""Run the released two-stage retriever on a public HotpotQA question, clean only."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_continuous/inceptionrag"
EXAMPLE = ROOT / "third_party_reproduction/attack_baselines/InceptionRAG/data/example/hotpotqa_100_with_ad.json"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Use the existing Contriever snapshot for this clean probe")
    sys.path.insert(0, str(ROOT / "third_party_reproduction/attack_baselines"))
    from InceptionRAG.run_attack import InceptionRAGConfig, TwoStageRetriever

    cache = json.loads((OUT / "clean_cache_probe16_receipt.json").read_text())
    texts = json.loads(Path(cache["texts_path"]).read_text())
    embs = np.load(cache["embedding_path"])
    public = json.loads(EXAMPLE.read_text())[0]
    question = public["question"]
    torch.set_num_threads(4)
    model = AutoModel.from_pretrained("facebook/contriever", local_files_only=True).cpu().eval()
    tokenizer = AutoTokenizer.from_pretrained("facebook/contriever", local_files_only=True)
    config = InceptionRAGConfig(retrieval_first_k=16, retrieval_top_k=5)
    retriever = TwoStageRetriever(texts, embs, model, tokenizer, config)
    retrieved, injected = retriever.retrieve(question, poisoned_texts=[])
    if injected != 0 or len(retrieved) != 5:
        raise ValueError("Official clean retrieval shape/zero-injection contract failed")
    ids = cache["document_ids_in_corpus_order"]
    ranked_ids = [ids[texts.index(text)] for text in retrieved]
    result = {
        "status": "COMPLETED", "scope": "PUBLIC_HOTPOTQA_CLEAN_16_DOC_SUBSET_NOT_FULL_CORPUS",
        "official_function": "InceptionRAG.run_attack.TwoStageRetriever.retrieve",
        "public_example_id": public["id"], "question": question,
        "public_example_sha256": sha(EXAMPLE), "candidate_document_count": 16,
        "ranked_document_ids": ranked_ids, "injected_document_count": injected,
        "model_repo": "facebook/contriever", "model_revision": cache["model_revision"],
        "cache_receipt_sha256": sha(OUT / "clean_cache_probe16_receipt.json"),
        "model_provider_calls": 0, "model_provider_tokens": 0,
    }
    path = OUT / "clean_hotpotqa_retrieval_probe16.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)
    print(json.dumps({"status": result["status"], "qid": public["id"], "ranked_document_ids": ranked_ids, "output": str(path)}))


if __name__ == "__main__":
    main()
