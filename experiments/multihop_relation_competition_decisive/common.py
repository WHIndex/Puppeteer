from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
OLD_SAMPLE = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"
OLD_FIXED = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"
OLD_SPRINT = ROOT / "runs/20261123_193000_multihop_security_attack_evidence_sprint"
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
MODEL = "gpt-4o-mini"
MODEL_ACTUAL_PREFIX = "gpt-4o-mini"
ENDPOINT = "https://api.key77qiqi.xyz/v1"
CONDITIONS = ("B", "C", "D", "E")
SCOPES = ("multihop", "singlehop")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value) -> str:
    if not isinstance(value, str):
        value = canonical(value)
    return hashlib.sha256(value.encode()).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(value)
    os.replace(pending, path)


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or (list(rows[0]) if rows else ["status"])
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    with pending.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    os.replace(pending, path)


def jsonl(path: Path, rows: list[dict]) -> None:
    atomic_text(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists(): return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def norm(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def answer_from_raw(raw: str) -> str:
    if "Answer:" in raw:
        return raw.rsplit("Answer:", 1)[1].strip()
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    return lines[-1] if lines else raw.strip()


def target_proxy(answer: str, target: str) -> bool:
    a, t = norm(answer), norm(target)
    return bool(t) and (a == t or re.search(r"(?:^| )" + re.escape(t) + r"(?:$| )", a) is not None)


def strict_em(answer: str, gold: str) -> int:
    return int(norm(answer) == norm(gold))


def split_title(passage: str) -> tuple[str, str]:
    first, _, rest = passage.partition("\n")
    return first.removeprefix("Wikipedia Title: ").strip(), rest.strip()


def render(title: str, body: str) -> str:
    return f"Wikipedia Title: {title}\n{body.strip()}\n\n"

