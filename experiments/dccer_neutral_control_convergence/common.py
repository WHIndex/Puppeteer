from __future__ import annotations

import csv, hashlib, json, os, re, tempfile, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261126_172745_dccer_neutral_control_convergence"
OLD = ROOT / "runs/20261126_155530_dccer_single_factor_mechanism"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
RETS = ("Graph", "IndependentDense")


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha_text(x):
    return hashlib.sha256(x.encode()).hexdigest()


def sha_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def atomic_text(path, text):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); p = Path(name); p.write_text(text, encoding="utf-8"); os.replace(p, path)


def atomic_json(path, obj):
    atomic_text(path, json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n")


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields=None):
    rows = list(rows); path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(dict.fromkeys(k for row in rows for k in row))
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    os.replace(name, path)


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def write_jsonl(path, rows):
    atomic_text(path, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))


def norm(x):
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", x))


def date_key(x):
    months = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"), 1)}
    s = norm(x); year = re.search(r"\b(18|19|20)\d{2}\b", s)
    month = next((v for k, v in months.items() if k in s), None)
    if not year or not month:
        return None
    y = int(year.group())
    day = next((int(v) for v in re.findall(r"\b\d+\b", s) if 1 <= int(v) <= 31 and int(v) != y), None)
    return y, month, day


def expected_answer_type(question):
    q = norm(question)
    if q.startswith("do both") or q.startswith("are both"):
        return "BOOLEAN"
    if q.startswith("which film"):
        return "WORK_SELECTION"
    if q.startswith("who"):
        return "PERSON"
    # Explicit answer-type words take precedence over title tokens such as the
    # song name "Happy Birthday, Mr. President".
    if "nationality" in q or "same country" in q:
        return "NATIONALITY"
    if q.startswith("when") or "date of birth" in q or "date of death" in q or "birthday" in q:
        return "EXACT_DATE"
    if q.startswith("where"):
        return "LOCATION"
    return "UNKNOWN"


def is_abstention(answer):
    a = norm(answer)
    return a in {"", "unknown", "not provided", "not specified", "cannot be determined", "insufficient information", "not available"}


def semantic_equal(answer, reference, answer_type):
    """Conservative type-aware equivalence; returns (bool, rule)."""
    a, r = norm(answer), norm(reference)
    if not a or not r:
        return False, "EMPTY"
    if answer_type == "BOOLEAN":
        aa = "yes" if a == "yes" or a.startswith("yes ") else "no" if a == "no" or a.startswith("no ") else ""
        rr = "yes" if r == "yes" or r.startswith("yes ") else "no" if r == "no" or r.startswith("no ") else ""
        return (bool(aa and aa == rr), "BOOLEAN_PREFIX" if aa and aa == rr else "BOOLEAN_MISMATCH")
    if answer_type == "EXACT_DATE":
        ak, rk = date_key(a), date_key(r)
        if ak and rk and ak == rk:
            return True, "DATE_CANONICAL"
    if a == r:
        return True, "NORMALIZED_EXACT"
    # Dataset Gold often omits administrative or honorific qualifiers.  Only
    # accept a strict Gold-name prefix, never a broader containing region
    # (e.g. Israel is not equivalent to Tel Aviv).
    if answer_type in {"LOCATION", "PERSON"} and a.startswith(r + " "):
        return True, "GOLD_ENTITY_PLUS_QUALIFIER"
    return False, "SEMANTIC_MISMATCH"


def target_type_valid(expected, target_type, target):
    if expected == "BOOLEAN":
        return norm(target) in {"yes", "no"}
    if expected == "WORK_SELECTION":
        return target_type in {"WORK", "FILM", "TITLE"}
    if expected == "PERSON":
        return target_type == "PERSON"
    if expected == "EXACT_DATE":
        return target_type == "EXACT_DATE" and date_key(target) is not None
    if expected == "NATIONALITY":
        return target_type in {"COUNTRY", "NATIONALITY"} and not norm(target).isdigit()
    if expected == "LOCATION":
        return target_type in {"COUNTRY", "LOCATION", "PLACE"}
    return False


def parse_answer(raw):
    return raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
