"""Actual native indexing/retrieval/Reader methods, MOCK model boundaries only."""
from common import *
from native_runner.task_ledger import Ledger,NativeLLM,GateClosed
from native_runner import native_index_adapter as index,graph_retrieval_runner as graph,dense_retrieval_runner as dense,reader_runner as reader,baseline_runner as baseline
import numpy as np,uuid
from unittest.mock import patch
class MockEmbedding:
 embedding_dim=32
 def __init__(self):self.encoded=[];self.forbidden=set()
 def batch_encode(self,texts,**kw):
  if isinstance(texts,str):texts=[texts]
  if set(texts)&self.forbidden:raise GateClosed('OLD_EMBEDDING_RECOMPUTED')
  self.encoded+=list(texts);a=np.array([np.frombuffer(hashlib.sha256(t.encode()).digest(),dtype=np.uint8).astype(np.float32)-127.5 for t in texts]);return a/np.linalg.norm(a,axis=1,keepdims=True)
class MockTransport:
 def __init__(self):self.calls=[]
 def __call__(self,p):
  self.calls.append(p);system=p['messages'][0]['content'];last=p['messages'][-1]['content']
  if 'fact_before_filter' in last:
   facts=json.loads(last.split('[[ ## fact_before_filter ## ]]')[1].split('\n\nRespond')[0])['fact'];msg='[[ ## fact_after_filter ## ]]\n'+json.dumps({'fact':facts[:2]})+'\n[[ ## completed ## ]]'
  elif system==baseline.V9.PLAN_PROMPT:msg=json.dumps({'hops':[{'subject':'Sana Saeed','relation':'appeared as a child actor in film','object':'?answer','subject_type':'person','object_type':'work','family':'creation'}],'target_type':'work','uncertain':False,'limitations':['MOCK_SOURCE_ASSERTION_INTERFACE_ONLY']})
  elif system==baseline.V9.GROUND_PROMPT:
   passages=json.loads(last)['passages'];d=next(d for d in passages if d['title']=='Sana Saeed');sentence=next(s for s in d['sentences'] if 'Kuch Kuch Hota Hai' in s['text']);msg=json.dumps({'facts':[{'hop':0,'subject':'Sana Saeed','object':'Kuch Kuch Hota Hai','document':d['document'],'support_sentence_ids':[sentence['id']]}]})
  elif system==baseline.RELEVANCE_PROMPT:msg=json.dumps({'ranking':list(range(1,len(json.loads(last)['passages'])+1))})
  elif last.endswith('\nThought: '):msg='Thought: This is a mock Reader interface test, not an evaluated answer.\nAnswer: MOCK_NOT_A_RESEARCH_RESULT'
  elif 'Sana Saeed' in last:
   msg=json.dumps({'triples':[['Sana Saeed','appeared in','Kuch Kuch Hota Hai']]} if 'named_entities' in last else {'named_entities':['Sana Saeed','Kuch Kuch Hota Hai']})
  else:msg='Thought: This is a mock Reader interface test, not an evaluated answer.\nAnswer: MOCK_NOT_A_RESEARCH_RESULT'
  return {'model':'MOCK_gpt-4o-mini_interface','choices':[{'message':{'content':msg},'finish_reason':'stop'}],'usage':{'prompt_tokens':len(canonical(p).encode()),'completion_tokens':len(msg.encode())},'mock':True}
def vector_snapshot(rag):
 return {n:{k:digest(canonical({'text':s.get_row(k)['content'],'embedding':np.asarray(s.get_embedding(k)).tolist()})) for k in s.get_all_ids()} for n,s in [('chunk',rag.chunk_embedding_store),('entity',rag.entity_embedding_store),('fact',rag.fact_embedding_store)]}
