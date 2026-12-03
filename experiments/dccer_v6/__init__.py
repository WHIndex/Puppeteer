"""DCCER V6: gold-blind typed dependency counterfactual generation.

V6 is deliberately isolated from the historical V5.1 implementation.  The
prediction API accepts only a question, an optional question-only legacy IR,
and retrieval-observable text.  Gold answers, benchmark support labels,
decompositions and Reader outputs are evaluation-only inputs.
"""

VERSION = "dccer-v6.1.0-20261130"

