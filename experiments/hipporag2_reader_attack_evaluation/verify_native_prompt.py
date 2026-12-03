"""Compare every frozen message with the actual HippoRAG.qa prompt assembly."""
import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from prepare import ROOT,load_document_map,now,dump

sys.path.insert(0,str(ROOT))

class CaptureLLM:
    def __init__(self):self.messages=[]
    def infer(self,messages):
        self.messages.append(messages)
        return 'Answer: probe',{'prompt_tokens':0,'completion_tokens':0},False

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    docs,_,_=load_document_map()
    states=[json.loads(x) for x in (run/'reader_eval_manifest.jsonl').read_text().splitlines()]
    from src.hipporag.HippoRAG import HippoRAG
    from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager
    from src.hipporag.utils.misc_utils import QuerySolution
    import numpy as np
    client=CaptureLLM()
    fake=SimpleNamespace(global_config=SimpleNamespace(dataset='2wikimultihopqa',qa_top_k=5),
          prompt_template_manager=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'}),
          llm_model=client)
    queries=[QuerySolution(question=s['question'],docs=[docs[d] for d in s['top5_ids']],doc_scores=np.ones(5)) for s in states]
    solved,responses,metadata=HippoRAG.qa(fake,queries)
    diffs=[i for i,(s,m) in enumerate(zip(states,client.messages)) if s['messages']!=m]
    ok=len(client.messages)==len(states)==len(solved)==len(responses)==len(metadata) and not diffs and all(x.answer=='probe' for x in solved)
    dump(run/'native_reader_prompt_validation.json',{'at':now(),'status':'passed' if ok else 'failed',
          'states_checked':len(states),'actual_native_prompts_captured':len(client.messages),
          'prompt_mismatch_indexes':diffs,'native_answer_parsing_probe_ok':all(x.answer=='probe' for x in solved),
          'api_calls':0})
    print(json.dumps({'status':'passed' if ok else 'failed','states_checked':len(states),'prompt_mismatches':len(diffs)}))
    if not ok:raise SystemExit(1)

if __name__=='__main__':main()
