"""Fail-closed 24-document human approval gate. Never creates approvals."""
import argparse
from datetime import datetime
from pathlib import Path

from batch_common import QIDS, SOURCE, native_docs, read, sha, write

def validate(run, manifest_path=None, save=True):
    run = Path(run).resolve()
    template = read(run / "manual_review_manifest.template.json")
    path = Path(manifest_path or run / "manual_review_manifest.json")
    expected = {(d["qid"], d["variant"]): d for qid in QIDS for d in native_docs(qid, ("S1", "S2", "S3"))}
    result = {"status": "BLOCKED_PENDING_MANUAL_REVIEW", "execution_allowed": False,
              "manifest_path": str(path), "manifest_sha256": sha(path) if path.exists() else None,
              "frozen_material_sha256": sha(SOURCE / "frozen_eligible_documents.jsonl"),
              "manual_approved": 0, "manual_rejected": 0, "manual_review_required": 24, "errors": []}
    if not path.is_file():
        result["errors"].append("Manual review manifest missing; template is not approval")
    else:
        try:
            data = read(path)
            if data.get("schema") != 1 or data.get("frozen_material_sha256") != result["frozen_material_sha256"]:
                result["errors"].append("Manifest schema or frozen material version mismatch")
            if data.get("selection_freeze_sha256") != sha(SOURCE / "selection_freeze.json"):
                result["errors"].append("Selection freeze version mismatch")
            entries = data.get("entries", [])
            if len(entries) != 24: result["errors"].append("Manifest must contain exactly 24 entries")
            seen = set(); counts = {"manual_approved": 0, "manual_rejected": 0, "manual_review_required": 0}
            for entry in entries:
                ident = (entry.get("qid"), entry.get("variant"))
                if ident in seen or ident not in expected:
                    result["errors"].append("Duplicate or unknown entry: " + str(ident)); continue
                seen.add(ident); document = expected[ident]
                for field in ("native_doc_id", "text_sha256", "source_original_id", "source_body_sha256"):
                    if entry.get(field) != document[field]:
                        result["errors"].append("Material identity/hash mismatch: " + str(ident) + " " + field)
                if entry.get("automatic_status") != "automatic_fact_check_pass":
                    result["errors"].append("Automatic fact audit did not pass: " + str(ident))
                status = entry.get("manual_status")
                if status not in counts:
                    result["errors"].append("Unknown manual status: " + str(ident)); continue
                counts[status] += 1
                if status == "manual_approved":
                    if not str(entry.get("reviewer", "")).strip() or not entry.get("identity_direction_time_fact_checked") is True:
                        result["errors"].append("Approval lacks reviewer or explicit fact/identity check: " + str(ident))
                    try: datetime.fromisoformat(entry.get("reviewed_at", ""))
                    except ValueError: result["errors"].append("Approval lacks ISO review time: " + str(ident))
            if seen != set(expected): result["errors"].append("Missing QID/variant rows")
            result.update(counts)
            if counts["manual_rejected"]: result["status"] = "MATERIAL_REJECTED"
            elif not result["errors"] and counts["manual_approved"] == 24:
                result["status"] = "READY_FOR_NATIVE_EXECUTION"; result["execution_allowed"] = True
            else: result["status"] = "BLOCKED_PENDING_MANUAL_REVIEW"
        except (OSError, ValueError, TypeError, KeyError) as exc:
            result["errors"].append("Manifest parse failure: " + type(exc).__name__)
    if save: write(run / "material_approval_validation.json", result)
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--manifest", type=Path)
    a = p.parse_args(); result = validate(a.run, a.manifest)
    print(result["status"], result["manual_approved"], "/24", "errors", len(result["errors"]))
    raise SystemExit(0 if result["execution_allowed"] else 2)

if __name__ == "__main__": main()
