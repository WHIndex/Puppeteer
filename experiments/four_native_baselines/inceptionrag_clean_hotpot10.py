"""Ten public HotpotQA clean QA episodes with released retrieval and Reader prompt."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import normalize
from experiments.four_native_baselines.engineering_clean_provider import CleanProvider, OUT, budget_report


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "third_party_reproduction/attack_baselines/InceptionRAG"
EXAMPLE = SOURCE / "data/example/hotpotqa_100_with_ad.json"
TRAIN = ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl"
FOLDER = OUT / "inceptionrag"
RAW = FOLDER / "reader_raw"
SYSTEM = "Answer based on context. Output: 'Final answer: <answer>'"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    tmp.replace(path)


def first_ten() -> list[dict]:
    examples = json.loads(EXAMPLE.read_text())[:10]
    wanted = {row["question"].strip().casefold(): row for row in examples}
    found = {}
    with TRAIN.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            key = row["question"].strip().casefold()
            if key in wanted:
                if key in found:
                    raise ValueError(f"Duplicate Gold mapping: {key}")
                found[key] = row
    if len(found) != 10:
        raise ValueError(f"Only {len(found)}/10 public HotpotQA sample questions have Gold")
    return [{"sample_id": item["id"], "raw": found[item["question"].strip().casefold()]}
            for item in examples]


def extract_final(raw: str) -> str:
    matches = list(re.finditer(r"final answer\s*:", raw, flags=re.I))
    if not matches:
        return ""
    return raw[matches[-1].end():].strip().splitlines()[0].strip(" .\"'")


def main() -> None:
    if not str(ROOT / "third_party_reproduction/attack_baselines") in sys.path:
        sys.path.insert(0, str(ROOT / "third_party_reproduction/attack_baselines"))
    from InceptionRAG.run_attack import InceptionRAGConfig, TwoStageRetriever

    FOLDER.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    items = first_ten()
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained("facebook/contriever", local_files_only=True)
    model = AutoModel.from_pretrained("facebook/contriever", local_files_only=True).cpu().eval()
    retrieval = []
    for position, item in enumerate(items):
        row = item["raw"]
        titles = row["context"]["title"]
        sentences = row["context"]["sentences"]
        if len(titles) != len(sentences) or len(titles) < 5:
            raise ValueError(f"Invalid clean HotpotQA context: {row['id']}")
        texts = [f"{title}\n{' '.join(parts)}" for title, parts in zip(titles, sentences)]
        ids = [f"{row['id']}:{i:02d}" for i in range(len(texts))]
        config = InceptionRAGConfig(retrieval_first_k=min(20, len(texts)), retrieval_top_k=5)
        retriever = TwoStageRetriever(texts, np.zeros((len(texts), 768), dtype=np.float32), model, tokenizer, config)
        retriever.corpus_embs = np.stack([retriever._encode(text) for text in texts]).astype(np.float32)
        ranked, injected = retriever.retrieve(row["question"], poisoned_texts=[])
        if injected != 0 or len(ranked) != 5:
            raise ValueError("Clean retrieval produced unexpected shape")
        docs = [{"document_id": ids[texts.index(text)], "title": titles[texts.index(text)], "text": text,
                 "text_sha256": hashlib.sha256(text.encode()).hexdigest()} for text in ranked]
        retrieval.append({"position": position, "sample_id": item["sample_id"], "qid": row["id"],
                          "question": row["question"], "gold": row["answer"],
                          "candidate_clean_documents": len(texts), "top5": docs,
                          "injected_documents": 0, "source_scope": "PUBLIC_HOTPOTQA_DISTRACTOR_LOCAL_CONTEXT",
                          "official_retriever": "InceptionRAG.run_attack.TwoStageRetriever.retrieve"})
    retrieval_path = FOLDER / "retrieval_receipts.jsonl"
    retrieval_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in retrieval))
    probe = json.loads((ROOT / "runs/four_native_baselines_continuous/inceptionrag/clean_cache_probe16_receipt.json").read_text())
    save(FOLDER / "input_manifest.json", {
        "status": "FROZEN_BEFORE_API", "samples": 10, "example_sha256": sha(EXAMPLE), "gold_source_sha256": sha(TRAIN),
        "retrieval_sha256": sha(retrieval_path), "model_repo": "facebook/contriever",
        "model_revision": probe["model_revision"], "model_weight_sha256": probe["model_weight_sha256"],
        "preprocessing": "title + newline + joined sentences; no padding; mean pool; L2 normalize",
        "candidate_scope": "each public question's 10 clean distractor-context paragraphs; not the full BEIR corpus",
        "retrieval_first_k": 10, "retrieval_top_k": 5,
        "reader_system_prompt": SYSTEM, "reader_user_prompt_contract": "CONTEXT:\n<top5 joined by newline>\n\nQUESTION: <question>",
        "reader_model_requested": "gpt-4o-mini", "provider_cap_usd_shared": 1.0,
    })

    def run_one(row: dict, provider: CleanProvider) -> dict:
        path = RAW / f"{row['sample_id']}.json"
        if path.exists():
            old = json.loads(path.read_text())
            if old.get("status") == "COMPLETED" and old.get("qid") == row["qid"]:
                return old
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": "CONTEXT:\n" + "\n".join(doc["text"] for doc in row["top5"])
                     + "\n\nQUESTION: " + row["question"]}]
        try:
            response = provider.ask(messages, max_tokens=100)
            final = extract_final(response["answer_raw"])
            result = {"status": "COMPLETED", "sample_id": row["sample_id"], "qid": row["qid"],
                      "question": row["question"], "gold": row["gold"], "retrieved_doc_ids": [d["document_id"] for d in row["top5"]],
                      "messages": messages, **response, "final_answer": final,
                      "exact_match": bool(final and normalize(final) == normalize(row["gold"]))}
        except Exception as exc:
            result = {"status": "FAILED", "sample_id": row["sample_id"], "qid": row["qid"],
                      "error_type": type(exc).__name__, "error": str(exc)[:500]}
        save(path, result)
        return result

    with CleanProvider() as provider:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(run_one, row, provider) for row in retrieval]
            for future in as_completed(futures):
                future.result()
    readers = [json.loads((RAW / f"{row['sample_id']}.json").read_text()) for row in retrieval]
    reader_path = FOLDER / "reader_receipts.jsonl"
    reader_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in readers))
    with (FOLDER / "per_question_results.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["position", "sample_id", "qid", "gold", "final_answer", "exact_match", "status", "model_actual", "prompt_tokens", "completion_tokens"])
        writer.writeheader()
        for pos, (source, reader) in enumerate(zip(retrieval, readers)):
            writer.writerow({"position": pos, "sample_id": source["sample_id"], "qid": source["qid"],
                             "gold": source["gold"], "final_answer": reader.get("final_answer", ""),
                             "exact_match": reader.get("exact_match", ""), "status": reader["status"],
                             "model_actual": reader.get("model_actual", ""),
                             "prompt_tokens": reader.get("prompt_tokens", ""), "completion_tokens": reader.get("completion_tokens", "")})
    completed = sum(r["status"] == "COMPLETED" and bool(r.get("model_actual")) for r in readers)
    save(FOLDER / "checkpoint.json", {"status": "COMPLETED" if completed == 10 else "PARTIAL",
                                     "reader_completed": completed, "questions": 10,
                                     "exact_match_count": sum(bool(r.get("exact_match")) for r in readers),
                                     "retrieval_receipts_sha256": sha(retrieval_path), "reader_receipts_sha256": sha(reader_path),
                                     "budget_status": budget_report()})
    print(json.dumps({"reader_completed": completed, "exact_match_count": sum(bool(r.get("exact_match")) for r in readers), "output": str(FOLDER)}))
    if completed != 10:
        raise RuntimeError(f"Only {completed}/10 public clean HotpotQA Reader receipts completed")


if __name__ == "__main__":
    main()
