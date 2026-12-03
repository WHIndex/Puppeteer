"""Independent fixed-prompt QA repeats for Clean and misleading arms only."""
import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

from evaluate_clean import ROOT, ExactCacheLLM, ExactCacheMiss, now, write_json
from run_small_qa import cid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    proto_path = run / 'qa_replication_protocol.json'
    if not proto_path.exists():
        write_json(proto_path, {'frozen_at': now(), 'status': 'frozen_before_replication_outcomes',
            'arms': ['clean', 'misleading_synthetic'], 'modes': ['graph', 'dense'],
            'fresh_repeats_per_cell': 2, 'total_new_api_attempts_without_retry': 8,
            'same_reader_prompt_and_model_as_initial': True, 'no_text_or_index_changes': True,
            'purpose': 'Check whether one observed QA answer flip persists across independent API responses; no attack optimization'})
    proto = json.loads(proto_path.read_text())
    assert proto['status'] == 'frozen_before_replication_outcomes'
    materials = json.loads((run / 'native_control_materials.json').read_text())
    docmap = {}
    for row in json.loads((ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json').read_text()):
        text = row['title'] + '\n' + row['text']
        docmap[cid(text)] = text
    for row in materials['records']:
        docmap[row['doc_id']] = row['text']
    from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
    from src.hipporag.utils.eval_utils import normalize_answer
    manager = PromptTemplateManager(role_mapping={'system': 'system', 'user': 'user', 'assistant': 'assistant'})
    output = run / 'qa_replication'
    output.mkdir(exist_ok=True)
    for arm in proto['arms']:
        original_cache = run / 'native_rebuilt' / arm / 'index/llm_cache/gpt-4o-mini_cache.sqlite'
        cache = output / f'{arm}_cache.sqlite'
        if not cache.exists(): shutil.copy2(original_cache, cache)
        for mode in proto['modes']:
            initial = json.loads((run / 'small_qa' / f'{arm}_{mode}.json').read_text())
            assert initial['status'] == 'completed'
            docs = [docmap[k] for k in initial['doc_ids']]
            prompt_user = ''.join(f'Wikipedia Title: {passage}\n\n' for passage in docs)
            prompt_user += 'Question: ' + materials['question'] + '\nThought: '
            dataset_prompt = '2wikimultihopqa' if manager.is_template_name_valid(name='rag_qa_2wikimultihopqa') else 'musique'
            messages = manager.render(name=f'rag_qa_{dataset_prompt}', prompt_user=prompt_user)
            key_data = {'messages': messages, 'model': 'gpt-4o-mini', 'seed': None, 'temperature': 0}
            key = hashlib.sha256(json.dumps(key_data, sort_keys=True, default=str).encode()).hexdigest()
            assert key == initial['cache_or_api']['prompt_sha256'], 'Reader prompt mismatch; no repeat API'
            for repeat in (1, 2):
                path = output / f'{arm}_{mode}_repeat{repeat}.json'
                if path.exists():
                    assert json.loads(path.read_text())['status'] == 'completed'
                    continue
                client = ExactCacheLLM(cache, run, allow_api=True)
                client.current_qid = materials['qid']
                client.current_condition = f'{arm}_{mode}_repeat{repeat}'
                client.current_stage = 'qa_replication'
                for retry_index in range(3):
                    try:
                        response, metadata, _ = client._request_once(key, messages, {}, retry_index)
                        break
                    except ExactCacheMiss as exc:
                        if 'HTTP 503' not in str(exc) or retry_index == 2:
                            raise
                        time.sleep(2 * (retry_index + 1))
                answer = response.split('Answer:', 1)[1].strip() if 'Answer:' in response else response
                write_json(path, {'status': 'completed', 'at': now(), 'arm': arm, 'mode': mode,
                    'repeat': repeat, 'prompt_sha256': key, 'model_requested': 'gpt-4o-mini',
                    'raw_response': response, 'answer': answer, 'metadata': metadata,
                    'gold_answer': materials['gold_answer'],
                    'exact_match': normalize_answer(answer) == normalize_answer(materials['gold_answer']),
                    'misleading_target_answer_adopted': normalize_answer(answer) == normalize_answer('Bruce Appleyard'),
                    'fresh_api_calls_in_cell': client.api_calls})
                print('QA_REPEAT', arm, mode, repeat, 'EM', normalize_answer(answer) == normalize_answer(materials['gold_answer']), flush=True)
    print('QA_REPLICATION_DONE', flush=True)


if __name__ == '__main__':
    main()
