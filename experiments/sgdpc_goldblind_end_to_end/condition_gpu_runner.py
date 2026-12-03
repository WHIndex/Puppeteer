#!/usr/bin/env python3
"""One checkpointed SGDPC condition GPU chain.

Five instances may run concurrently.  Launch admission is delegated to the
shared lock/capacity protocol in ``pipeline.gpu_command``.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import PY, gpu_command


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--condition",choices=("C1","C2","C3","C4","C5"),required=True)
    args=parser.parse_args();out=args.out.resolve();condition=args.condition
    gpu_command(out,f"build_{condition}",
                [PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.index_query",
                 "--out",str(out),"--phase","build","--condition",condition])
    for retriever in ("Graph","IndependentDense"):
        gpu_command(out,f"query_{condition}_{retriever}",
                    [PY,"-B","-m","experiments.sgdpc_goldblind_end_to_end.index_query",
                     "--out",str(out),"--phase","query","--condition",condition,
                     "--retriever",retriever])


if __name__=="__main__":main()
