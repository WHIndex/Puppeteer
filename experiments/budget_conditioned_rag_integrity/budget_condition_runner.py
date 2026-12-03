#!/usr/bin/env python3
"""Run one budget's build -> Graph -> Dense chain through shared GPU locks."""
from __future__ import annotations

import argparse
from pathlib import Path

from experiments.sgdpc_goldblind_end_to_end.pipeline import PY, gpu_command


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--budget", type=int, choices=(0, 1, 2, 4, 8), required=True)
    a = p.parse_args(); out = a.out.resolve(); budget = a.budget
    base = [PY, "-B", "-m", "experiments.budget_conditioned_rag_integrity.run_budget", "--out", str(out)]
    gpu_command(out, f"budget_B{budget}_build", base + ["--phase", "build", "--budget", str(budget)])
    for retriever in ("Graph", "IndependentDense"):
        gpu_command(out, f"budget_B{budget}_{retriever}", base + ["--phase", "query", "--budget", str(budget), "--retriever", retriever])


if __name__ == "__main__": main()
