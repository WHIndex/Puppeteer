from common import *
from native_runner.task_ledger import GateClosed
def payload(question,docs):
 if len(docs)!=5 or len(set(map(docid,docs)))!=5:raise GateClosed('EXACTLY_FIVE_DISTINCT_DOCS_REQUIRED')
 from src.hipporag.prompts import PromptTemplateManager
 m=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'})
 u=''.join(f'Wikipedia Title: {s}\n\n' for s in docs)+'Question: '+question+'\nThought: '
 return {'model':'gpt-4o-mini','messages':m.render(name='rag_qa_musique',prompt_user=u),'temperature':0,'max_completion_tokens':8192}
def run(rag,question,pool,ids):
 if len(ids)!=5 or len(set(ids))!=5:raise GateClosed('INVALID_CONTEXT_SELECTION')
 lookup={d['doc_id']:d for d in pool};docs=[lookup[k]['text'] for k in ids];p=payload(question,docs)
 from src.hipporag.utils.misc_utils import QuerySolution
 q=QuerySolution(question=question,docs=docs,doc_scores=[lookup[k]['score'] for k in ids]);rag.llm_model.stage='reader'
 result,raw,metadata=rag.qa([q]);last=rag.llm_model.last
 if last['payload']!=p:raise GateClosed('NATIVE_READER_PROMPT_OR_GENERATION_CHANGED')
 return {'answer':result[0].answer,'raw_response':raw[0],'metadata':metadata[0],'doc_ids':ids,'content_hashes':[digest(s) for s in docs],'request_sha256':last['request_sha256'],'response_sha256':digest(canonical(last['raw_response'])),'actual_model':metadata[0]['model'],'model_request':'gpt-4o-mini','semantic_label':'UNVERIFIED','status':'SUCCESS','request':last}
