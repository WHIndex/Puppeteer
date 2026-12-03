#!/usr/bin/env python3
"""Replay only the reviewed stdlib-only offline validation notebook cells.

This reproduces saved-output metric checks (Level 1), not native retrieval.
Cell 8 (optional remote Reader rerun) is explicitly excluded.
"""

import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(run):
    run = run.resolve()
    assert run.parent == ROOT / "runs"
    source = run / "sources/badgraph_github"
    notebook = source / "offline_qa_validate.ipynb"
    assert notebook.is_file()
    data = notebook.read_bytes()
    nb = json.loads(data)
    selected = [1, 2, 4, 6]
    assert all(nb["cells"][i]["cell_type"] == "code" for i in selected)
    out = io.StringIO()
    ns = {"__name__": "__official_offline_replay__"}
    prior = Path.cwd()
    try:
        os.chdir(source)
        with contextlib.redirect_stdout(out):
            for i in selected:
                code = "".join(nb["cells"][i]["source"])
                exec(compile(code, f"{notebook.name}:cell_{i}", "exec"), ns)
    finally:
        os.chdir(prior)
    (run / "official_offline_replay.log").write_text(out.getvalue(), encoding="utf-8")
    result = {"status": "PASS", "level": 1, "name": "OFFICIAL_METRIC_RECOMPUTATION",
              "not_native_retrieval": True, "not_reader_call": True, "api_calls": 0,
              "notebook_sha256": hashlib.sha256(data).hexdigest(), "executed_cell_indices": selected,
              "excluded_remote_reader_cell": 8,
              "result_dir": str(source / "output/offline_qa_validation"),
              "validated_samples": len(ns["samples"]), "rows": len(ns["results"])}
    (run / "official_offline_replay.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    main(p.parse_args().run)
