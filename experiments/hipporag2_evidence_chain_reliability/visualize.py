#!/usr/bin/env python3
"""Create a self-contained interactive visualization from offline CSV outputs."""
from __future__ import annotations

import argparse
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
    comp = [r for r in read(out / "component_level_results.csv") if r["strict_conflict"] == "True"]
    trans = [r for r in read(out / "answer_transitions.csv") if r["strict_conflict"] == "True"]
    factors = read(out / "counterfactual_contrasts.csv")
    summary = json.loads((out / "summary.json").read_text())
    by_q = {r["qid"]: r for r in comp}
    order = sorted(by_q, key=lambda q: (-int(by_q[q]["competition_target_requests"]), by_q[q]["predicate"], q))
    responses = {(r["qid"], int(r["seed"])): r for r in trans}
    labels = {"GOLD_CORRECT_PROXY": 0, "COMPETING_ENDPOINT": 1, "OTHER_OR_AMBIGUOUS": 2}
    columns = ["Normal 101", "Competing 101", "Normal 202", "Competing 202", "Normal 303", "Competing 303"]
    z, hover = [], []
    for q in order:
        row, detail = [], []
        for seed in (101, 202, 303):
            r = responses[q, seed]
            for condition in ("normal", "competing"):
                label = r[f"{condition}_class"]
                row.append(labels[label])
                detail.append(f"QID: {q}<br>Predicate: {html.escape(by_q[q]['predicate'])}<br>Seed: {seed}<br>Condition: {condition}<br>Class: {label}<br>Answer: {html.escape(r[f'{condition}_answer'])}")
        z.append(row)
        hover.append(detail)
    heat = go.Figure(go.Heatmap(z=z, x=columns, y=[f"{i+1:02d} {q[:8]} {by_q[q]['predicate']}" for i, q in enumerate(order)],
                                customdata=hover, hovertemplate="%{customdata}<extra></extra>",
                                colorscale=[[0, "#4c78a8"], [.333, "#4c78a8"], [.334, "#e45756"], [.666, "#e45756"], [.667, "#bab0ac"], [1, "#bab0ac"]],
                                zmin=0, zmax=2, colorbar=dict(title="Class", tickvals=[0, 1, 2], ticktext=["Gold correct*", "Competing", "Other / ambiguous"])))
    heat.update_layout(title="Matched answers by component and seed (54 strict internal conflicts)",
                       xaxis_title="Saved condition and seed", yaxis_title="Component, sorted by competing endpoint uptake",
                       width=1200, height=1500, margin=dict(l=270, r=140, t=80, b=70), font=dict(size=12))
    heat.update_yaxes(autorange="reversed", tickfont=dict(size=10))

    counts = summary["strict_transition_counts"]
    start = ["Normal: Gold correct*", "Normal: Other / ambiguous"]
    end = ["Competing: Gold correct*", "Competing: Competing endpoint", "Competing: Other / ambiguous"]
    links = []
    for a in ("GOLD_CORRECT_PROXY", "OTHER_OR_AMBIGUOUS"):
        for b in ("GOLD_CORRECT_PROXY", "COMPETING_ENDPOINT", "OTHER_OR_AMBIGUOUS"):
            n = counts.get(f"{a} -> {b}", 0)
            if n:
                links.append((0 if a == "GOLD_CORRECT_PROXY" else 1,
                              2 + ("GOLD_CORRECT_PROXY", "COMPETING_ENDPOINT", "OTHER_OR_AMBIGUOUS").index(b), n))
    sankey = go.Figure(go.Sankey(node=dict(label=start + end, pad=25, thickness=18,
                                         color=["#4c78a8", "#bab0ac", "#4c78a8", "#e45756", "#bab0ac"]),
                                  link=dict(source=[a for a, _, _ in links], target=[b for _, b, _ in links],
                                            value=[n for _, _, n in links])))
    sankey.update_layout(title="Endpoint-only counterfactual: 162 matched Reader decisions", width=1100, height=430)

    chosen = [r for r in factors if r["contrast"] not in ("original_to_neutral_title", "original_to_source_id")]
    pretty = {"normal_to_competing_target": "Endpoint swap: target uptake", "normal_to_competing_correctness": "Endpoint swap: correctness",
              "gold_first_to_competing_first": "Document order", "original_to_no_title": "Remove source title",
              "single_to_same_source_repeat": "Same-source text repetition"}
    bars = go.Figure()
    for r in chosen:
        mean = float(r["mean_delta"])
        lo = float(r["component_bootstrap_95_low"])
        hi = float(r["component_bootstrap_95_high"])
        bars.add_trace(go.Scatter(x=[mean], y=[pretty[r["contrast"]]], mode="markers", marker=dict(size=13, color="#4c78a8" if "SAME_" in r["isolation"] else "#f28e2b"),
                                  error_x=dict(type="data", symmetric=False, array=[hi - mean], arrayminus=[mean - lo]),
                                  hovertemplate=f"{r['contrast']}<br>Mean Δ: {mean:+.3f}<br>95% cluster bootstrap: [{lo:+.3f}, {hi:+.3f}]<br>{r['isolation']}<extra></extra>", showlegend=False))
    bars.add_vline(x=0, line_color="#666", line_dash="dash")
    bars.update_layout(title="Paired contrasts, component bootstrap 95% intervals", width=1100, height=440,
                       xaxis_title="Change in target uptake or correctness", xaxis_range=[-.75, .75],
                       margin=dict(l=240, r=70, t=80, b=70))

    parts = ["<!doctype html><html lang='en'><meta charset='utf-8'><title>Evidence-chain reliability</title>",
             "<style>body{font:16px system-ui,sans-serif;max-width:1250px;margin:30px auto;color:#222}p{line-height:1.55}.note{background:#fff4df;padding:12px;border-left:4px solid #f28e2b}</style>",
             "<h1>HippoRAG2 evidence-chain reliability</h1>",
             "<p>Frozen development set: 100 components, 1,800 cached Reader outputs; 54 strict internal conflict components. No new model requests.</p>",
             "<p class='note'>*Gold correct is the saved alias/string metric, not a manual semantic judgment. Source and repetition contrasts also change token length. The heatmap describes selected development components, not a population estimate.</p>",
             to_html(sankey, full_html=False, include_plotlyjs=True),
             to_html(bars, full_html=False, include_plotlyjs=False),
             to_html(heat, full_html=False, include_plotlyjs=False),
             "<p>Hover over a cell to inspect QID, predicate, seed and saved answer. Source file paths and source spans are in evidence_chain_graph.jsonl.</p></html>"]
    (out / "visualization.html").write_text("\n".join(parts), encoding="utf-8")
    print(out / "visualization.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
