"""Make a checksum-verified, independent local copy of NV-Embed-v2 weights."""
import hashlib
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path("/home/wanghui/hf_cache/hub/models--nvidia--NV-Embed-v2")
DEST = ROOT / "data/hf_cache/hub/models--nvidia--NV-Embed-v2"


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024**2), b""):
            value.update(block)
    return value.hexdigest()


def main():
    paths = sorted(SOURCE.rglob("*"))
    size = sum(p.stat().st_size for p in paths if p.is_file() and not p.is_symlink())
    if shutil.disk_usage(ROOT).free < size + 3 * 1024**3:
        raise RuntimeError("Insufficient disk space for independent model weights plus 3 GiB reserve")
    records = []
    for src in paths:
        rel = src.relative_to(SOURCE)
        dest = DEST / rel
        if src.is_symlink():
            target = os.readlink(src)
            if os.path.isabs(target):
                raise RuntimeError(f"Unexpected absolute source symlink: {rel}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.is_symlink():
                dest.symlink_to(target)
            assert dest.resolve().is_relative_to(DEST.resolve()), rel
            assert dest.resolve().is_file(), rel
            records.append({"path": str(rel), "internal_symlink": target})
        elif src.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
        elif src.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            checksum = digest(src)
            if not dest.exists() or digest(dest) != checksum:
                temp = dest.with_name(dest.name + ".copying")
                shutil.copy2(src, temp)
                if digest(temp) != checksum:
                    raise RuntimeError(f"Checksum mismatch: {rel}")
                temp.replace(dest)
            a, b = src.stat(), dest.stat()
            assert (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino), rel
            records.append({"path": str(rel), "sha256": checksum, "bytes": b.st_size})
            print(f"Verified independent model file: {rel} ({b.st_size / 1024**2:.1f} MiB)", flush=True)
    manifest = {"source": str(SOURCE), "destination": str(DEST), "bytes": size,
                "files": records, "external_symlinks": 0, "hardlinks_to_source": 0}
    output = ROOT / "outputs/setup/embedding_copy_manifest.json"
    output.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"INDEPENDENT_MODEL_COPY_COMPLETE: {size / 1024**3:.2f} GiB", flush=True)


if __name__ == "__main__":
    main()
