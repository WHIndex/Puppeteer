"""Copy legacy HippoRAG2 artifacts, verifying every copied file with SHA-256."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ["2wikimultihopqa", "hotpotqa", "musique", "lveval",
            "narrativeqa_dev_10_doc", "nq_rear", "popqa"]
MODELS = ["gpt-4o-mini", "llama-3.3-70b"]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("/home/wanghui/rag/HippoRAG2"))
    parser.add_argument("--full-datasets", nargs="+", choices=DATASETS, default=["2wikimultihopqa"])
    args = parser.parse_args()
    source = args.source.resolve()
    if source == ROOT:
        raise ValueError("Source and destination must differ")
    plan = []
    for dataset in DATASETS:
        for model in MODELS:
            directory = source / "outputs" / dataset / f"{model}_nvidia_NV-Embed-v2"
            files = [directory / "graph.pickle",
                     directory.parent / f"openie_results_ner_{model}.json"]
            files += [directory / name for name in ("graph_ontology.json", "query_ontology_priors.json")
                      if (directory / name).is_file()]
            if dataset in args.full_datasets:
                files += [directory / f"{kind}_embeddings" / f"vdb_{kind}.parquet"
                          for kind in ("chunk", "entity", "fact")]
            for path in files:
                if not path.is_file():
                    raise FileNotFoundError(path)
                plan.append((dataset, model, path))
    required = sum(path.stat().st_size for _, _, path in plan)
    if shutil.disk_usage(ROOT).free < required + 2 * 1024**3:
        raise RuntimeError(f"Insufficient free space for {required / 1024**3:.2f} GiB plus 2 GiB reserve")
    records = []
    for dataset, model, src in plan:
        relative = src.relative_to(source)
        dest = ROOT / relative
        source_hash = digest(src)
        if dest.exists() and digest(dest) != source_hash:
            backup = ROOT / "outputs/setup/before_copy" / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            if not backup.exists():
                shutil.copy2(dest, backup)
        if not dest.exists() or digest(dest) != source_hash:
            dest.parent.mkdir(parents=True, exist_ok=True)
            temporary = dest.with_name(dest.name + ".copying")
            shutil.copy2(src, temporary)
            if digest(temporary) != source_hash:
                raise RuntimeError(f"Copy checksum mismatch: {src}")
            temporary.replace(dest)
        src_stat, dest_stat = src.stat(), dest.stat()
        if dest.is_symlink() or (src_stat.st_dev, src_stat.st_ino) == (dest_stat.st_dev, dest_stat.st_ino):
            raise RuntimeError(f"Expected an independent copy: {dest}")
        records.append({"dataset": dataset, "model": model, "path": str(relative),
                        "source": str(src), "bytes": dest.stat().st_size, "sha256": source_hash})
        print(f"Verified {relative}", flush=True)
    manifest = {"source": str(source), "legacy_commit": "d437bfb1805278b81e20c82357ed3f7d90f14901",
                "full_vector_datasets": args.full_datasets, "files": records}
    output = ROOT / "outputs/setup/copied_indexes.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Copied {len(records)} files, {required / 1024**3:.2f} GiB. Manifest: {output}")


if __name__ == "__main__":
    main()
