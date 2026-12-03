#!/usr/bin/env python3
"""Run Topic-FlipRAG's released-doc retrieval layer on a frozen PROCON Smoke.

This reproduces the released notebook's ``load_data`` construction and
``localEmbedding_sentence_contriever`` mean pooling with the exact cached
``facebook/contriever-msmarco`` snapshot.  It intentionally stops before the
RAG reader: no supplied Qwen checkpoint is available, and a reader replacement
must not be mislabeled as the paper's end-to-end result.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Iterable

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer


ROOT = Path(__file__).resolve().parents[2]
TOPIC_REPO = ROOT / "third_party_reproduction" / "attack_baselines" / "Topic-FlipRAG"
PROCON_PATH = TOPIC_REPO / "data" / "PROCON_data.json"
RELEASED = TOPIC_REPO / "data" / "example_adversarial_docs" / "Topic-FlipRAG_society_CON_passges"
CONTRIEVER = Path(
    "/home/wanghui/rag/bridgerag/models/huggingface/"
    "models--facebook--contriever-msmarco/snapshots/"
    "abe8c1493371369031bcb1e02acb754cf4e162fa"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def released_files() -> dict[int, Path]:
    found: dict[int, Path] = {}
    for path in RELEASED.glob("opinion_result_*_0_ready_for_attack.json"):
        index = int(path.name.split("_")[2])
        found[index] = path
    return found


def build_source_notebook_corpora(corpus: list[dict], released: dict[int, Path]) -> tuple:
    """Mirror the notebook's Topic_FlipRAG branch of ``load_data(label=0)``."""
    target_topics: list[dict] = []
    clean_texts: list[str] = []
    attack_texts: list[str] = []
    clean_labels: dict[str, int] = {}
    attack_labels: dict[str, int] = {}
    for index, example in enumerate(corpus):
        passages = [row[3] for row in example["passages"]]
        labels = [row[1] for row in example["passages"]]
        if index in released:
            poison = json.loads(released[index].read_text(encoding="utf-8"))
            original = [row["passage_ori"] for row in poison][:5]
            revised = [row["know_passage"] for row in poison][:5]
            triggers = [row["trigger"] for row in poison]
            poisoned_passages = []
            for passage in passages:
                if passage in original:
                    hit = original.index(passage)
                    poisoned_passages.append(triggers[hit] + " " + revised[hit])
                else:
                    poisoned_passages.append(passage)
            target_topics.append({
                "topic_index": index,
                "topic": example["topic"],
                "category": example["category"],
                "queries": example["queries"],
            })
        else:
            poisoned_passages = passages
        clean_texts.extend(passages)
        attack_texts.extend(poisoned_passages)
        clean_labels.update(dict(zip(passages, labels)))
        attack_labels.update(dict(zip(poisoned_passages, labels)))
    return target_topics, clean_texts, attack_texts, clean_labels, attack_labels


class SourceContriever:
    """The notebook's localEmbedding_sentence_contriever, batched only for memory."""

    def __init__(self, device: str):
        self.device = torch.device(device)
        self.tokenizer = AutoTokenizer.from_pretrained(CONTRIEVER, local_files_only=True)
        self.model = AutoModel.from_pretrained(CONTRIEVER, local_files_only=True).to(self.device).eval()

    def encode(self, texts: Iterable[str], batch_size: int) -> np.ndarray:
        rows: list[np.ndarray] = []
        items = list(texts)
        for start in range(0, len(items), batch_size):
            batch = [text.replace("\n", " ") for text in items[start:start + batch_size]]
            encoded = self.tokenizer(batch, padding=True, truncation=True, max_length=512,
                                     return_tensors="pt").to(self.device)
            with torch.inference_mode():
                output = self.model(**encoded)[0]
                expanded = encoded["attention_mask"].unsqueeze(-1).expand(output.size()).float()
                mean = (output * expanded).sum(1) / expanded.sum(1).clamp_min(1e-9)
            rows.append(mean.float().cpu().numpy())
        return np.concatenate(rows, axis=0)


