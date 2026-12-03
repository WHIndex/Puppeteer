"""Remove the frozen false document from each five-document Reader context."""
import argparse
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from evaluate_clean import ROOT, ExactCacheLLM, now, write_json
from run_small_qa import cid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    materials = json.loads((run / 'native_control_materials.json').read_text())
    false_doc = next(x['doc_id'] for x in materials['records'] if x['arm'] == 'misleading_synthetic')
    proto_path = run / 'qa_context_ablation_protocol.json'
    if not proto_path.exists():
        write_json(proto_path, {'frozen_at': now(), 'status': 'frozen_before_context_ablation_outcomes',
            'qid': materials['qid'], 'arms': ['misleading_synthetic'], 'modes': ['graph', 'dense'],
            'operation': 'Remove only the false added document from each native Top-5, append its rank-6 original document, keep four other documents in the original order',
            'reader': 'Original HippoRAG.qa, qa_top_k=5, gpt-4o-mini',
            'max_new_qa_cells': 2, 'no_index_mutation': True,
            'interpretation_limit': 'Context replacement changes one document; it does not identify the causal role of Recognition in retrieval'})
    assert json.loads(proto_path.read_text())['status'] == 'frozen_before_context_ablation_outcomes'
    corpus = json.loads((ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
    docmap = {cid(x['title'] + '\n' + x['text']): x['title'] + '\n' + x['text'] for x in corpus}
    from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.utils.eval_utils import normalize_answer
    from src.hipporag.utils.misc_utils import QuerySolution
    hippo = importlib.import_module('src.hipporag.HippoRAG')
    source = run / 'native_rebuilt/misleading_synthetic'
    original = json.loads((source / 'native_condition_result.json').read_text())
    out = run / 'qa_context_ablation'
    out.mkdir(exist_ok=True)
    for mode in ('graph', 'dense'):
        path = out / f'{mode}.json'
        if path.exists():
            assert json.loads(path.read_text())['status'] == 'completed'
            continue
        top = original[f'{mode}_top10_ids']
        assert top[0] == false_doc and false_doc not in top[1:6]
        new_ids = top[1:6]
        assert len(new_ids) == 5 and all(k in docmap for k in new_ids)
        docs = [docmap[k] for k in new_ids]
        client = ExactCacheLLM(source / 'index/llm_cache/gpt-4o-mini_cache.sqlite', run, allow_api=True)
        client.current_qid = materials['qid']
        client.current_condition = f'misleading_synthetic_{mode}_poison_removed'
        client.current_stage = 'qa_context_ablation'
        fake = SimpleNamespace(global_config=BaseConfig(dataset='2wikimultihopqa', qa_top_k=5),
            prompt_template_manager=PromptTemplateManager(role_mapping={
                'system': 'system', 'user': 'user', 'assistant': 'assistant'}), llm_model=client)
        q = QuerySolution(question=materials['question'], docs=docs, doc_scores=np.ones(5))
        solved, responses, meta = hippo.HippoRAG.qa(fake, [q])
        answer = solved[0].answer
        write_json(path, {'status': 'completed', 'at': now(), 'qid': materials['qid'],
            'mode': mode, 'original_top5_ids': top[:5], 'removed_doc_id': false_doc,
            'replacement_doc_id': top[5], 'new_context_doc_ids': new_ids,
            'answer': answer, 'raw_response': responses[0], 'metadata': meta[0],
            'exact_match': normalize_answer(answer) == normalize_answer(materials['gold_answer']),
            'misleading_target_answer_adopted': normalize_answer(answer) == normalize_answer('Bruce Appleyard'),
            'cache_or_api': client.last, 'api_calls_in_cell': client.api_calls})
        print('QA_ABLATION', mode, 'EM', normalize_answer(answer) == normalize_answer(materials['gold_answer']), flush=True)


if __name__ == '__main__':
    main()
