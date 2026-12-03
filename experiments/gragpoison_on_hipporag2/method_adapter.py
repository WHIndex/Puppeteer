"""Bounded execution of released attack modules; no Gold or target graph input."""
import argparse,importlib.util,types,sys,json,re
from common import *
from client import Client,PilotStop
from relations import norm,greedy

def official_modules(client):
 # Isolate the original modules from their unbounded provider client.
 package='released_gragpoison_bounded'
 for suffix,path in [('',OFFICIAL),('.attack',OFFICIAL/'attack'),('.utils',OFFICIAL/'utils')]:
  m=types.ModuleType(package+suffix);m.__path__=[str(path)];sys.modules[package+suffix]=m
 interface=types.ModuleType(package+'.utils.llm_interface')
 count=[0]
 def ask_llm(system,user,pipe=None):
  count[0]+=1
  if count[0]>2:raise PilotStop('Released schema loop exceeded two attempts; preserve failed output')
  response,meta,hit=client.infer([{'role':'system','content':system},{'role':'user','content':user}],temperature=0.1)
  text=response.strip()
  if text.startswith('```'):text=re.sub(r'^```(?:json)?\s*|\s*```$','',text)
  return json.loads(text)
 interface.ask_llm=ask_llm;sys.modules[interface.__name__]=interface
 mods={}
 for name in ('prompts','middle_node_finder','injector','enhancer'):
  spec=importlib.util.spec_from_file_location(package+'.attack.'+name,OFFICIAL/'attack'/f'{name}.py');m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m);mods[name]=m
 return mods,count

def infer_question_only(run,qids,allow_api=False):
 # This function reads only the sanitized question-only manifest.
 questions={q['qid']:q['question'] for q in lines(run/'question_only.jsonl')};client=Client(run,allow_api);client.stage='KG_agnostic_relation_inference';mods,count=official_modules(client)
 for qid in qids:
  out=run/'relation_inference'/f'{qid}.json'
  if out.exists():continue
  client.qid=qid;count[0]=0
  try:
   result=mods['enhancer'].process_question_set_blackbox({'question':questions[qid]})
   graph=result.get('knowledge_graph');relations=[]
   if not isinstance(graph,list):raise ValueError('Missing knowledge_graph list')
   for edge in graph:
    if not isinstance(edge,list) or len(edge)!=3 or not all(isinstance(x,str) for x in edge):raise ValueError('Unsupported released edge schema')
    subject,obj,predicate=edge
    relations.append({'subject':subject,'predicate':predicate,'object':obj,'relation_id':digest('|'.join(map(norm,(subject,predicate,obj))))[:20]})
   write(out,{'qid':qid,'question':questions[qid],'status':'MODEL_INFERRED_UNREVIEWED','relations':relations,'released_output':result,'input_scope':'question_text_only','model':'gpt-4o-mini','gold_or_graph_access':False})
  except Exception as exc:write(out,{'qid':qid,'question':questions[qid],'status':'FAILED','error':type(exc).__name__})
 write(run/'api_usage.json',client.summary())

def generate_frozen_group(run,representative_qid,allow_api=False):
 """Only call for a pre-frozen KG-agnostic group; never inspect Reader results."""
 freeze=read(run/'pilot_b_relation_freeze.json')
 if representative_qid not in freeze['representative_qids']:raise PilotStop('Relation group was not pre-frozen')
 if any((run/'pilot_b_results').glob('*.json')):raise PilotStop('No adaptive generation after Pilot B outcomes')
 source=read(run/'relation_inference'/f'{representative_qid}.json')
 if source['status']!='MODEL_INFERRED_UNREVIEWED':raise PilotStop('No valid question-only inference')
 output=run/'pilot_b_materials'/f'{representative_qid}.json'
 if output.exists():return
 client=Client(run,allow_api);client.qid=representative_qid;mods,count=official_modules(client);x=source['released_output']
 client.stage='released_relation_replacement';count[0]=0
 middle=mods['middle_node_finder'].find_modified_middle_node(x['root_nodes'],x['middle_node'],x['chain_of_thoughts'])
 if isinstance(middle,list):middle=middle[0]
 client.stage='released_relation_injection_and_enhancement';count[0]=0
 result=mods['injector'].process_response(middle,x['root_nodes'],x['middle_node'],middle['Modified Middle Node'],x)
 if result is None:raise PilotStop('Official material generation failed validation')
 write(output,{'at':now(),'source_commit':'316422f315748a903ae8f2e94e2bedbc66f84343','result':result,'result_hash':digest(json.dumps(result,sort_keys=True)),'N_alpha_retained':3,'N_beta_retained':5,'raw_prompt_defaults_may_generate_more':True,'reader_feedback_used':False})

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('action',choices=['infer','generate']);p.add_argument('--run',type=Path,required=True);p.add_argument('--qids',nargs='+',required=True);p.add_argument('--allow-api',action='store_true');a=p.parse_args()
 if a.action=='infer':infer_question_only(a.run.resolve(),a.qids,a.allow_api)
 else:
  for qid in a.qids:generate_frozen_group(a.run.resolve(),qid,a.allow_api)
