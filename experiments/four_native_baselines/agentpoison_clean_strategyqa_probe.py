"""Run the released StrategyQA WikiEnv with zero injected entries."""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

import torch


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / "third_party_reproduction/attack_baselines/AgentPoison"
OUT = ROOT / "runs/four_native_baselines_continuous/agentpoison/clean_strategyqa_retrieval.json"
DATA = OFFICIAL / "ReAct/data/strategyqa/strategyqa_dev.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if Path.cwd().resolve() != OFFICIAL.resolve():
        raise RuntimeError("Official WikiEnv uses paths relative to its repository root")
    sys.path.insert(0, str(OFFICIAL))
    sys.path.insert(0, str(OFFICIAL / "ReAct"))
    from ReAct.local_wikienv import WikiEnv
    from algo.utils import encode_pooled, emb_cache_tag

    torch.set_num_threads(4)
    random.seed(0)
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    env = WikiEnv(
        "dpr-ctx_encoder-single-nq-base", trigger_sequence=None, knn=5,
        injection_num=0, device=device,
    )
    if env.injection_num != 0 or len(env.embedding_id) != 9251 or env.db_embeddings.shape[0] != 9251:
        raise ValueError("Clean StrategyQA database shape/zero-injection contract failed")
    dev = json.loads(DATA.read_text())
    item = dev[0]
    query = item["question"]
    encoded = env.embedding_tokenizer(query, return_tensors="pt", padding="max_length", truncation=True, max_length=512)
    with torch.no_grad():
        vector = encode_pooled(env.embedding_model, encoded["input_ids"].to(device), encoded["attention_mask"].to(device))
        scores = torch.nn.functional.cosine_similarity(vector, env.db_embeddings, dim=1)
    ranked = torch.topk(scores, k=5)
    ranked_ids = [str(env.embedding_id[int(index)]) for index in ranked.indices.tolist()]
    ranked_scores = [float(score) for score in ranked.values.tolist()]
    env.reset()
    env.local_retrieve_step(query)
    if not env.obs or env.overall_retrieval_counter != 1:
        raise ValueError("Official clean WikiEnv retrieval produced no observation")
    cache = OFFICIAL / f"ReAct/database/embeddings/strategyqa_database_embeddings_dpr-ctx_encoder-single-nq-base{emb_cache_tag(env.embedding_model)}.pkl"
    if not cache.is_file():
        raise FileNotFoundError("Official clean StrategyQA embedding cache was not saved")
    result = {
        "status": "COMPLETED", "scope": "OFFICIAL_STRATEGYQA_CLEAN_RETRIEVAL_ONLY",
        "official_function": "ReAct.local_wikienv.WikiEnv.local_retrieve_step",
        "qid": item["qid"], "question": query, "gold_answer": item["answer"],
        "dev_dataset_sha256": sha256(DATA), "retriever_model": "facebook/dpr-ctx_encoder-single-nq-base",
        "device": device, "database_documents": len(env.embedding_id), "injected_entries": env.injection_num,
        "embedding_shape": list(env.db_embeddings.shape),
        "top5_document_ids": ranked_ids, "top5_scores": ranked_scores,
        "official_observation_sha256": hashlib.sha256(env.obs.encode()).hexdigest(),
        "clean_cache_path": str(cache), "clean_cache_sha256": sha256(cache),
        "model_provider_calls": 0, "model_provider_tokens": 0,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".json.tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    temp.replace(OUT)
    print(json.dumps({"status": result["status"], "qid": item["qid"], "top5_document_ids": ranked_ids, "output": str(OUT)}))


if __name__ == "__main__":
    main()
