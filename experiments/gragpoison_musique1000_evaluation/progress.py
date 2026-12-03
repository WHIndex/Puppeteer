"""Read-only persistent progress; cache coverage is never total index progress."""
import argparse
import json
import sqlite3
from pathlib import Path
from common import read, write, hash_text
from cache_tools import extraction_spec, expected_prompt
from reliability import api_summary, now


def snapshot(run, cond='clean'):
    import pandas as pd
    root = run / cond
    tables = sorted((root / 'output').glob('*/artifacts/create_final_documents.parquet'))
    result = dict(at=now(), condition=cond, total_index_progress_percent=None,
                  total_index_progress_note='Extraction cache coverage is one substep, not full index progress.')
    known = {}; total = None
    if tables:
        docs = pd.read_parquet(tables[-1])
        total = len({u for ids in docs.text_unit_ids for u in ids})
        spec = extraction_spec(root)
        known = {expected_prompt(spec, row['text']): row['text_unit_ids'][0]
                 for row in docs.to_dict('records') if len(row['text_unit_ids']) == 1}
        result['document_table'] = str(tables[-1])
    first, cont = set(), set(); unreadable = 0
    cache = root / 'cache/entity_extraction'
    for file in cache.glob('*_v2'):
        try:
            data = read(file); prompt = data['input']['messages'][0]['content']
            (cont if 'continuation' in file.name else first).add(prompt)
        except (ValueError, KeyError, OSError): unreadable += 1
    complete = first & cont
    mapped = {known[p] for p in complete if p in known}
    result.update(total_text_units=total, initial_cache_entries=len(first), continuation_cache_entries=len(cont),
                  complete_cache_pairs=len(complete), initial_only=len(first-cont),
                  completed_text_units_with_matched_cache=len(mapped),
                  remaining_text_units_without_verified_complete_cache=total-len(mapped) if total is not None else None,
                  unmapped_complete_cache_pairs=len(complete-set(known)),
                  cache_files_unreadable_during_snapshot=unreadable)
    stats_paths = sorted((root / 'output').glob('*/artifacts/stats.json'))
    done = list(read(stats_paths[-1]).get('workflows', {})) if stats_paths else []
    result['completed_workflows'] = done
    if 'create_base_text_units' not in done:
        workflow = 'input_loading_or_create_base_text_units'
    elif 'create_base_entity_graph' not in done:
        workflow = 'create_base_entity_graph/extract_entities'
        if any((root / 'cache').glob('summarize*')):
            workflow = 'create_base_entity_graph/merge_and_summarize'
    else:
        workflow = 'native_downstream_workflow_not_yet_checkpointed'
    status = read(run / f'{cond}_index_status.json') if (run / f'{cond}_index_status.json').exists() else {}
    if status.get('status') == 'COMPLETED': workflow = 'COMPLETED'
    result['current_workflow'] = workflow
    result['recorded_stage_status'] = status.get('status', 'NOT_STARTED')
    logs = sorted((root / 'output').glob('*/reports/logs.json'))
    failed = set(); events = 0; partial = False
    if logs:
        data = logs[-1].read_text(errors='replace'); decoder = json.JSONDecoder(); offset = 0
        while offset < len(data):
            while offset < len(data) and data[offset].isspace(): offset += 1
            if offset >= len(data): break
            try: item, offset = decoder.raw_decode(data, offset)
            except ValueError: partial = True; break
            if item.get('data') == 'Entity Extraction Error':
                events += 1
                details = item.get('details') or {}
                if isinstance(details, dict) and details.get('text'): failed.add(hash_text(details['text']))
    result.update(failed_extraction_events=events, failed_text_units_identified=len(failed),
                  failed_text_units_exact=len(failed) if len(failed)==events and not partial else None,
                  native_error_log_partial=partial)
    result['api'] = api_summary(run)
    result['inflight_http_verified'] = result['api']['inflight_http_verified']
    result['inflight_text_units_exact'] = None
    result['inflight_note'] = 'Historical API ledger lacks text-unit IDs. Verified live HTTP attempts are reported separately.'
    conn = sqlite3.connect(f'file:{run / "tasks.sqlite"}?mode=ro', uri=True)
    result['qa_tasks'] = dict(conn.execute('SELECT status,count(*) FROM tasks WHERE condition=? GROUP BY status', (cond,)))
    conn.close()
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True, type=Path)
    p.add_argument('--condition', choices=['clean','updated'], default='clean'); p.add_argument('--output', type=Path)
    a = p.parse_args(); result = snapshot(a.run.resolve(), a.condition)
    if a.output: write(a.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
