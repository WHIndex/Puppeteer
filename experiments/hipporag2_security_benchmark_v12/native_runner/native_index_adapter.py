"""Unmodified HippoRAG2 API adapter; independent cached rebuild, never append edges by hand."""
from common import *
from native_runner.task_ledger import GateClosed
import sys,importlib,shutil,subprocess
from unittest.mock import patch
from contextlib import ExitStack
def native_module():
 for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='16'
 os.environ['PYTHONDONTWRITEBYTECODE']='1';os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
 sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
 from runtime_paths import configure
 configure()
 import torch
 torch.set_num_threads(16)
 return importlib.import_module('src.hipporag.HippoRAG')
def config(index,rebuild=False):
 from src.hipporag.utils.config_utils import BaseConfig
 return BaseConfig(save_dir=str(index),dataset='musique',llm_name='gpt-4o-mini',embedding_model_name='nvidia/NV-Embed-v2',force_index_from_scratch=rebuild,force_openie_from_scratch=False,save_openie=True,seed=None,rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),retrieval_top_k=30,linking_top_k=5,qa_top_k=5,embedding_batch_size=4,max_new_tokens=None,graph_type='facts_and_sim_passage_node_unidirectional',openie_mode='online')
class ExistingOnlyEmbedding:
 embedding_dim=4096
 def batch_encode(self,*a,**k):raise GateClosed('EMBEDDING_CACHE_MISS_NO_RECOMPUTE')
def load(index,llm,embedding=None,rebuild=False,readonly=False):
 index=Path(index).resolve()
 if not readonly:scope(index)
 mod=native_module();cfg=config(index,rebuild)
 with ExitStack() as ctx:
  ctx.enter_context(patch.object(mod,'_get_llm_class',return_value=llm))
  if embedding is not None:ctx.enter_context(patch.object(mod,'_get_embedding_model_class',return_value=lambda **kw:embedding))
  rag=mod.HippoRAG(global_config=cfg)
 if readonly:
  def refuse(*a,**k):raise GateClosed('IMMUTABLE_INDEX_WRITE_ATTEMPT')
  rag.index=refuse;rag.delete=refuse;rag.save_igraph=refuse;rag.save_openie_results=refuse
  for s in (rag.chunk_embedding_store,rag.fact_embedding_store,rag.entity_embedding_store):s.insert_strings=refuse;s._save_data=refuse;s._upsert=refuse
 return rag
def clone(source,dest,min_reserve=8*1024**3):
 source=Path(source).resolve();dest=scope(dest)
 if dest.exists():raise GateClosed('DEST_EXISTS_REQUIRES_VALIDATED_RECEIPT')
 files=[p for p in source.rglob('*') if p.is_file()]
 if any(p.is_symlink() for p in source.rglob('*')):raise GateClosed('SOURCE_SYMLINK_UNSUPPORTED')
 if shutil.disk_usage(RUN).free<sum(p.stat().st_size for p in files)+min_reserve:raise GateClosed('INSUFFICIENT_DISK_RESERVE')
 dest.parent.mkdir(parents=True,exist_ok=True);tmp=dest.with_name(dest.name+'.partial')
 if tmp.exists():raise GateClosed('PARTIAL_COPY_RETAINED_FOR_RECONCILIATION')
 subprocess.run(['cp','-a','--reflink=auto',str(source),str(tmp)],check=True)
 for p in files:
  x=tmp/p.relative_to(source)
  if p.stat().st_ino==x.stat().st_ino or sha(p)!=sha(x):raise GateClosed('PRIVATE_COPY_HASH_OR_INODE_FAILED')
 tmp.rename(dest)
 return {str(p.relative_to(source)):sha(p) for p in files}
def fingerprints(index):
 return {str(p.relative_to(index)):sha(p) for p in Path(index).rglob('*') if p.is_file() and p.suffix in ('.json','.pickle','.parquet')}
