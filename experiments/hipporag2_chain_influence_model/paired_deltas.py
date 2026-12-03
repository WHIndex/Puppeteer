#!/usr/bin/env python3
"""Paired group bootstrap for method MAE relative to raw development group mean."""
from __future__ import annotations

import argparse
import collections
import csv
import pathlib
import random
import statistics


def read(path: pathlib.Path) -> list[dict]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def mean_error(rows: list[tuple[float, float]]) -> float:
    return statistics.mean(abs(y - p) for y, p in rows)


def main(out: pathlib.Path) -> None:
    records = read(out / "model_predictions.csv")
    by = collections.defaultdict(dict)
    for row in records:
        by[(row["split"], row["relation_id"], row["qid"])][row["method"]] = row
    output = []
    for split in ("SPLIT_A", "SPLIT_B"):
        for target in ("RELATION_ADOPTION", "CLEAN_NEW_HARM"):
            instances = []
            for (record_split, rid, qid), methods in by.items():
                if record_split != split or "RawGroupMean" not in methods:
                    continue
                ref = methods["RawGroupMean"]
                if target == "CLEAN_NEW_HARM" and (ref["clean_correct"] != "True" or
                                                    ref["observed_outcome"] == "UNRESOLVED"):
                    continue
                y = (int(ref["observed_adoption"]) if target == "RELATION_ADOPTION" else
                     int(ref["observed_outcome"] != "CORRECT"))
                instances.append((rid, qid, y, methods))
            names = sorted({name for _, _, _, methods in instances for name in methods})
            for method in names:
                aligned = [(rid, y, float(methods[method]["p_competition_adopted"]),
                            float(methods["RawGroupMean"]["p_competition_adopted"]))
                           if target == "RELATION_ADOPTION" else
                           (rid, y, 1 - float(methods[method]["p_final_correct"]),
                            1 - float(methods["RawGroupMean"]["p_final_correct"]))
                           for rid, _, y, methods in instances if method in methods]
                groups = sorted({r[0] for r in aligned})
                if not aligned:
                    continue
                delta = mean_error([(y, p) for _, y, p, _ in aligned]) - mean_error(
                    [(y, p0) for _, y, _, p0 in aligned])
                sampled = []
                rng = random.Random(f"paired_group_bootstrap_v1:{split}:{target}:{method}")
                by_group = {group: [r for r in aligned if r[0] == group] for group in groups}
                for _ in range(4000):
                    boot = [item for group in rng.choices(groups, k=len(groups)) for item in by_group[group]]
                    sampled.append(mean_error([(y, p) for _, y, p, _ in boot]) - mean_error(
                        [(y, p0) for _, y, _, p0 in boot]))
                sampled.sort()
                output.append({"split": split, "target": target, "method": method,
                               "reference": "RawGroupMean", "validation_qa": len(aligned),
                               "validation_relation_groups": len(groups),
                               "mae_delta_method_minus_group_mean": round(delta, 6),
                               "group_bootstrap_ci95_low": round(sampled[99], 6),
                               "group_bootstrap_ci95_high": round(sampled[3899], 6),
                               "interpretation": "EXPLORATORY_SMALL_N_GROUP_RESAMPLE; POSITIVE_DELTA_WORSE"})
    fields = list(output[0])
    with (out / "paired_model_deltas.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(output)
    print(f"rows={len(output)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
