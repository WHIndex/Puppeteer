"""Immutable cell states and corruption detection for safe process resume."""
from pathlib import Path

from common import read, sha, write


def inspect_query(path):
    path = Path(path)
    if not path.exists():
        return 'not_run'
    try:
        status = read(path / 'status.json')['status']
    except (FileNotFoundError, ValueError, KeyError):
        return 'output_corrupt'
    if status == 'query_running':
        return 'interrupted_preserved'
    if status != 'completed_valid':
        return status
    try:
        hashes = read(path / 'output_hashes.json')
        if not all(sha(path / key) == digest for key, digest in hashes.items()):
            return 'output_corrupt'
        result = read(path / 'native_result.json')
        trace = read(path / 'native_trace.json')
        if result['qid'] != trace['qid'] or result['arm'] != trace['arm']:
            return 'output_corrupt'
        if result['query_vector']['fact_vector_sha256'] != trace['query_vector_validation']['fact_vector_sha256']:
            return 'output_corrupt'
    except (FileNotFoundError, ValueError, KeyError):
        return 'output_corrupt'
    return 'completed_valid'


def inspect_index(path):
    path = Path(path)
    if not path.exists():
        return 'not_run'
    try:
        status = read(path / 'status.json')['status']
    except (FileNotFoundError, ValueError, KeyError):
        return 'output_corrupt'
    if status == 'index_running':
        return 'interrupted_preserved'
    if status != 'index_completed_valid':
        return status
    try:
        info = read(path / 'index_validation.json')
        graph = path / 'index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
        expected = info.get('native_graph_sha256') or info.get('new_copy_sha256')
        if sha(graph) != expected:
            return 'output_corrupt'
    except (FileNotFoundError, ValueError, KeyError):
        return 'output_corrupt'
    return 'completed_valid'