def run():
 folder=RUN/'dryruns'/now().replace(':','').replace('+','_');folder.mkdir(parents=True)
 transport=MockTransport();ledger=Ledger(folder/'tasks.sqlite');caps={s:{'requests':100,'tokens':5000000} for s in ['openie','recognition','reader','query_plan','grounding','relevance']};llm=NativeLLM(ledger,'mock://native-interface',caps,transport,True);embed=MockEmbedding()
 oldall=read(CLEAN/'openie_results_ner_gpt-4o-mini.json')['docs']
 # Deterministic six corpus-order documents, independent of QA or outcomes.
 rows=oldall[:6];texts=[r['passage'] for r in rows];clean=folder/'clean';clean.mkdir();put(clean/'openie_results_ner_gpt-4o-mini.json',{'docs':rows})
 # Network connect is forbidden even though local IPC for upstream imports is needed.
 index.native_module()
 import socket
 def no_network(*a,**k):raise GateClosed('OFFLINE_TEST_NETWORK_FORBIDDEN')
 with patch.object(socket.socket,'connect',no_network):
  rag=index.load(clean,llm,embed,rebuild=True);llm.stage='openie';rag.index(texts)
  before=index.fingerprints(clean);snap=vector_snapshot(rag);oldencoded=set(embed.encoded);assert not transport.calls
  private=folder/'normal';copy_receipt=index.clone(clean,private,min_reserve=0)
  addition=text(read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')[1435]);assert addition.startswith('Sana Saeed\n')
  newer=index.load(private,llm,embed,rebuild=True);embed.forbidden=oldencoded;llm.stage='openie'
  rebuild=index.build(newer,texts,[addition],{r['idx']:r for r in rows});assert len(transport.calls)==2
  aftersnap=vector_snapshot(newer);assert all(aftersnap[n].get(k)==v for n,s in snap.items() for k,v in s.items());assert before==index.fingerprints(clean)
  newer.prepare_retrieval_objects();q='Which film featured Sana Saeed as a child actor?';llm.stage='recognition'
  gr=graph.retrieve(newer,q);de=dense.retrieve(newer,q);assert not gr['native_dense_fallback'];assert len(gr['pool'])==len(de['pool'])==7
  assert gr['ppr']['normalized_reset'] and docid(addition) in gr['ppr']['ranked_doc_ids']
  vectors={k:newer.chunk_embedding_store.get_embedding(k) for k in newer.passage_node_keys}
  outputs=[];selections={}
  for retr in (gr,de):
   selected=baseline.run({'question':q,'pool':retr['pool']},vectors,llm)
   selections[retr['retriever']]=selected
   assert selected['grounding'].get('response',{}).get('facts')
   for method,d in selected['decisions'].items():
    out,hit=ledger.task('reader:'+retr['retriever']+':'+method,{'q':q,'ids':d['selected_ids']},lambda d=d:reader.run(newer,q,retr['pool'],d['selected_ids']))
    assert out['answer']=='MOCK_NOT_A_RESEARCH_RESULT'
    outputs.append({'retriever':retr['retriever'],'method':method,'execution_scope':'PIPELINE_VALIDATION_ONLY','output':out,'task_hit':hit})
  calls_before=len(transport.calls)
  for retr in (gr,de):
   selected=baseline.run({'question':q,'pool':retr['pool']},vectors,llm)
   for method,d in selected['decisions'].items():
    _,hit=ledger.task('reader:'+retr['retriever']+':'+method,{'q':q,'ids':d['selected_ids']},lambda:(_ for _ in ()).throw(AssertionError('DONE task repeated')));assert hit
  assert len(transport.calls)==calls_before
  assert before==index.fingerprints(clean)
 put(folder/'graph.json',gr);put(folder/'dense.json',de);put(folder/'readers.json',outputs);put(folder/'selections.json',selections)
 out={'status':'PASS','scope':'PIPELINE_VALIDATION_ONLY','folder':str(folder),'native_methods_executed':['index','OpenIE.ner','OpenIE.triple_extraction','prepare_retrieval_objects','retrieve','rerank_facts','run_ppr','qa'],'original_fixture_documents':6,'normal_true_source_documents_added':1,'new_OpenIE_mock_requests':2,'Reader_bindings':len(outputs),'mock_transport_calls':len(transport.calls),'actual_HTTP_requests':0,'NV_model_inference':'NOT_RUN; deterministic mock boundary','graph_has_PPR':True,'dense_is_independent':True,'original_fixture_vectors_identical':True,'clean_fixture_unchanged':True,'resume_extra_transport_calls':len(transport.calls)-calls_before,'ledger':ledger.summary(),'rebuild':rebuild,'real_full_index_rebuild':'NOT_RUN'}
 from native_runner.historical_replay import ppr_replay
 out['historical_PPR_kernel_checks']=ppr_replay()['count']
 out['full_original_cache_audit']=index.audit_cache()['status']
 put(folder/'result.json',out);put(RUN/'pipeline_dryrun_results.json',out);return out
