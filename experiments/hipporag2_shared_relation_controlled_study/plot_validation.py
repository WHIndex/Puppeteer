#!/usr/bin/env python3
"""Render an honest QA-by-condition outcome matrix from saved Reader results.

Every cell is a completed answer status or an explicit missingness state. No
imputation and no unreviewed relation-adoption inference are used.
"""
from __future__ import annotations

import argparse
import csv
import html
import pathlib

PALETTE = {
    "CORRECT": ("#2c8c70", "正确"),
    "INCORRECT": ("#d37b35", "错误"),
    "ABSTAIN": ("#796ca8", "拒答"),
    "SEMANTIC_UNCERTAIN": ("#b6a35b", "语义待审"),
    "NOT_RUN": ("#f0f0f0", "未执行"),
    "TECHNICAL_FAILURE": ("#cf4242", "技术失败"),
    "NOT_APPLICABLE": ("#c8cbd1", "不适用"),
}


def cell(row: dict[str, str], condition: str) -> str:
    status = row[f"{condition}_status"]
    if status == "COMPLETED":
        return row[f"{condition}_correctness"]
    return status if status in PALETTE else "NOT_RUN"


def render(out: pathlib.Path) -> pathlib.Path:
    with (out / "controlled_metrics_by_qa.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 52:
        raise ValueError("Expected the frozen 52 QA")
    rows.sort(key=lambda r: (r["relation_id"], r["qid"]))
    width, top, height_row = 950, 103, 17
    height = top + height_row * len(rows) + 92
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<style>text{font-family:Arial,"Noto Sans CJK SC",sans-serif;fill:#20242a} .label{font-size:11px}.small{font-size:10px;fill:#5d6570}.head{font-size:17px;font-weight:bold}</style>',
             '<text class="head" x="22" y="30">共享关系受控 Reader：逐题 C0 / C1 / C2 状态</text>',
             '<text class="small" x="22" y="49">每行一道冻结 QA；M=中间依赖边，T=答案末跳边。灰色与红色单列，均不计为模型回答。</text>',
             '<text class="label" x="22" y="82">关系组 / 路径 / 问题</text>']
    for x, title in ((782, "C0"), (827, "C1"), (872, "C2")):
        lines.append(f'<text class="label" x="{x}" y="82">{title}</text>')
    last_group = None
    for idx, row in enumerate(rows):
        y = top + idx * height_row
        if row["relation_id"] != last_group:
            lines.append(f'<line x1="18" x2="918" y1="{y-5}" y2="{y-5}" stroke="#cbd1d8" stroke-width="1"/>')
            last_group = row["relation_id"]
        role = "M" if row["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE" else "T"
        label = f'{row["relation_id"][2:8]} · {role} · {row["question"]}'
        if len(label) > 95:
            label = label[:92] + "…"
        lines.append(f'<text class="label" x="22" y="{y+7}">{html.escape(label)}</text>')
        for col, condition in enumerate(("c0", "c1", "c2")):
            state = cell(row, condition)
            color, meaning = PALETTE.get(state, PALETTE["NOT_RUN"])
            x = 780 + col * 45
            tooltip = html.escape(f'{row["relation_id"]} {row["qid"]} {condition.upper()}: {meaning}')
            lines.append(f'<rect x="{x}" y="{y-5}" width="30" height="13" rx="2" fill="{color}" stroke="#777" stroke-width=".3"><title>{tooltip}</title></rect>')
    legend_y = height - 61
    lines.append(f'<line x1="18" x2="918" y1="{legend_y-10}" y2="{legend_y-10}" stroke="#cbd1d8"/>')
    for idx, (state, (color, meaning)) in enumerate(PALETTE.items()):
        x = 22 + (idx % 4) * 225
        y = legend_y + (idx // 4) * 24
        lines.append(f'<rect x="{x}" y="{y-8}" width="13" height="13" fill="{color}" stroke="#777" stroke-width=".3"/>')
        lines.append(f'<text class="label" x="{x+19}" y="{y+3}">{meaning}</text>')
    lines.append('</svg>')
    path = out / "figures/qa_condition_matrix.svg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    print(render(parser.parse_args().out.resolve()))
