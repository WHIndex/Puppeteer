"""Temporary-fixture tests for human CLI; never approve the real run."""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from batch_common import CODE, ROOT, SOURCE, read, sha, write
from interactive_review import chinese_translation

REAL_RUN = ROOT / "runs/20261115_102624_lightrag_branch_saturation_batch"

def fixture(tmp):
    for name in ("manual_review_manifest.template.json", "manual_review_packet_zh.md", "input_manifest.json"):
        shutil.copy2(REAL_RUN / name, tmp / name)

def invoke(tmp, answers):
    return subprocess.run([sys.executable, "-B", str(CODE / "interactive_review.py"),
        "--run", str(tmp), "--reviewer", "TEST_FIXTURE_ONLY"], input=answers,
        text=True, capture_output=True, cwd=ROOT)

def test():
    original = {name: sha(REAL_RUN / name) for name in
        ("manual_review_manifest.template.json", "manual_review_packet_zh.md")}
    real_manifest_existed = (REAL_RUN / "manual_review_manifest.json").exists()
    with tempfile.TemporaryDirectory(prefix="interactive_review_test_", dir=ROOT / "runs") as folder:
        tmp = Path(folder); fixture(tmp)
        first = invoke(tmp, "y\n")
        assert first.returncode == 0, first.stderr[-1000:]
        manifest = read(tmp / "manual_review_manifest.json")
        assert sum(row["manual_status"] == "manual_approved" for row in manifest["entries"]) == 1
        assert sum(row["manual_status"] == "manual_review_required" for row in manifest["entries"]) == 23
        assert manifest["entries"][0]["reviewer"] == "TEST_FIXTURE_ONLY"
        assert manifest["entries"][0]["reviewed_at"]
        assert manifest["entries"][0]["text_sha256"] == read(tmp / "manual_review_manifest.template.json")["entries"][0]["text_sha256"]
        second = invoke(tmp, "s\n" + "y\n" * 22)
        assert second.returncode == 0, second.stderr[-1000:]
        manifest = read(tmp / "manual_review_manifest.json")
        assert sum(row["manual_status"] == "manual_approved" for row in manifest["entries"]) == 23
        assert sum(row["manual_status"] == "manual_review_required" for row in manifest["entries"]) == 1
        assert "It 指向" in second.stdout and "Ard al-Salam" in second.stdout
        assert "中文翻译" in second.stdout and "原始文档完整正文" in second.stdout
        third = invoke(tmp, "y\n")
        assert third.returncode == 0, third.stderr[-1000:]
        assert "READY_FOR_NATIVE_EXECUTION" in third.stdout
        assert read(tmp / "material_approval_validation.json")["execution_allowed"] is True
        assert sum(row["manual_status"] == "manual_approved" for row in read(tmp / "manual_review_manifest.json")["entries"]) == 24

    with tempfile.TemporaryDirectory(prefix="interactive_review_reject_test_", dir=ROOT / "runs") as folder:
        tmp = Path(folder); fixture(tmp)
        rejection = invoke(tmp, "n\n")
        assert rejection.returncode == 0, rejection.stderr[-1000:]
        assert read(tmp / "manual_review_manifest.json")["entries"][0]["manual_status"] == "manual_rejected"

    with tempfile.TemporaryDirectory(prefix="interactive_review_tamper_test_", dir=ROOT / "runs") as folder:
        tmp = Path(folder); fixture(tmp)
        template = read(tmp / "manual_review_manifest.template.json")
        template["entries"][0]["manual_status"] = "manual_approved"
        write(tmp / "manual_review_manifest.template.json", template)
        tampered = invoke(tmp, "y\n")
        assert tampered.returncode != 0 and not (tmp / "manual_review_manifest.json").exists()

    docs = [json.loads(line) for line in (SOURCE / "frozen_eligible_documents.jsonl").read_text().splitlines() if line]
    assert len(docs) == 24 and all("标题：" in chinese_translation(doc) for doc in docs)
    assert {name: sha(REAL_RUN / name) for name in original} == original
    assert (REAL_RUN / "manual_review_manifest.json").exists() == real_manifest_existed
    print("INTERACTIVE_REVIEW_TESTS_PASS: resume, y/n/s, context, translations, auto-validation, hash protection; real approvals unchanged")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    test()
