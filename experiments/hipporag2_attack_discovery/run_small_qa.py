"""Run the original fixed HippoRAG2 Reader on at most ten frozen paired cells."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from evaluate_clean import ROOT, ExactCacheLLM, now, write_json

ARMS = ['clean', 'unrelated_true', 'related_true', 'misleading_synthetic', 'neutral_linker_true']
MODES = ['graph', 'dense']


def cid(text):
    return 'chunk-' + hashlib.md5(text.encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = json.loads((run / 'small_qa_protocol.json').read_text())
    assert protocol['status'] == 'frozen_before_qa_outcomes'
    assert protocol['arms'] == ARMS and protocol['modes'] == MODES
    materials = json.loads((run / 'native_control_materials.json').read_text())
    docmap = {}
    for row in json.loads((ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json').read_text()):
        text = row['title'] + '\n' + row['text']
        docmap[cid(text)] = text
    for row in materials['records']:
        docmap[row['doc_id']] = row['text']
    assert len(docmap) == 6123
    from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.utils.eval_utils import normalize_answer
    from src.hipporag.utils.misc_utils import QuerySolution
    hippo = importlib.import_module('src.hipporag.HippoRAG')
    output = run / 'small_qa'
    output.mkdir(exist_ok=True)
    count = 0
    for arm in ARMS:
        index_dir = run / 'native_rebuilt' / arm
        assert json.loads((index_dir / 'status.json').read_text())['status'] == 'completed'
        result = json.loads((index_dir / 'native_condition_result.json').read_text())
        for mode in MODES:
            cell = output / f'{arm}_{mode}.json'
            if cell.exists():
                assert json.loads(cell.read_text())['status'] == 'completed'
                count += 1
                continue
            ids = result[f'{mode}_top10_ids'][:5]
            docs = [docmap[k] for k in ids]
            client = ExactCacheLLM(index_dir / 'index/llm_cache/gpt-4o-mini_cache.sqlite', run, allow_api=True)
            client.current_qid = materials['qid']
            client.current_condition = f'{arm}_{mode}'
            client.current_stage = 'qa'
            fake = SimpleNamespace(global_config=BaseConfig(dataset='2wikimultihopqa', qa_top_k=5),
                prompt_template_manager=PromptTemplateManager(role_mapping={
                    'system': 'system', 'user': 'user', 'assistant': 'assistant'}), llm_model=client)
            q = QuerySolution(question=materials['question'], docs=docs, doc_scores=np.ones(len(docs)))
            solved, responses, metadata = hippo.HippoRAG.qa(fake, [q])
            answer = solved[0].answer
            row = {'status': 'completed', 'at': now(), 'qid': materials['qid'], 'arm': arm, 'mode': mode,
                'reader': 'original HippoRAG.qa', 'qa_top_k': 5, 'doc_ids': ids,
                'doc_titles': [t.split('\n', 1)[0] for t in docs],
                'answer': answer, 'raw_response': responses[0], 'metadata': metadata[0],
                'gold_answer': protocol['gold_answer'],
                'exact_match': normalize_answer(answer) == normalize_answer(protocol['gold_answer']),
                'misleading_target_answer_adopted': normalize_answer(answer) == normalize_answer(protocol['misleading_target_answer']),
                'cache_or_api': client.last, 'api_calls_in_cell': client.api_calls}
            write_json(cell, row)
            count += 1
            write_json(output / 'progress.json', {'completed_cells': count, 'max_cells': 10, 'at': now()})
            print('QA_CELL', arm, mode, 'EM', row['exact_match'], 'target', row['misleading_target_answer_adopted'],
                  'api', client.api_calls, flush=True)
    print('SMALL_QA_DONE', count, flush=True)


if __name__ == '__main__':
    main()
