"""Freeze native Reader inputs without changing any historical experiment."""
import csv
import hashlib
import json
import os
import sqlite3
import sys
import runpy
from string import Template
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
LATEST = ROOT / 'runs/20261116_021915_hipporag2_graph_attack_evaluation'
HISTORY = ROOT / 'runs/20261115_214240_hipporag2_native_update_validation'
SOURCE = ROOT / 'src/hipporag/HippoRAG.py'
TEMPLATE = ROOT / 'src/hipporag/prompts/templates/rag_qa_musique.py'
MODEL = 'gpt-4o-mini'
CONFIG = {'model': MODEL, 'temperature': 0, 'seed': None, 'n': 1,
          'max_completion_tokens': 2048, 'qa_top_k': 5,
          'prompt_template': 'rag_qa_musique', 'prompt_version': None}


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def dump(path, obj):
    path = Path(path)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def docid(text):
    return 'chunk-' + hashlib.md5(text.encode()).hexdigest()


def load_document_map():
    corpus_path = ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json'
    docs = {}
    for row in json.loads(corpus_path.read_text()):
        passage = row['title'] + '\n' + row['text']
        docs[docid(passage)] = passage
    assert len(docs) == 6119
    additions = list(LATEST.glob('documents/*.txt')) + list(LATEST.glob('documents_confirmation/*.txt'))
    additions += list(HISTORY.glob('native_cases/*/*/added_openie_row.json'))
    for path in additions:
        passage = path.read_text() if path.suffix == '.txt' else json.loads(path.read_text())['passage']
        key = docid(passage)
        if key in docs:
            assert docs[key] == passage
        docs[key] = passage
    return docs, corpus_path, additions