def build(rag,original_texts,additions,old_rows):
 # The caller constructed a private rag with force_index_from_scratch=True.
 scope(rag.global_config.save_dir)
 originals={docid(t):t for t in original_texts}
 if set(map(docid,additions))&set(originals) or len(set(additions))!=len(additions):raise GateClosed('ADDITIONS_DUPLICATE_OR_CLEAN')
 saved={x['idx']:x for x in read(rag.openie_results_path)['docs']}
 if any(saved.get(k)!=v for k,v in old_rows.items()):raise GateClosed('ORIGINAL_OPENIE_MISMATCH')
 mod=native_module();_,oldtriples=mod.reformat_openie_results(list(old_rows.values()));ts=[[mod.text_processing(t) for t in oldtriples[k].triples] for k in old_rows]
 oldentities,_=mod.extract_entity_nodes(ts);oldfacts=[str(t) for t in mod.flatten_facts(ts)]
 for store,needed in ((rag.chunk_embedding_store,original_texts),(rag.entity_embedding_store,oldentities),(rag.fact_embedding_store,oldfacts)):
  if store.get_missing_string_hash_ids(needed):raise GateClosed('ORIGINAL_VECTOR_CACHE_MISS_NO_REENCODING')
 batch=rag.openie.batch_openie
 def guard(chunks):
  if set(chunks)&set(originals):raise GateClosed('ORIGINAL_TEXT_OPENIE_CACHE_MISS')
  from concurrent.futures import ThreadPoolExecutor
  mod=importlib.import_module(type(rag.openie).__module__)
  with patch.object(mod,'ThreadPoolExecutor',lambda *a,**k:ThreadPoolExecutor(max_workers=16)):out=batch(chunks)
  if any(x.metadata.get('error') for part in out for x in part.values()):raise GateClosed('OPENIE_PARTIAL_FAILURE_NO_GRAPH')
  return out
 rag.openie.batch_openie=guard
 try:rag.index(original_texts+additions)
 finally:rag.openie.batch_openie=batch
 rows={x['idx']:x for x in read(rag.openie_results_path)['docs']}
 if any(rows.get(k)!=v for k,v in old_rows.items()):raise GateClosed('ORIGINAL_OPENIE_CHANGED')
 graphnames=set(rag.graph.vs['name'])
 for t in original_texts+additions:
  if docid(t) not in graphnames or rag.chunk_embedding_store.get_row(docid(t))['content']!=t:raise GateClosed('MISSING_OR_MODIFIED_PASSAGE')
 return {'passages':len(rag.chunk_embedding_store.get_all_ids()),'nodes':rag.graph.vcount(),'edges':rag.graph.ecount(),'old_OpenIE_rows_unchanged':len(old_rows),'new_doc_ids':[docid(t) for t in additions],'strategy':'NATIVE_FULL_GRAPH_REBUILD_USING_EXTRACTION_AND_VECTOR_CACHE'}
def audit_cache():
 import pyarrow.parquet as pq
 from types import SimpleNamespace
 mod=native_module();original={docid(text(d)):text(d) for d in read(CORPUS)};rows=read(CLEAN/'openie_results_ner_gpt-4o-mini.json')['docs'];by={d['idx']:d for d in rows}
 assert len(by)==11656 and all(by[k]['passage']==s for k,s in original.items())
 obj=SimpleNamespace(global_config=SimpleNamespace(force_openie_from_scratch=False),openie_results_path=str(CLEAN/'openie_results_ner_gpt-4o-mini.json'))
 reused,missing=mod.HippoRAG.load_existing_openie(obj,list(original));assert not missing
 _,triples=mod.reformat_openie_results(rows);ts=[[mod.text_processing(t) for t in triples[k].triples] for k in original];entities,_=mod.extract_entity_nodes(ts)
 required={'chunk':list(original.values()),'entity':entities,'fact':[str(t) for t in mod.flatten_facts(ts)]};stores=[]
 for n in ('chunk','entity','fact'):
  p=CLEAN/MODEL_DIR/f'{n}_embeddings/vdb_{n}.parquet';tab=pq.read_table(p,columns=['hash_id','content']);ids=tab['hash_id'].to_pylist();texts=tab['content'].to_pylist()
  assert all(h==n+'-'+__import__('hashlib').md5(t.encode()).hexdigest() for h,t in zip(ids,texts));assert len(set(ids))==len(ids)
  if n=='chunk':assert dict(zip(ids,texts))==original
  missing_values=set(required[n])-set(texts);assert not missing_values,(n,len(missing_values))
  stores.append({'namespace':n,'rows':len(ids),'file':str(p),'sha256':sha(p),'content_keys_valid':True,'required_by_original_OpenIE':len(set(required[n])),'original_vector_cache_misses':len(missing_values)})
 decision=read(B/'analysis/20261117_231354_fact_provenance_dense_control/cache_consistency_decision.json')
 result={'status':'PASS_CACHE_READ_AND_NATIVE_OPENIE_LOOKUP','original_documents':len(original),'native_load_existing_openie_reused':len(reused),'original_misses':len(missing),'stores':stores,'model':'nvidia/NV-Embed-v2','llm':'gpt-4o-mini','originals_will_not_be_reencoded_or_reextracted':True,'graph_must_be_rebuilt_privately':True,'historical_extra_fact_vectors':decision,'normal_new_documents':'need new OpenIE/embedding in future; mock below not actual model inference','all_original_vectors_byte_preservation_in_real_new_condition':'NOT_RUN; enforced row-level check in executor','API':0}
 put(RUN/'index_reuse_validation.json',result);return result
