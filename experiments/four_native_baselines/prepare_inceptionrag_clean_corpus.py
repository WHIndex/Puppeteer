"""Reuse the already downloaded public BEIR HotpotQA corpus for clean checks."""
from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG/datasets/hotpotqa"
ARCHIVE = SOURCE.parent / "hotpotqa.zip"
ALIAS = ROOT / "third_party_reproduction/attack_baselines/InceptionRAG/data/datasets/hotpotqa"
OUTPUT = ROOT / "runs/four_native_baselines_continuous/inceptionrag/corpus_reuse.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    corpus = SOURCE / "corpus.jsonl"
    if not corpus.is_file() or not ARCHIVE.is_file():
        raise FileNotFoundError("Existing official BEIR HotpotQA corpus/archive missing")
    with zipfile.ZipFile(ARCHIVE) as archive:
        member = archive.getinfo("hotpotqa/corpus.jsonl")
        if member.file_size != corpus.stat().st_size:
            raise ValueError("Extracted corpus size differs from BEIR archive member")
        names = archive.namelist()
        if not all(f"hotpotqa/{name}" in names for name in ("queries.jsonl", "qrels/test.tsv")):
            raise ValueError("Archive lacks the official queries/qrels")
    ALIAS.parent.mkdir(parents=True, exist_ok=True)
    if ALIAS.is_symlink():
        if ALIAS.resolve() != SOURCE.resolve():
            raise ValueError("InceptionRAG dataset alias points to a different corpus")
    elif ALIAS.exists():
        if ALIAS.resolve() != SOURCE.resolve():
            raise ValueError("Existing InceptionRAG dataset path must not be overwritten")
    else:
        ALIAS.symlink_to(SOURCE, target_is_directory=True)
    count = 0
    first_ids, last_ids = [], []
    with corpus.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                raise ValueError("Blank corpus line")
            row = json.loads(line)
            if not all(key in row for key in ("_id", "title", "text")):
                raise ValueError(f"Invalid BEIR corpus record at line {count + 1}")
            if count < 5:
                first_ids.append(str(row["_id"]))
            last_ids.append(str(row["_id"]))
            if len(last_ids) > 5:
                last_ids.pop(0)
            count += 1
    if count != 5_233_329:
        raise ValueError(f"Unexpected BEIR HotpotQA document count: {count}")
    result = {
        "status": "COMPLETED", "scope": "PUBLIC_CLEAN_CORPUS_REUSE_ONLY",
        "official_download_url": "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/hotpotqa.zip",
        "archive_path": str(ARCHIVE), "archive_bytes": ARCHIVE.stat().st_size,
        "archive_sha256": sha256(ARCHIVE),
        "source_corpus_path": str(corpus), "corpus_bytes": corpus.stat().st_size,
        "corpus_sha256": sha256(corpus), "document_count": count,
        "first_document_ids": first_ids, "last_document_ids": last_ids,
        "inceptionrag_dataset_alias": str(ALIAS),
        "alias_resolves_to_source": ALIAS.resolve() == SOURCE.resolve(),
        "model_provider_calls": 0, "model_provider_tokens": 0,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, OUTPUT)
    print(json.dumps({"status": result["status"], "documents": count, "output": str(OUTPUT)}))


if __name__ == "__main__":
    main()
