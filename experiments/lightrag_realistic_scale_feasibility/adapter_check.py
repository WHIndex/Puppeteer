"""Exercise pinned EmbeddingFunc with a spy, not a model."""
import argparse
import ast
import asyncio
import numpy as np
from common import *

async def check():
    from lightrag.utils import EmbeddingFunc
    linking=ROOT/'src/hipporag/prompts/linking.py'
    tree=ast.parse(linking.read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='get_query_instruction')
    namespace={};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(linking),'exec'),namespace)
    instruction=namespace['get_query_instruction']('query_to_passage')
    seen=[]
    async def spy(texts,context='document',**kwargs):
        seen.append({'context':context,'instruction':instruction if context=='query' else '', 'texts':texts})
        return np.zeros((len(texts),4096),dtype=np.float32)
    wrapped=EmbeddingFunc(embedding_dim=4096,func=spy,supports_asymmetric=True)
    for mode in ['local','mix','naive']:
        await wrapped([f'{mode} query probe'],context='query')
    await wrapped(['document probe'],context='document')
    negative=EmbeddingFunc(embedding_dim=4096,func=spy)
    await negative(['negative probe'],context='query')
    passed=all(x['context']=='query' and x['instruction']==instruction for x in seen[:3]) and seen[3]['instruction']=='' and seen[4]['context']=='document'
    assert passed
    return {'passed':passed,'positive_contexts':[r['context'] for r in seen[:4]],'default_flag_negative_control':seen[4],
        'query_instruction':instruction,'instruction_sha256':text_sha(instruction),'document_instruction':'',
        'wrapper_source':str(REPO/'lightrag/utils.py'),'wrapper_sha256':sha(REPO/'lightrag/utils.py'),
        'worker_contract_source':str(ROOT/'experiments/semantic_evidence_lightrag/nv_worker.py'),
        'model_inference_executed':False,'API_calls':0,
        'scope':'actual pinned wrapper+instruction resolver; three mode-labelled spies, NOT full retrieval nor end-to-end new NV invocation',
        'future_gate':'each real run must record actual NV worker received context/instruction and query vector hash; this offline unit check alone does not prove that future trace'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    offline_runtime(a.output.parent);write(a.output,asyncio.run(check()));print('adapter check passed; no inference/API')

if __name__=='__main__':main()
