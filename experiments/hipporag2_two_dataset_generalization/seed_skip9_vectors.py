#!/usr/bin/env python3
"""Copy verified staged entity/fact vectors into an independent Clean index."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from audit import sha_file, write_json

MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"


def run(source: Path, branch: Path) -> dict:
    source, branch = source.resolve(), branch.resolve()
    audit = json.loads((branch / "staged_vector_reuse_audit.json").read_text())
    if audit["status"] != "PASS" or not all(x["exact_match"] for x in audit["datasets"].values()):
        raise ValueError("Exact staged vector reuse audit did not pass")
    result = {"status": "COPIED_VERIFIED", "datasets": {}}
    for dataset in ("2wiki", "musique"):
        item = audit["datasets"][dataset]
        locations = {}
        for kind in ("entity", "fact"):
            src = source / "early_embeddings" / dataset / f"{kind}_embeddings" / f"vdb_{kind}.parquet"
            expected = item[f"{kind}_parquet_sha256"]
            if sha_file(src) != expected:
                raise ValueError(f"{dataset}/{kind}: source parquet hash changed")
            target = branch / "clean_indexes" / dataset / MODEL_DIR / f"{kind}_embeddings" / f"vdb_{kind}.parquet"
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                if sha_file(target) != expected:
                    raise ValueError(f"{dataset}/{kind}: existing target hash mismatch")
            else:
                temporary = target.with_suffix(".parquet.tmp")
                if temporary.exists():
                    raise FileExistsError(temporary)
                shutil.copyfile(src, temporary)
                if sha_file(temporary) != expected:
                    raise ValueError(f"{dataset}/{kind}: copied parquet hash mismatch")
                temporary.replace(target)
            locations[kind] = {"source": str(src), "target": str(target),
                               "sha256": expected, "bytes": target.stat().st_size}
        result["datasets"][dataset] = locations
    write_json(branch / "seeded_vector_manifest.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("branch", type=Path)
    a = p.parse_args()
    result = run(a.source, a.branch)
    print(json.dumps(result, ensure_ascii=False))