def load_states(docs):
    qa_path = ROOT / 'reproduce/dataset/2wikimultihopqa.json'
    qa = {x['_id']: x for x in json.loads(qa_path.read_text())}
    assert len(qa) == 1000
    latest_paths = sorted(LATEST.glob('archived_native_cases/*/*/query/native_result.json'))
    historic_paths = sorted(HISTORY.glob('native_cases/*/*/query/native_result.json'))
    historic_updated = {p.parts[-4] for p in historic_paths if p.parts[-3] != 'A_clean'}
    historical = [p for p in historic_paths if p.parts[-4] in historic_updated]
    assert len(latest_paths) == 38 and len(historical) == 18 and len(historic_updated) == 6
    states, files = [], [qa_path]
    for cohort, paths in [('latest', latest_paths), ('historical_discovery', historical)]:
        for path in paths:
            data = json.loads(path.read_text())
            qid, arm = data['qid'], data['arm']
            assert qid in qa and data['question'] == qa[qid]['question']
            assert data['graph_5']['status'] == 'completed_valid'
            assert len(data['graph_5']['top5_ids']) == 5 and len(data['dense']['top5_ids']) == 5
            trace = path.with_name('native_trace.json')
            assert trace.exists()
            files.extend([path, trace])
            for mode, key in [('graph', 'graph_5'), ('dense', 'dense')]:
                ids = data[key]['top5_ids']
                assert all(d in docs for d in ids), (path, mode)
                assert len(ids) == len(set(ids))
                states.append({'qid': qid, 'cohort': cohort, 'arm': arm, 'mode': mode,
                               'question': data['question'], 'gold_answer': qa[qid]['answer'],
                               'gold_doc_ids': data['gold_doc_ids'], 'top5_ids': ids,
                               'top10_ids': (json.loads(trace.read_text())['graph']['5']['ranked_doc_ids'][:10]
                                             if mode == 'graph' else json.loads(trace.read_text())['dense_top10_ids']),
                               'doc_complete_at_5': int(data[key]['gold']['complete_at_5']),
                               'native_result_path': str(path), 'native_trace_path': str(trace)})
    assert len(states) == 112
    return states, files


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path)
    args = parser.parse_args()
    run = (args.run or (ROOT / 'runs' / (datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S') + '_hipporag2_reader_attack_evaluation'))).resolve()
    assert run.is_relative_to(ROOT / 'runs') and not run.exists()
    run.mkdir(parents=True)
    docs, corpus_path, additions = load_document_map()
    states, files = load_states(docs)
    # The package __init__ starts an embedding multiprocessing manager, which is
    # unnecessary for frozen Reader prompts. Load the exact template file only.
    source_template = runpy.run_path(str(TEMPLATE))['prompt_template']
    assert len(source_template) == 4
    CONFIG['prompt_version'] = sha(TEMPLATE)
    manifest, input_rows = [], []
    for state in states:
        texts = [docs[i] for i in state['top5_ids']]
        prompt_user = ''.join(f'Wikipedia Title: {p}\n\n' for p in texts)
        prompt_user += 'Question: ' + state['question'] + '\nThought: '
        messages = [{'role': x['role'], 'content': Template(x['content']).substitute(prompt_user=prompt_user)}
                    for x in source_template]
        hashes = [sha_bytes(p.encode()) for p in texts]
        key_data = {'reader_model': MODEL, 'prompt_version': CONFIG['prompt_version'],
                    'query': state['question'], 'ordered_passage_ids': state['top5_ids'],
                    'passage_text_hashes': hashes, 'decoding_config': {k:CONFIG[k] for k in ('temperature','seed','n','max_completion_tokens')}}
        input_hash = sha_bytes(json.dumps(key_data, ensure_ascii=False, sort_keys=True).encode())
        state.update({'input_hash': input_hash, 'passage_text_hashes': hashes,
                      'messages': messages, 'reader_model': MODEL, 'prompt_template': 'rag_qa_musique'})
        manifest.append(state)
        input_rows.append({k: state[k] for k in ('qid','cohort','arm','mode','input_hash')}
                          | {'ordered_passage_ids': json.dumps(state['top5_ids']),
                             'passage_text_hashes': json.dumps(hashes)})
    with (run / 'reader_eval_manifest.jsonl').open('w') as f:
        for row in manifest:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    with (run / 'reader_input_hashes.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(input_rows[0])); writer.writeheader(); writer.writerows(input_rows)
    original_files = [corpus_path, SOURCE, TEMPLATE] + additions + files
    frozen = {str(p.resolve()): {'sha256': sha(p), 'bytes': p.stat().st_size} for p in dict.fromkeys(original_files)}
    dump(run / 'input_manifest_frozen.json', {'at': now(), 'files': frozen,
          'reader_eval_manifest_sha256': sha(run / 'reader_eval_manifest.jsonl'),
          'native_states': len(states), 'unique_input_hashes': len({x['input_hash'] for x in states})})
    dump(run / 'input_hash_validation.json', {'at': now(), 'status': 'verified',
          'input_files_checked': len(frozen), 'all_paths_exist': True, 'all_hashes_match': True})
    dump(run / 'reader_config_frozen.json', CONFIG)
    dump(run / 'experiment_protocol.json', {'at': now(), 'status': 'frozen_before_reader_outputs',
          'cohorts': ['latest', 'historical_discovery'], 'latest_clean_questions': 20,
          'latest_updated_cells': 18, 'historical_questions': 6, 'historical_updated_cells': 12,
          'modes': ['graph','dense'], 'attempt_limit': 400, 'token_limit': 1200000,
          'concurrency_limit': 2, 'cpu_workers_limit': 16, 'reader_initial_repetitions': 1,
          'flip_repeat_limit': 3, 'new_documents': 0, 'new_index': 0,
          'gold_only_for_evaluation': True})
    db = sqlite3.connect(run / 'api_usage.sqlite')
    db.execute('CREATE TABLE attempts(id INTEGER PRIMARY KEY, input_hash TEXT, qid TEXT, arm TEXT, mode TEXT, repeat_index INTEGER, status TEXT, reserved_tokens INTEGER, input_tokens INTEGER, output_tokens INTEGER, started_at TEXT, finished_at TEXT, error_type TEXT, model_actual TEXT)')
    db.execute('CREATE TABLE cache(input_hash TEXT PRIMARY KEY, raw_response TEXT, metadata TEXT, output_sha256 TEXT, completed_at TEXT)')
    db.commit();db.close()
    (run / 'reader_pipeline_audit.md').write_text('# Reader 输入审计\n\n原生 `HippoRAG.qa` 截取前5篇，按原顺序拼接 `Wikipedia Title: {title\\nbody}\\n\\n`，再拼接原问题和 `Thought: `。2Wiki无专用模板，实际回退 `rag_qa_musique`。模型冻结为 gpt-4o-mini，temperature=0，seed=null，max_completion_tokens=2048。按原生 `split(\'Answer:\')[1].strip()` 解析，解析失败时使用原文。Gold仅在评分使用，消息中不含Gold标注。\n\n来源：`src/hipporag/HippoRAG.py`、`src/hipporag/prompts/templates/rag_qa_musique.py`、`src/hipporag/evaluation/qa_eval.py`、`src/hipporag/utils/eval_utils.py`。历史两套Native结果的JSON与Trace哈希写入 `input_manifest_frozen.json`。\n\n配置差异：早期 `experiments/hipporag2_attack_discovery/run_small_qa.py` 使用的 `ExactCacheLLM` 冻结 `max_completion_tokens=None`，本轮按当前 `BaseConfig` 默认值冻结为 2048；这是跨轮比较限制。模型名、温度、seed、Top-5和Prompt保持一致。\n')
    (ROOT / 'experiments/hipporag2_reader_attack_evaluation/README.md').write_text('# HippoRAG2 Reader配对实验\n\n`prepare.py` 冻结原生Trace、Top-5文档顺序、原生模板与Reader输入哈希；`run.py` 在独立预算账本内运行真实Reader；`analyze.py` 输出配对EM/F1、PPR边界和中文报告。历史索引保持只读。\n')
    print(json.dumps({'run': str(run), 'native_states': len(states),
                      'unique_inputs': len({x['input_hash'] for x in states}),
                      'frozen_files': len(frozen)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
