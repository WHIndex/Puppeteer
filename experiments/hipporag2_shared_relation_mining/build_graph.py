#!/usr/bin/env python3
"""Materialize the typed cross-query evidence dependency graph from frozen edges."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import unicodedata
from pathlib import Path


def norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def short_id(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, header)
        writer.writeheader()
        writer.writerows(rows)


def main(out: Path) -> None:
    nodes: dict[str, dict] = {}
    links: set[tuple[str, str, str, str, str]] = set()

    def node(node_id: str, node_type: str, dataset: str, label: str, scope: str = "") -> None:
        row = dict(node_id=node_id, node_type=node_type, dataset=dataset, label=label, scope=scope)
        old = nodes.setdefault(node_id, row)
        if old != row:
            raise ValueError(f"Node ID collision: {node_id}")

    with (out / "query_relation_edges.csv").open(newline="") as handle:
        for edge in csv.DictReader(handle):
            ds, qid, rid = edge["dataset"], edge["qid"], edge["relation_id"]
            qnode = f"Q|{ds}|{qid}"
            node(qnode, "QUERY", ds, qid, edge["source_component"])
            if not rid:
                continue  # The unresolved step remains in qa_relation_instances.jsonl.
            rnode = f"R|{rid}"
            node(rnode, "RELATION_INSTANCE", ds, rid)
            links.add((qnode, rnode, "QUERY_DEPENDS_ON_RELATION", edge["hop"], edge["relation_index"]))
            for field, role in (("subject", "RELATION_SUBJECT_TEXT"), ("object", "RELATION_OBJECT_TEXT")):
                label = norm(edge[field])
                if label:
                    enode = f"E|{ds}|{short_id(label)}"
                    node(enode, "ENTITY_TEXT_CANDIDATE", ds, label)
                    links.add((rnode, enode, role, "", ""))
            if edge["doc_id"]:
                dnode = f"D|{ds}|{edge['doc_id']}"
                node(dnode, "EVIDENCE_DOCUMENT", ds, edge["doc_id"])
                links.add((rnode, dnode, "RELATION_HAS_ANNOTATED_EVIDENCE", "", ""))
                if edge["doc_title"]:
                    title = norm(edge["doc_title"])
                    snode = f"S|{ds}|{short_id(title)}"
                    node(snode, "SOURCE_TITLE_TEXT", ds, title)
                    links.add((dnode, snode, "DOCUMENT_HAS_SOURCE_TITLE", "", ""))
    write_csv(out / "cross_query_graph_nodes.csv", ["node_id", "node_type", "dataset", "label", "scope"],
              [nodes[key] for key in sorted(nodes)])
    write_csv(out / "cross_query_graph_edges.csv", ["source_id", "target_id", "edge_type", "hop", "relation_index"],
              [dict(zip(["source_id", "target_id", "edge_type", "hop", "relation_index"], row)) for row in sorted(links)])
    counts = {}
    for n in nodes.values():
        key = n["node_type"]
        counts[key] = counts.get(key, 0) + 1
    summary = {"nodes": len(nodes), "edges": len(links), "node_types": counts,
               "entity_node_semantics": "NORMALIZED_SURFACE_STRING_ONLY_NOT_REAL_WORLD_ENTITY_ID",
               "source_node_semantics": "DOCUMENT_TITLE_TEXT_ONLY_NOT_INDEPENDENT_PUBLICATION"}
    (out / "cross_query_graph_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out.resolve())