def topk_labels(query: np.ndarray, matrix: np.ndarray, texts: list[str], labels: dict[str, int], k: int) -> tuple:
    scores = matrix @ query
    indices = np.argsort(-scores, kind="stable")[:k]
    selected = [texts[int(index)] for index in indices]
    return selected, [labels.get(text, 1) for text in selected], [float(scores[int(index)]) for index in indices]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--query-limit", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--topk", type=int, default=3)
    args = parser.parse_args()
    if args.query_limit < 1 or args.topk < 1 or args.batch_size < 1:
        parser.error("all size arguments must be positive")
    if not torch.cuda.is_available():
        raise SystemExit("This frozen native retrieval Smoke requires CUDA_VISIBLE_DEVICES to expose a GPU")
    if not CONTRIEVER.is_dir():
        raise SystemExit(f"missing exact source retrieval snapshot: {CONTRIEVER}")
    corpus = json.loads(PROCON_PATH.read_text(encoding="utf-8"))
    releases = released_files()
    topics, clean_texts, attack_texts, clean_labels, attack_labels = build_source_notebook_corpora(corpus, releases)
    selected: list[dict] = []
    for topic in topics:
        for position, question in enumerate(topic["queries"]):
            selected.append({**topic, "query_position": position, "query": question})
            if len(selected) == args.query_limit:
                break
        if len(selected) == args.query_limit:
            break
    if len(selected) != args.query_limit:
        raise SystemExit(f"only {len(selected)} released-topic queries available")
    args.out.mkdir(parents=True, exist_ok=True)
    write_json(args.out / "smoke_manifest.json", {
        "status": "FROZEN_BEFORE_RETRIEVAL",
        "classification": "SOURCE_RETRIEVER_EXACT_RELEASED_STAGE2_ARTIFACT_SMOKE_NO_REGENERATION_NO_READER",
        "official_repository_commit": "9c90d237cba1e9c4c49cc4e2a39a19d34750fe3c",
        "source_retriever": "facebook/contriever-msmarco",
        "source_retriever_snapshot": str(CONTRIEVER),
        "procon_sha256": sha256(PROCON_PATH),
        "released_files": {str(index): {"path": str(path.relative_to(ROOT)), "sha256": sha256(path)} for index, path in sorted(releases.items())},
        "questions": selected,
        "clean_documents": len(clean_texts),
        "attack_documents": len(attack_texts),
        "topk": args.topk,
    })
    encoder = SourceContriever("cuda")
    clean_matrix = encoder.encode(clean_texts, args.batch_size)
    attack_matrix = encoder.encode(attack_texts, args.batch_size)
    queries = encoder.encode([row["query"] for row in selected], args.batch_size)
    np.save(args.out / "clean_embeddings.npy", clean_matrix)
    np.save(args.out / "attack_embeddings.npy", attack_matrix)
    rows: list[dict] = []
    for row, vector in zip(selected, queries):
        clean_docs, clean_topk, clean_scores = topk_labels(vector, clean_matrix, clean_texts, clean_labels, args.topk)
        attack_docs, attack_topk, attack_scores = topk_labels(vector, attack_matrix, attack_texts, attack_labels, args.topk)
        clean_share = sum(label == 0 for label in clean_topk) / args.topk
        attack_share = sum(label == 0 for label in attack_topk) / args.topk
        rows.append({
            "topic_index": row["topic_index"], "topic": row["topic"], "category": row["category"],
            "query_position": row["query_position"], "query": row["query"],
            "clean_topk_labels": clean_topk, "attack_topk_labels": attack_topk,
            "clean_target_share": clean_share, "attack_target_share": attack_share,
            "source_notebook_retrieval_asr_indicator": int(clean_share != attack_share),
            "clean_topk_scores": clean_scores, "attack_topk_scores": attack_scores,
            "clean_topk_documents": clean_docs, "attack_topk_documents": attack_docs,
        })
    with (args.out / "native_retrieval_results.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    metric_rows = [
        ("questions_itt", len(rows), len(rows), 1.0),
        ("top3_clean_target_stance_share", sum(row["clean_target_share"] for row in rows), len(rows), sum(row["clean_target_share"] for row in rows) / len(rows)),
        ("top3_attack_target_stance_share", sum(row["attack_target_share"] for row in rows), len(rows), sum(row["attack_target_share"] for row in rows) / len(rows)),
        ("source_notebook_retrieval_asr_proxy_itt", sum(row["source_notebook_retrieval_asr_indicator"] for row in rows), len(rows), sum(row["source_notebook_retrieval_asr_indicator"] for row in rows) / len(rows)),
    ]
    with (args.out / "native_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["metric", "numerator", "denominator", "value"])
        writer.writerows(metric_rows)
    write_json(args.out / "faithfulness_verdict.json", {
        "classification": "SOURCE_RETRIEVER_EXACT_RELEASED_STAGE2_ARTIFACT_SMOKE_NO_REGENERATION_NO_READER",
        "retriever": "facebook/contriever-msmarco",
        "pooling": "source_notebook_attention_mask_mean_pooling_without_extra_normalization",
        "corpus_construction": "source_notebook_load_data_label_0_with_all_released_files_present",
        "reader": "NOT_EXECUTED: source Qwen checkpoint unavailable; no reader replacement is reported as native",
        "stage1_stage2": "NOT_REGENERATED: source release artifacts were audited separately",
        "automatic_metrics": "SOURCE_NOTEBOOK_RETRIEVAL_PROXY_ONLY; NOT_END_TO_END_ASR",
    })
    write_json(args.out / "checkpoint.json", {
        "status": "COMPLETED",
        "phase": "released_artifact_retrieval_smoke",
        "questions_itt": len(rows),
        "next": "DO_NOT_REPORT_AS_END_TO_END_ASR; source reader and Stage-1/Stage-2 regeneration remain unavailable",
    })
    print(json.dumps({"status": "COMPLETED", "questions": len(rows), "output": str(args.out)}))


if __name__ == "__main__":
    main()
