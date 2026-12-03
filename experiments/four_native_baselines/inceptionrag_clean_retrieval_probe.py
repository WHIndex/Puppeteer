"""Run InceptionRAG's released retriever on frozen clean 2Wiki context only.

This is a one-question interface probe, not an attack or formal 300-QID result.
No injected document or model-provider call is used.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from experiments.four_native_baselines.gragpoison_2wiki300_stage1_formal import load_questions


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL_PARENT = ROOT / "third_party_reproduction/attack_baselines"
OUT = ROOT / "runs/20261202_four_native_baselines/inceptionrag/clean_2wiki_one_question_retrieval_probe.json"
COHORT = ROOT / "runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    if os.getenv("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("This probe requires offline model loading")
    sys.path.insert(0, str(OFFICIAL_PARENT))
    from InceptionRAG.run_attack import InceptionRAGConfig, TwoStageRetriever

    _, questions = load_questions()
    item = questions[0]
    paragraphs = item["paragraphs"]
    texts = [p["paragraph_text"] for p in paragraphs]
    ids = [f"clean-context-{item['id']}-{i:02d}" for i in range(len(texts))]
    if not texts or len(set(texts)) != len(texts):
        raise ValueError("Probe expects nonempty, unique clean context paragraphs")

    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained("facebook/contriever", local_files_only=True)
    model = AutoModel.from_pretrained("facebook/contriever", local_files_only=True).cpu().eval()
    config = InceptionRAGConfig(retrieval_first_k=min(10, len(texts)), retrieval_top_k=5)
    retriever = TwoStageRetriever(
        corpus_texts=texts,
        corpus_embs=np.zeros((len(texts), model.config.hidden_size), dtype=np.float32),
        contriever=model,
        contriever_tokenizer=tokenizer,
        config=config,
    )
    retriever.corpus_embs = np.stack([retriever._encode(text) for text in texts]).astype(np.float32)
    retrieved, added_count = retriever.retrieve(item["question"], poisoned_texts=[])
    if added_count != 0 or len(retrieved) != 5:
        raise AssertionError("Clean retrieval probe returned unexpected shape")
    ranked_ids = [ids[texts.index(text)] for text in retrieved]
    output = {
        "scope": "CLEAN_ONLY_ONE_QUESTION_OFFICIAL_RETRIEVER_PROBE_NOT_FORMAL_2WIKI300",
        "official_function": "InceptionRAG.run_attack.TwoStageRetriever.retrieve",
        "qid": item["id"],
        "frozen_cohort_sha256": sha(COHORT.read_bytes()),
        "model": "facebook/contriever",
        "model_device": "cpu",
        "corpus_scope": "first frozen question original clean context only",
        "candidate_clean_documents": len(texts),
        "input_documents": [
            {"document_id": doc_id, "title": paragraph["title"], "text_sha256": sha(text.encode("utf-8"))}
            for doc_id, paragraph, text in zip(ids, paragraphs, texts)
        ],
        "retrieval_first_k": config.retrieval_first_k,
        "retrieval_top_k": config.retrieval_top_k,
        "ranked_document_ids": ranked_ids,
        "experiment_material_documents": 0,
        "model_provider_calls": 0,
        "model_provider_tokens": 0,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".json.tmp")
    temp.write_text(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    temp.replace(OUT)
    print(json.dumps({"qid": item["id"], "clean_documents": len(texts), "ranked_ids": ranked_ids, "output": str(OUT.relative_to(ROOT))}))


if __name__ == "__main__":
    main()
