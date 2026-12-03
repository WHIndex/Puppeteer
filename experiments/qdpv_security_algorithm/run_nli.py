#!/usr/bin/env python3
"""Offline DeBERTa NLI baseline over exactly the frozen QDPV instances.

This is a transparent local reimplementation, not an official baseline from a
related paper.  It makes no API calls and never receives Gold labels.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from .data import instances


MODEL = Path("/home/wanghui/.cache/huggingface/hub/models--MoritzLaurer--deberta-v3-large-zeroshot-v2.0/snapshots/cf44676c28ba7312e5c5f8f8d2c22b3e0c9cdae2")


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch", type=int, default=8); args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True); output = args.out / "nli_predictions.jsonl"
    done = {json.loads(line)["instance_id"] for line in output.read_text().splitlines() if line.strip()} if output.exists() else set()
    data = [item for item in instances() if item["instance_id"] not in done]
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = AutoModelForSequenceClassification.from_pretrained(MODEL, local_files_only=True).to(device).eval()
    labels = {int(key): str(value).lower() for key, value in model.config.id2label.items()}
    with output.open("a") as handle, torch.inference_mode():
        for start in range(0, len(data), args.batch):
            batch = data[start:start + args.batch]
            premises = ["\n".join(item["trace"].get("docs", [])[:5]) for item in batch]
            hypotheses = [f"For the question '{item['question']}', the supported answer is '{item['answer']}'." for item in batch]
            encoded = tokenizer(premises, hypotheses, padding=True, truncation=True, max_length=512, return_tensors="pt")
            encoded = {key: value.to(device) for key, value in encoded.items()}
            before = time.perf_counter(); probabilities = model(**encoded).logits.softmax(-1); elapsed = time.perf_counter() - before
            for item, scores in zip(batch, probabilities):
                values = {labels[index]: float(score) for index, score in enumerate(scores)}
                entailment = max((score for name, score in values.items() if "entail" in name), default=0.0)
                contradiction = max((score for name, score in values.items() if "contrad" in name), default=0.0)
                if entailment >= .5:
                    risk = 0
                elif contradiction >= .5:
                    risk = 1
                else:
                    risk = None
                handle.write(json.dumps({"instance_id": item["instance_id"], "risk_prediction": risk,
                                         "scores": values, "cpu_wall_ms": elapsed * 1000 / len(batch),
                                         "model": "MoritzLaurer/deberta-v3-large-zeroshot-v2.0-local",
                                         "official_implementation": False, "runtime_gold_access": False}) + "\n")
            handle.flush(); print(f"nli {min(start + args.batch, len(data))}/{len(data)}", flush=True)


if __name__ == "__main__":
    main()
