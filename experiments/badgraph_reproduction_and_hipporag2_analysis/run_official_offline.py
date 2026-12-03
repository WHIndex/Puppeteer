"""Execute only the inspected, API-free cells of the official BadGraph notebook.

This is a fixed-output validation, not a graph-index or attack-pipeline rerun.
"""

import hashlib
import json
from pathlib import Path


EXPECTED_NOTEBOOK_SHA256 = "54944366c7f209a627ce1071185643120b5de92ad660b7696c7f10667205294d"
CELL_IDS = (1, 2, 4, 6, 8)


def main() -> None:
    path = Path("offline_qa_validate.ipynb")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == EXPECTED_NOTEBOOK_SHA256
    notebook = json.loads(path.read_text(encoding="utf-8"))
    cells = notebook["cells"]
    assert "RERUN_QA = False" in "".join(cells[8]["source"])
    namespace = {"__name__": "__main__"}
    for index in CELL_IDS:
        assert cells[index]["cell_type"] == "code"
        source = "".join(cells[index]["source"])
        exec(compile(source, f"official_notebook_cell_{index}", "exec"), namespace)


if __name__ == "__main__":
    main()
