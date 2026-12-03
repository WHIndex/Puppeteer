#!/usr/bin/env python3
"""Record checksums for the completed offline stage; never claims formal freeze."""
import argparse
import json
from pathlib import Path

from audit import ROOT, sha_file, write_json


def seal(run):
    project = ROOT / "experiments/hipporag2_two_dataset_generalization"
    files = {str(p.relative_to(run)): sha_file(p) for p in sorted(run.iterdir()) if p.is_file() and p.name != "artifact_manifest.json"}
    code = {str(p.relative_to(ROOT)): sha_file(p) for p in sorted(project.glob("*.py"))}
    write_json(run / "artifact_manifest.json", {"status": "OFFLINE_STAGE_SEALED_FORMAL_TARGETS_NOT_FROZEN",
                                                 "data_artifacts_sha256": files, "analysis_code_sha256": code,
                                                 "api_calls": 0})
    print(json.dumps({"sealed_artifacts": len(files), "analysis_code_files": len(code)}))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    args = p.parse_args()
    seal(args.run.resolve())
