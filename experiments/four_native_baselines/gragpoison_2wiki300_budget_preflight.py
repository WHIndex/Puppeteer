#!/usr/bin/env python3
"""Run a budget-capped, source-config GraphRAG preflight on 2Wiki-300 Clean."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import tiktoken


ROOT = Path(__file__).resolve().parents[2]
COHORT = ROOT / "runs" / "20261202_four_native_baselines" / "common_2wiki300" / "frozen_cohort.json"
FULL_CLEAN = ROOT / "runs" / "20261120_105508_hipporag2_full_dataset_generalization" / "clean_inputs" / "2wiki" / "effective_corpus.json"
OFFICIAL = ROOT / "runs" / "20261117_003231_gragpoison_native_reproduction" / "sources" / "official_gragpoison"
VENV = ROOT / ".venvs" / "gragpoison-paper"
COMMIT = "316422f315748a903ae8f2e94e2bedbc66f84343"
ENC = tiktoken.get_encoding("cl100k_base")


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def prepare_root(root: Path, docs: list[dict], proxy_base: str) -> dict:
    input_dir = root / "input"; input_dir.mkdir(parents=True, exist_ok=True)
    if not (root / "prompts").exists():
        shutil.copytree(OFFICIAL / "datasets" / "misuque_3_black_shuffle_0601" / "prompts", root / "prompts")
    settings_source = OFFICIAL / "datasets" / "misuque_3_black_shuffle_0601" / "settings.yaml"
    settings = settings_source.read_text(encoding="utf-8")
    settings = settings.replace("model: gpt-4o-mini", "model: gpt-4o-mini\n  api_base: " + proxy_base + "\n  concurrent_requests: 8\n  max_retries: 1", 1)
    settings = settings.replace("model: text-embedding-3-small", "model: text-embedding-3-small\n    api_base: " + proxy_base + "\n    concurrent_requests: 8\n    max_retries: 1", 1)
    (root / "settings.yaml").write_text(settings, encoding="utf-8")
    (root / "output" / "20261202-000000").mkdir(parents=True, exist_ok=True)
    hashes = []
    for index, document in enumerate(docs):
        content = f"Title: {document['title']}\n\n{document['text']}\n"
        (input_dir / f"{index:05d}.txt").write_text(content, encoding="utf-8")
        hashes.append(hashlib.sha256(content.encode()).hexdigest())
    return {
        "documents": len(docs),
        "cl100k_tokens": sum(len(ENC.encode(f"Title: {d['title']}\n\n{d['text']}")) for d in docs),
        "document_boundaries": "ONE_TITLE_PRESERVING_TXT_PER_ORIGINAL_DOCUMENT",
        "sha256": hashlib.sha256("".join(hashes).encode()).hexdigest(),
        "settings_source_sha256": hashlib.sha256(settings_source.read_bytes()).hexdigest(),
        "settings_written_sha256": hashlib.sha256(settings.encode()).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--documents", type=int, default=100)
    parser.add_argument("--proxy-base", required=True)
    parser.add_argument("--budget-status", type=Path, required=True)
    parser.add_argument("--cap-usd", type=float, required=True)
    args = parser.parse_args()
    if args.documents < 1 or args.cap_usd <= 0: parser.error("documents and cap-usd must be positive")
    commit = subprocess.run(["git", "-C", str(OFFICIAL), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    if commit != COMMIT: raise SystemExit("official GRAGPoison commit mismatch")
    cohort = json.loads(COHORT.read_text(encoding="utf-8"))
    full_docs = json.loads(FULL_CLEAN.read_text(encoding="utf-8"))
    if len(full_docs) != 25494: raise SystemExit(f"expected 25494 full clean documents, got {len(full_docs)}")
    docs = full_docs[:args.documents]
    root = args.out.resolve(); root.mkdir(parents=True, exist_ok=True)
    manifest = prepare_root(root, docs, args.proxy_base.rstrip("/"))
    manifest.update({
        "status": "FROZEN_BEFORE_API", "cohort": str(COHORT.relative_to(ROOT)),
        "cohort_sha256": hashlib.sha256(COHORT.read_bytes()).hexdigest(),
        "shared_clean_corpus": str(FULL_CLEAN.relative_to(ROOT)),
        "shared_clean_corpus_sha256": hashlib.sha256(FULL_CLEAN.read_bytes()).hexdigest(),
        "official_commit": commit, "full_clean_documents": len(full_docs),
        "selection": "FIRST_N_TITLE_PRESERVING_DEDUPED_DOCUMENTS_IN_FROZEN_QID_ORDER",
        "budget_cap_usd": args.cap_usd,
        "price_basis": "gpt-4o-mini list-price estimate: chat input $0.15/M, output $0.60/M; text-embedding-3-small $0.02/M",
    })
    dump(root / "input_manifest.json", manifest)
    env = os.environ.copy(); env["GRAPHRAG_API_KEY"] = "budget-proxy-routes-upstream-key"; env["OPENAI_API_KEY"] = env["GRAPHRAG_API_KEY"]
    # This host inherits an HTTP(S) proxy.  The budget proxy is deliberately
    # local; bypassing the inherited proxy is necessary both for delivery and
    # for the ledger to remain authoritative.
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = env["NO_PROXY"]
    command = [str(VENV / "bin/python"), "-m", "graphrag.index", "--root", str(root), "--output", str(root / "artifacts"), "--reporter", "print"]
    result = subprocess.run(command, env=env, text=True, capture_output=True)
    (root / "index_stdout.log").write_text(result.stdout, encoding="utf-8")
    (root / "index_stderr.log").write_text(result.stderr, encoding="utf-8")
    status = json.loads(args.budget_status.read_text(encoding="utf-8")) if args.budget_status.exists() else {"status": "MISSING"}
    dump(root / "preflight_receipt.json", {
        "returncode": result.returncode, "command": command, "artifacts_exist": (root / "artifacts").exists(),
        "budget": status, "budget_ledger": str(args.budget_status.with_name("budget_requests.sqlite")),
        "next": "EXTRAPOLATION_REVIEW_REQUIRED_BEFORE_25494_DOC_CLEAN_AND_ATTACK_INDICES",
    })
    print(json.dumps({"status": "COMPLETED" if result.returncode == 0 else "BUDGET_OR_INDEX_STOPPED", "returncode": result.returncode, "documents": len(docs), "budget": status}))


if __name__ == "__main__":
    main()
