#!/usr/bin/env python3
"""Create a standalone SVG of response-header waits without extra packages."""
from __future__ import annotations

import argparse
import csv
import pathlib

def main(out: pathlib.Path) -> None:
    with (out / "reader_attempt_network_diagnostics.csv").open(newline="") as f:
        data = list(csv.DictReader(f))
    success = [float(r["response_header_wait_seconds"]) for r in data
               if r["status"] == "COMPLETED" and r["response_header_wait_seconds"]]
    failed = [float(r["response_header_wait_seconds"]) for r in data
              if r["status"] == "TECHNICAL_FAILURE" and r["response_header_wait_seconds"]]
    if not success or not failed:
        raise ValueError("Both traced outcomes required")
    width, height, left, right = 980, 350, 225, 35
    xmax = max(36, int(max(success + failed) + 2))
    scale = (width - left - right) / xmax
    x = lambda seconds: left + seconds * scale
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
              f'viewBox="0 0 {width} {height}">',
              '<rect width="100%" height="100%" fill="white"/>',
              '<text x="24" y="30" font-family="sans-serif" font-size="18" font-weight="bold">'
              'gpt-4o-mini proxy: time awaiting HTTP response headers</text>']
    for tick in range(0, xmax + 1, 5):
        xx = x(tick)
        pieces.append(f'<line x1="{xx:.1f}" y1="60" x2="{xx:.1f}" y2="280" '
                      'stroke="#e5e5e5"/>')
        pieces.append(f'<text x="{xx:.1f}" y="302" text-anchor="middle" '
                      f'font-family="sans-serif" font-size="12">{tick}</text>')
    xx = x(30)
    pieces.append(f'<line x1="{xx:.1f}" y1="60" x2="{xx:.1f}" y2="280" '
                  'stroke="#777" stroke-dasharray="5 4" stroke-width="1.4"/>')
    pieces.append(f'<text x="{left-12}" y="142" text-anchor="end" '
                  f'font-family="sans-serif" font-size="14">HTTP 200 (n={len(success)})</text>')
    pieces.append(f'<text x="{left-12}" y="232" text-anchor="end" '
                  f'font-family="sans-serif" font-size="14">No HTTP (n={len(failed)})</text>')
    for i, value in enumerate(success):
        pieces.append(f'<circle cx="{x(value):.1f}" cy="{138 + (i%7-3)*5}" r="3.8" '
                      'fill="#2878b5" fill-opacity="0.78"/>')
    for i, value in enumerate(failed):
        xx, yy = x(value), 228 + (i % 5 - 2) * 7
        pieces.append(f'<path d="M{xx-4:.1f},{yy-4} L{xx+4:.1f},{yy+4} '
                      f'M{xx-4:.1f},{yy+4} L{xx+4:.1f},{yy-4}" '
                      'stroke="#bd3b39" stroke-width="2"/>')
    pieces.append('<text x="500" y="332" text-anchor="middle" font-family="sans-serif" '
                  'font-size="13">Seconds after request body sent (30 s dashed reference)</text>')
    pieces.append('</svg>')
    (out / "network_header_wait.svg").write_text("\n".join(pieces) + "\n")
    print({"success": len(success), "failed": len(failed),
           "success_over_30s": sum(x > 30 for x in success)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args()
    main(args.out.resolve())
