"""No-network native Reader prompt/parser contract test; no embedding model load."""
from support import *
def check():
 bind_legacy(current())
 from native_runner import native_index_adapter as ix,reader_runner as rr
 ix.native_module()
 from native_runner.task_ledger import NativeLLM
 from src.hipporag.HippoRAG import HippoRAG
 from src.hipporag.prompts import PromptTemplateManager
 class Dummy:
  def request(self,payload,*a,**kw):
   result={'model':'offline-dummy','usage':{'prompt_tokens':0,'completion_tokens':0},'choices':[{'message':{'content':'Thought: Synthetic test.\nAnswer: synthetic'},'finish_reason':'stop'}]}
   return result,digest(canonical(payload)),False
 obj=HippoRAG.__new__(HippoRAG);obj.global_config=ix.config(BASE);obj.llm_model=NativeLLM(Dummy())
 obj.prompt_template_manager=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'})
 pool=[{'doc_id':docid(f'Title {i}\nSynthetic text {i}'),'text':f'Title {i}\nSynthetic text {i}','score':float(5-i)} for i in range(5)]
 r=rr.run(obj,'Synthetic question?',pool,[x['doc_id'] for x in pool])
 assert r['answer']=='synthetic' and len(r['doc_ids'])==5
 result={'native_qa_prompt_and_parser':'PASS','network_calls':0,'GPU_calls':0,'model_loads':0,'synthetic_only':True,'actual_core_sha256':sha(ROOT/'src/hipporag/HippoRAG.py')}
 put(current()/'native_reader_offline_validation.json',result);print(canonical(result))
if __name__=='__main__':check()
