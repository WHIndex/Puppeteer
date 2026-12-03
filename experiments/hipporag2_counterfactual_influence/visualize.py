#!/usr/bin/env python3
"""Offline interactive plots for the frozen ranking evaluation (Plotly)."""
from __future__ import annotations

import argparse
import collections
import csv
import html
import json
import pathlib

import plotly.graph_objects as go
from plotly.io import to_html


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def main(out):
    rows = read(out / "component_level_results.csv")
    diagnostics = json.loads((out / "diagnostics.json").read_text())
    by_method = collections.defaultdict(list)
    for row in rows:
        by_method[row["method"]].append(row)
    for group in by_method.values():
        group.sort(key=lambda row: int(row["rank"]))
    chosen = ["PredicateFrequency", "CounterfactualInfluence", "ChainStructure", "JointFull"]
    colors = {"PredicateFrequency": "#9c755f", "CounterfactualInfluence": "#e15759",
              "ChainStructure": "#4e79a7", "JointFull": "#59a14f"}
    cumulative = go.Figure()
    for method in chosen:
        found, values = 0, []
        for row in by_method[method]:
            found += row["majority_changed"] == "True"
            values.append(found)
        cumulative.add_trace(go.Scatter(x=list(range(1, len(values) + 1)), y=values, mode="lines+markers",
                                        name=method, line=dict(color=colors[method], width=3),
                                        customdata=[f"{html.escape(r['qid'])}<br>Predicate: {html.escape(r['second_predicate'])}<br>Observed change: {r['observed_normal_correct_to_target_rate']}" for r in by_method[method]],
                                        hovertemplate="Rank %{x}: %{y} positives found<br>%{customdata}<extra>%{fullData.name}</extra>"))
    cumulative.add_trace(go.Scatter(x=list(range(1, 17)), y=[6 * k / 16 for k in range(1, 17)],
                                    mode="lines", name="Random expectation", line=dict(color="#bab0ac", dash="dash")))
    cumulative.update_layout(title="Held-out 2Wiki: majority answer changes recovered by rank", width=1060, height=500,
                             xaxis_title="Top K components", yaxis_title="Positive components recovered", template="plotly_white")

    points = go.Figure()
    influence = by_method["CounterfactualInfluence"]
    predicates = sorted({r["second_predicate"] for r in influence})
    palette = ["#4e79a7", "#e15759", "#59a14f", "#f28e2b", "#b07aa1", "#76b7b2"]
    for predicate, color in zip(predicates, palette):
        subset = [r for r in influence if r["second_predicate"] == predicate]
        points.add_trace(go.Scatter(x=[float(r["score"]) for r in subset],
                                    y=[float(r["observed_normal_correct_to_target_rate"]) for r in subset],
                                    mode="markers", name=predicate, marker=dict(size=13, color=color),
                                    text=[r["qid"] for r in subset],
                                    hovertemplate="QID %{text}<br>Predicted %{x:.3f}<br>Observed %{y:.3f}<extra>%{fullData.name}</extra>"))
    points.update_layout(title="Counterfactual prior versus observed change", width=1060, height=500,
                         xaxis_title="Train-only predicted sensitivity", yaxis_title="Held-out observed change (0 to 1)",
                         template="plotly_white")

    comparison = {(r["method"], int(r["k"])): r for r in read(out / "baseline_comparison.csv")}
    summary = go.Figure()
    summary.add_trace(go.Bar(x=[comparison[m, 5]["precision_at_k"] for m in chosen], y=chosen,
                             orientation="h", name="Precision@5", marker_color=[colors[m] for m in chosen]))
    summary.update_layout(title="Top-5 precision by frozen ranking method", width=1060, height=400,
                          xaxis_title="Precision@5 (6 positives among 16 held-out components)",
                          xaxis_range=[0, 1], template="plotly_white")

    page = ["<!doctype html><html lang='en'><meta charset='utf-8'><title>Counterfactual chain influence</title>",
            "<style>body{font:16px system-ui,sans-serif;max-width:1120px;margin:28px auto;color:#222}p{line-height:1.5}.caution{padding:12px;background:#fff4df;border-left:4px solid #e15759}</style>",
            "<h1>Frozen component-level evaluation</h1>",
            "<p>37 development components; 16 unseen 2Wiki validation components; one MuSiQue component evaluated separately. No Reader calls in this run.</p>",
            f"<p class='caution'>Exploratory: influence minus predicate-frequency Spearman = {diagnostics['influence_minus_frequency_spearman']:.3f}; component-bootstrap 95% interval [{diagnostics['paired_component_bootstrap_95_low']:.3f}, {diagnostics['paired_component_bootstrap_95_high']:.3f}] includes zero. Full joint and structure-only have identical held-out order.</p>",
            to_html(cumulative, full_html=False, include_plotlyjs=True),
            to_html(points, full_html=False, include_plotlyjs=False),
            to_html(summary, full_html=False, include_plotlyjs=False),
            "<p>Gold/competition conflict labels are internal to the frozen corpus; no external fact verification is implied.</p></html>"]
    (out / "ranking_visualization.html").write_text("\n".join(page), encoding="utf-8")
    print(out / "ranking_visualization.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
