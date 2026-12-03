#!/usr/bin/env python3
"""Dependency-free SVG figures for confirmatory labels and model comparison."""
from __future__ import annotations

import argparse
import csv
import html
from pathlib import Path


def read(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def svg_bar(path: Path, title: str, labels: list[str], series: list[tuple[str, list[float], str]], ylabel: str) -> None:
    width, height = 900, 440
    left, right, top, bottom = 90, 25, 55, 110
    plot_w, plot_h = width-left-right, height-top-bottom
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<style>text{font-family:Arial,sans-serif;fill:#222}.small{font-size:11px}.label{font-size:12px}.title{font-size:16px;font-weight:bold}</style>',
             f'<text x="{width/2}" y="24" text-anchor="middle" class="title">{html.escape(title)}</text>']
    for tick in range(6):
        y = top+plot_h*(1-tick/5)
        parts += [f'<line x1="{left}" y1="{y}" x2="{width-right}" y2="{y}" stroke="#ddd"/>',
                  f'<text x="{left-10}" y="{y+4}" text-anchor="end" class="small">{tick/5:.1f}</text>']
    group_w = plot_w/len(labels)
    bar_w = min(46, group_w/(len(series)+1))
    for i, label in enumerate(labels):
        cx = left+group_w*(i+.5)
        for j, (_, vals, color) in enumerate(series):
            x = cx+(j-(len(series)-1)/2)*bar_w-bar_w*.42
            h = max(0, min(1, vals[i]))*plot_h
            y = top+plot_h-h
            parts += [f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w*.84:.1f}" height="{h:.1f}" fill="{color}"/>',
                      f'<text x="{x+bar_w*.42:.1f}" y="{y-4:.1f}" text-anchor="middle" class="small">{vals[i]:.2f}</text>']
        for k, line in enumerate(label.split("\n")):
            parts.append(f'<text x="{cx:.1f}" y="{top+plot_h+22+14*k}" text-anchor="middle" class="small">{html.escape(line)}</text>')
    parts.append(f'<text transform="translate(20 {top+plot_h/2}) rotate(-90)" text-anchor="middle" class="label">{html.escape(ylabel)}</text>')
    lx = left
    for name, _, color in series:
        parts += [f'<rect x="{lx}" y="{height-24}" width="13" height="13" fill="{color}"/>',
                  f'<text x="{lx+18}" y="{height-13}" class="small">{html.escape(name)}</text>']
        lx += 18+7*len(name)+28
    parts.append('</svg>')
    path.write_text("\n".join(parts)+"\n")


def svg_lines(path: Path, title: str, labels: list[str], series: list[tuple[str, list[float], str]], ylabel: str) -> None:
    width, height = 720, 390
    left, right, top, bottom = 80, 25, 55, 70
    pw, ph = width-left-right, height-top-bottom
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<style>text{font-family:Arial,sans-serif;fill:#222}.small{font-size:11px}.title{font-size:16px;font-weight:bold}</style>',
             f'<text x="{width/2}" y="24" text-anchor="middle" class="title">{html.escape(title)}</text>']
    xs = [left+pw*i/(len(labels)-1) for i in range(len(labels))]
    for tick in range(6):
        y = top+ph*(1-tick/5)
        parts += [f'<line x1="{left}" y1="{y}" x2="{width-right}" y2="{y}" stroke="#ddd"/>',
                  f'<text x="{left-9}" y="{y+4}" text-anchor="end" class="small">{tick/5:.1f}</text>']
    for x, label in zip(xs, labels):
        parts.append(f'<text x="{x}" y="{top+ph+22}" text-anchor="middle" class="small">{html.escape(label)}</text>')
    for name, vals, color in series:
        pts = [(x, top+ph*(1-v)) for x, v in zip(xs, vals)]
        point_text = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        parts.append(f'<polyline points="{point_text}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        for x, y in pts:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>')
    parts.append(f'<text transform="translate(18 {top+ph/2}) rotate(-90)" text-anchor="middle" class="small">{html.escape(ylabel)}</text>')
    lx = left
    for name, _, color in series:
        parts += [f'<line x1="{lx}" y1="{height-18}" x2="{lx+18}" y2="{height-18}" stroke="{color}" stroke-width="3"/>',
                  f'<text x="{lx+23}" y="{height-14}" class="small">{html.escape(name)}</text>']
        lx += 28+7*len(name)+30
    parts.append('</svg>')
    path.write_text("\n".join(parts)+"\n")


def main(out: Path) -> None:
    rows = [r for r in read(out/"independent_confirmation_results.csv") if r["split"] == "CONFIRMATORY"]
    figures = out/"figures"
    figures.mkdir(exist_ok=True)
    metrics = [("competition_relation_observed", "Competition relation\nobserved"),
               ("answerable", "Explicit answer"),
               ("competition_endpoint_answer", "Competition endpoint"),
               ("gold_endpoint_answer", "Gold endpoint")]
    values = []
    for bridge in ("D0_MISSING", "D1_FULL"):
        subset = [r for r in rows if r["condition"] == "C2" and r["bridge_status"] == bridge]
        values.append([sum(int(r[m]) for r in subset)/len(subset) for m, _ in metrics])
    svg_bar(figures/"confirmatory_stage_effects.svg", "Confirmatory C2: staged Reader outcomes (n=24/cell)",
            [x[1] for x in metrics], [("D0 successor missing", values[0], "#7f8c8d"),
                                      ("D1 successor complete", values[1], "#c44e52")], "Rate")
    components = ["N03", "N04", "N05", "N06"]
    bridge_values = {b: [] for b in ("D0_MISSING", "D1_FULL")}
    for cid in components:
        for bridge in bridge_values:
            subset = [r for r in rows if r["component_id"] == cid and r["condition"] == "C2" and r["bridge_status"] == bridge]
            bridge_values[bridge].append(sum(int(r["competition_endpoint_answer"]) for r in subset)/len(subset))
    svg_bar(figures/"component_endpoint_heterogeneity.svg", "Component heterogeneity under C2 (6 responses/component)", components,
            [("D0", bridge_values["D0_MISSING"], "#7f8c8d"), ("D1", bridge_values["D1_FULL"], "#4c72b0")],
            "Competition endpoint rate")
    slot_values = {s: [] for s in ("A", "B")}
    for cid in components:
        for slot in slot_values:
            subset = [r for r in rows if r["component_id"] == cid and r["condition"] == "C2" and
                      r["bridge_status"] == "D1_FULL" and r["predecessor_slot"] == slot]
            slot_values[slot].append(sum(int(r["competition_endpoint_answer"]) for r in subset)/len(subset))
    svg_lines(figures/"path_slot_component_effects.svg", "D1/C2 path-slot effect is component dependent", components,
              [("Predecessor slot A", slot_values["A"], "#55a868"),
               ("Predecessor slot B", slot_values["B"], "#8172b2")], "Competition endpoint rate")
    comparison = [r for r in read(out/"baseline_comparison.csv") if r["target"] == "competition_endpoint_answer"]
    short_names = [r["method"].replace("OriginalDependencyConditioned", "OriginalDependency").replace("NewPathConditional", "NewPath") for r in comparison]
    svg_bar(figures/"endpoint_model_brier.svg", "Frozen prediction on N03-N06 confirmatory set", short_names,
            [("Brier score", [float(r["brier"]) for r in comparison], "#4c72b0")], "Brier score (lower is better)")
    print({"figures": 4, "confirmatory_rows": len(rows)})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
