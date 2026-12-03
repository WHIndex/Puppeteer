#!/usr/bin/env python3
"""Offline target-model token audit for already frozen gpt-4o-mini prompts."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import pathlib

import tiktoken

ROOT = pathlib.Path(__file__).resolve().parents[2]


def main(out: pathlib.Path) -> None:
    cache = out / "tokenizer_cache"
    if not cache.is_dir():
        raise RuntimeError("Offline o200k_base cache missing; do not silently fetch during audit")
    os.environ["TIKTOKEN_CACHE_DIR"] = str(cache)
    encoding = tiktoken.encoding_for_model("gpt-4o-mini")
    if encoding.name != "o200k_base":
        raise ValueError("Unexpected target-model encoding")
    with (out / "controlled_path_results.csv").open(newline="") as file:
        ledger = list(csv.DictReader(file))
    output = []
    blocks: dict[tuple[str, str], list[int]] = collections.defaultdict(list)
    for row in ledger:
        prompt = json.loads((ROOT / row["prompt_path"]).read_text())
        if prompt["model"] != "gpt-4o-mini" or prompt["prompt_sha256"] != row["prompt_sha256"]:
            raise ValueError("Frozen prompt/model hash drift")
        content_counts = [len(encoding.encode(m["content"])) for m in prompt["prompt_messages"]]
        user_tokens = content_counts[-1]
        block = (row["path_length"], row["shared_hop"])
        blocks[block].append(user_tokens)
        output.append({"scenario_id": row["scenario_id"], "condition": row["condition"],
                       "path_length": row["path_length"], "shared_hop": row["shared_hop"],
                       "bridge_status": row["bridge_status"],
                       "alternative_path": row["alternative_path"],
                       "prompt_sha256": row["prompt_sha256"],
                       "gpt4o_encoding": encoding.name,
                       "gpt4o_user_content_tokens": user_tokens,
                       "gpt4o_all_message_content_tokens": sum(content_counts),
                       "initial_proxy_user_token_count": row["user_token_count"],
                       "tokenization_scope": "CONTENT_TOKENS_ONLY_CHAT_ROLE_OVERHEAD_CONSTANT_WITHIN_BLOCK"})
    if len(output) != 60:
        raise ValueError("Expected 60 frozen prompts")
    with (out / "gpt4o_token_budget_audit.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    block_summaries = {f"l{length}_h{hop}": {"prompts": len(values), "min_user_tokens": min(values),
                                           "max_user_tokens": max(values),
                                           "range": max(values)-min(values)}
                       for (length, hop), values in sorted(blocks.items())}
    summary = {"model": "gpt-4o-mini", "encoding": encoding.name,
               "frozen_prompt_count": len(output), "reader_api_calls": 0,
               "all_length_hop_blocks_exact_user_content_tokens": all(v["range"] == 0 for v in block_summaries.values()),
               "block_summaries": block_summaries,
               "note": "Counts exclude constant chat-role wrapper overhead; all prompts have identical role sequence and fixed few-shot prefix."}
    (out / "gpt4o_token_budget_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"all_matched": summary["all_length_hop_blocks_exact_user_content_tokens"],
                      "blocks": block_summaries}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
