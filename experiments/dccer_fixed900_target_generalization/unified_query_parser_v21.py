"""Conservative V2.1 selector: never replace an executable V1 plan.

The rule is dataset-agnostic and Gold-blind.  V2 relation expansion is used
only to turn a PARTIAL/UNSUPPORTED V1 parse into a complete plan.  This keeps
the mature 2Wiki behavior while adding cross-dataset coverage without using a
benchmark-specific switch or post-hoc correctness label.
"""
from __future__ import annotations
from typing import Any,Mapping,Sequence
from experiments.dccer_cross_dataset_generalization.unified_query_ir import QueryStatus,UnifiedQueryIR
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question as parse_v1
from .unified_query_parser_v2 import parse_question_v2

VERSION='dccer-fixed900-unified-query-parser-v2.1-conservative-20261129'

def parse_question_v21(question:str,observable_hints:Sequence[Mapping[str,Any]]|None=None)->UnifiedQueryIR:
 base=parse_v1(question,observable_hints)
 if base.status==QueryStatus.COMPLETE:return base
 expanded=parse_question_v2(question,observable_hints)
 return expanded if expanded.status==QueryStatus.COMPLETE else base

