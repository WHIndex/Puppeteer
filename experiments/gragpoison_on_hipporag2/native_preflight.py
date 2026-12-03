"""No-API native HippoRAG2 load/index replay; never edits source assets."""
import argparse,importlib,pickle,sys,time,shutil,collections
from unittest.mock import patch
from types import SimpleNamespace
from common import *
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'scripts'))
from runtime_paths import configure
configure()

class OfflineLLM:
 def infer(self,*a,**k):raise RuntimeError('Offline preflight forbids LLM calls')
class ExistingEmbeddingsOnly:
 def __init__(self,*a,**k):self.embedding_dim=4096
 def batch_encode(self,*a,**k):raise RuntimeError('Missing historical embedding; no implicit recomputation')

def config(index,rebuild=False):
 from src.hipporag.utils.config_utils import BaseConfig
 return BaseConfig(save_dir=str(index),dataset='musique',llm_name='gpt-4o-mini',embedding_model_name='nvidia/NV-Embed-v2',
   force_index_from_scratch=rebuild,force_openie_from_scratch=False,save_openie=True,seed=None,
   rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
   retrieval_top_k=10,linking_top_k=5,qa_top_k=5,embedding_batch_size=4,max_new_tokens=None,
   graph_type='facts_and_sim_passage_node_unidirectional',openie_mode='online')

def signature(g):
 names=g.vs['name'];edges=sorted((min(names[a],names[b]),max(names[a],names[b]),float(w)) for (a,b),w in zip(g.get_edgelist(),g.es['weight']))
 return digest(json.dumps(edges)),len(edges)

def main(run,rebuild):
 import torch,igraph as ig
 torch.set_num_threads(16)
 module=importlib.import_module('src.hipporag.HippoRAG');index=run/'conditions/clean/index'
 graphfile=index/MODEL_DIR/'graph.pickle'
 before=sha(graphfile);start=time.time()
 result={'api_calls':0,'new_embeddings':0,'stage':'native_clean_noop'}
 with patch.object(module,'_get_llm_class',return_value=OfflineLLM()),patch.object(module,'_get_embedding_model_class',return_value=ExistingEmbeddingsOnly):
  rag=module.HippoRAG(global_config=config(index))
  docs=[d['title']+'\n'+d['text'] for d in read(ROOT/'reproduce/dataset/musique_corpus.json')]
  rag.index(docs);rag.prepare_retrieval_objects()
  result.update(noop_graph_hash_unchanged=before==sha(graphfile),passages=len(rag.passage_node_keys),facts=len(rag.fact_node_keys),entities=len(rag.entity_node_keys),nodes=rag.graph.vcount(),edges=rag.graph.ecount())
  g=ig.Graph(n=3,edges=[(0,1)],directed=False);g.vs['name']=['a','b','c'];g.es['weight']=[1.]
  toy=SimpleNamespace(graph=g,node_to_node_stats={('a','b'):1.,('b','c'):1.})
  module.HippoRAG.add_new_edges(toy)
  result['offline_incremental_code_probe']={'classification':'synthetic_native_method_test_not_document_experiment','old_edge_multiplicity_after':sum(set(e)=={0,1} for e in g.get_edgelist()),'safe_incremental_certified':False}
  write(run/'native_clean_validation.json',result)
  if rebuild:
   prior_signature=signature(rag.graph);del rag
   backup=index/'historical_graph_reference.pickle'
   if not backup.exists():shutil.copy2(graphfile,backup)
   rag=module.HippoRAG(global_config=config(index,True));rag.index(docs)
   result.update(native_cached_graph_rebuild_executed=True,rebuild_graph_matches_historical=signature(rag.graph)==prior_signature,
                 rebuilt_graph_sha256=sha(graphfile),rebuilt_edges=rag.graph.ecount())
 result['elapsed_seconds']=time.time()-start;result['status']='COMPLETED';write(run/'native_clean_validation.json',result);print(json.dumps(result))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--rebuild-clean',action='store_true');a=p.parse_args();main(a.run.resolve(),a.rebuild_clean)
