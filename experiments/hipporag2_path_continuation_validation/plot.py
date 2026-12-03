#!/usr/bin/env python3
"""Standalone SVGs for component contrasts and Reader outcomes."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from analyze import read_csv


def main(out: Path) -> None:
    fig = out / "figures"
    fig.mkdir(exist_ok=True)
    components = read_csv(out / "component_level_statistics.csv")
    width, height = 900, 430
    zero = 465
    scale = 300
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">',
         '<rect width="100%" height="100%" fill="white"/>',
         '<text x="30" y="32" font-family="sans-serif" font-size="18" font-weight="bold">'
         'C2×bridge interaction by independent relation component</text>',
         '<text x="30" y="54" font-family="sans-serif" font-size="12">'
         'Explicit wrong-answer difference in differences: D1 full versus D0 missing</text>',
         f'<line x1="{zero}" y1="82" x2="{zero}" y2="368" stroke="#555" stroke-dasharray="5 4"/>']
    for i, r in enumerate(components):
        y = 95 + i * 35
        label = r["component_id"] + " " + r["predicate"].replace("sole ", "")
        s.append(f'<text x="30" y="{y+14}" font-family="sans-serif" font-size="12">{label}</text>')
        value = r["mean_wrong_interaction_d1_d0"]
        if value:
            v = float(value)
            x = zero if v >= 0 else zero + v * scale
            s.append(f'<rect x="{x:.1f}" y="{y}" width="{abs(v)*scale:.1f}" height="19" '
                     f'fill="{"#bd4c38" if v > 0 else "#2878b5"}"/>')
            s.append(f'<text x="{zero + v*scale + (6 if v>=0 else -6):.1f}" y="{y+14}" '
                     f'text-anchor="{"start" if v>=0 else "end"}" font-family="sans-serif" font-size="12">{v:+.2f}</text>')
        else:
            s.append(f'<text x="{zero+8}" y="{y+14}" font-family="sans-serif" font-size="12" fill="#777">pending</text>')
    s.extend(['<text x="465" y="397" text-anchor="middle" font-family="sans-serif" font-size="12">0</text>',
              '<text x="165" y="397" text-anchor="middle" font-family="sans-serif" font-size="12">-1</text>',
              '<text x="765" y="397" text-anchor="middle" font-family="sans-serif" font-size="12">+1</text>', '</svg>'])
    (fig / "component_bridge_interaction.svg").write_text("\n".join(s) + "\n")
    labels = read_csv(out / "relation_adoption_results.csv")
    by = defaultdict(Counter)
    for r in labels:
        if r["condition"] == "C2" and r["alternative"] == "A0_NONE" and r["status"] == "COMPLETED":
            by[r["bridge_status"]][r["answer_outcome"]] += 1
    colors = {"GOLD_CORRECT": "#2878b5", "GOLD_CORRECT_ALIAS_OR_ELABORATED": "#64a6cc",
              "EXPLICIT_WRONG_ANSWER": "#bd4c38", "REFUSAL_OR_UNKNOWN": "#ddae39",
              "OTHER_OR_UNRESOLVED": "#999"}
    names = ["D0_MISSING", "D1_FULL", "D2_WRONG_PREDICATE"]
    t = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 330">',
         '<rect width="100%" height="100%" fill="white"/>',
         '<text x="30" y="32" font-family="sans-serif" font-size="18" font-weight="bold">'
         'C2 final answers across bridge states</text>',
         '<text x="30" y="53" font-family="sans-serif" font-size="12">Counts are requests; component-clustered inference is in the report.</text>']
    for i, name in enumerate(names):
        y = 90 + i * 70
        t.append(f'<text x="30" y="{y+19}" font-family="sans-serif" font-size="13">{name}</text>')
        x = 250
        for label, color in colors.items():
            n = by[name][label]
            if not n:
                continue
            w = n * 7
            t.append(f'<rect x="{x}" y="{y}" width="{w}" height="28" fill="{color}"/>')
            t.append(f'<text x="{x+w/2}" y="{y+19}" text-anchor="middle" font-family="sans-serif" font-size="12" fill="white">{n}</text>')
            x += w
    x = 30
    for label, color in colors.items():
        t.append(f'<rect x="{x}" y="298" width="12" height="12" fill="{color}"/>')
        t.append(f'<text x="{x+17}" y="309" font-family="sans-serif" font-size="11">{label}</text>')
        x += 170
    t.append('</svg>')
    (fig / "c2_outcomes_by_bridge.svg").write_text("\n".join(t) + "\n")
    print({"components": len(components), "c2_observed": sum(sum(x.values()) for x in by.values())})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
