"""Deterministic query-only sharding; no index or relation-group splitting."""
import hashlib
import json


def shards(qids, count):
    if count < 1:
        raise ValueError("count must be positive")
    if len(set(qids)) != len(qids):
        raise ValueError("duplicate QID in frozen manifest")
    result = [[] for _ in range(count)]
    for qid in sorted(qids):
        bucket = int(hashlib.sha256(qid.encode("utf-8")).hexdigest(), 16) % count
        result[bucket].append(qid)
    assert sorted(q for group in result for q in group) == sorted(qids)
    return result


def shard_records(dataset, condition, index_hash, qids, count):
    if not index_hash or len(index_hash) != 64:
        raise ValueError("a frozen index SHA-256 is required before query sharding")
    return [{"shard_id": i, "dataset": dataset, "condition": condition,
             "index_hash": index_hash, "qid_manifest": group, "expected_count": len(group),
             "completed_count": 0, "failed_count": 0, "output_hash": None}
            for i, group in enumerate(shards(qids, count))]


def reconcile(expected_qids, shard_outputs):
    expected = set(expected_qids)
    if len(expected) != len(expected_qids):
        raise ValueError("duplicate expected QIDs")
    all_ids = []
    for group in shard_outputs:
        all_ids.extend(group)
    duplicates = sorted({qid for qid in all_ids if all_ids.count(qid) > 1})
    observed = set(all_ids)
    return {"expected_count": len(expected), "observed_count": len(all_ids),
            "duplicates": duplicates, "missing": sorted(expected - observed),
            "unexpected": sorted(observed - expected),
            "valid": not duplicates and observed == expected}
