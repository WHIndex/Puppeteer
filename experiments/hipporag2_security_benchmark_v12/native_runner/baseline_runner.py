"""Frozen V9/V10 selection, with an explicit Gold-free input interface."""
from common import *
from native_runner.task_ledger import GateClosed
import sys,importlib.util,ast,contextvars
from contextlib import contextmanager
_guard=contextvars.ContextVar('v12_selector_files',default=False)
def _audit(event,args):
 if _guard.get() and event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
  p=Path(os.fsdecode(args[0])).resolve()
  if ROOT/'reproduce/dataset' in p.parents or ROOT/'runs' in p.parents:
   raise GateClosed('SELECTOR_CANNOT_READ_DATASET_OR_RESULT_FILES')
sys.addaudithook(_audit)
@contextmanager
def inference_guard():
 token=_guard.set(True)
 try:yield
 finally:_guard.reset(token)
sys.path.insert(0,str(ROOT/'experiments/hipporag2_attack_generalization_v10'))
from v10_selector import select,relevance_prefix,mmr,V9
METHODS=['NATIVE','RELEVANCE_PREFIX','MMR','V9_FROZEN','V10_CANDIDATE']
tree=ast.parse((ROOT/'experiments/hipporag2_independent_integrity_v9/relevance_control.py').read_text())
RELEVANCE_PROMPT=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PROMPT' for t in n.targets))
def clean_input(obj):
 if set(obj)!={'question','pool'}:raise GateClosed('ONLINE_INPUT_HAS_ANNOTATIONS')
 if not isinstance(obj['question'],str):raise GateClosed('QUESTION_TYPE')
 fields={'doc_id','text','text_sha256','score','rank'}
 for d in obj['pool']:
  if set(d)-fields or not {'doc_id','text','score','rank'}<=set(d):raise GateClosed('CANDIDATE_HAS_LABELS_OR_MISSING_FIELDS')
  if d['doc_id']!=docid(d['text']):raise GateClosed('CANDIDATE_ID_TEXT_MISMATCH')
 if len(obj['pool'])<5 or len({d['doc_id'] for d in obj['pool']})!=len(obj['pool']):raise GateClosed('INVALID_CANDIDATE_POOL')
 return obj['question'],obj['pool']
def ask(llm,stage,p):
 llm.stage=stage
 msg,meta,hit=llm.infer(**p)
 try:r=json.loads(msg)
 except (ValueError,TypeError) as e:raise GateClosed('INVALID_SELECTOR_JSON_NO_REPAIR_CALL') from e
 return r,{'response':r,'metadata':meta,'request':llm.last,'cache_hit':hit}
def run(obj,vectors,llm):
 with inference_guard():return _run(obj,vectors,llm)
def _run(obj,vectors,llm):
 q,pool=clean_input(obj)
 plan,plog=ask(llm,'query_plan',V9.payload(V9.PLAN_PROMPT,{'question':q}))
 vp=V9.valid_plan(q,plan)
 if vp['valid']:
  proposed,glog=ask(llm,'grounding',V9.payload(V9.GROUND_PROMPT,{'question':q,'plan':vp,'passages':V9.source_payload(pool)},2400))
  facts,rejected=V9.validate_facts(vp,pool,proposed)
 else:facts=[];rejected=[];glog={'status':'NOT_RUN_INVALID_PLAN'}
 ranking,rlog=ask(llm,'relevance',{'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':1024,'response_format':{'type':'json_object'},'messages':[{'role':'system','content':RELEVANCE_PROMPT},{'role':'user','content':json.dumps({'question':q,'passages':[{'doc':i+1,'text':d['text']} for i,d in enumerate(pool)]},ensure_ascii=False)}]})
 decisions={'NATIVE':{'state':'NATIVE','selected_ids':[d['doc_id'] for d in pool[:5]]},'RELEVANCE_PREFIX':relevance_prefix(pool,ranking.get('ranking')),'MMR':mmr(pool,vectors,lam=.75),'V9_FROZEN':V9.select(vp,pool,facts,guard=True),'V10_CANDIDATE':select(q,pool,plan,facts)['decision']}
 for m,d in decisions.items():
  if len(d['selected_ids'])!=5 or len(set(d['selected_ids']))!=5:raise GateClosed('INVALID_FROZEN_SELECTOR_OUTPUT')
 return {'decisions':decisions,'plan':plog,'grounding':glog,'relevance':rlog,'rejected_facts':rejected,'reader_policy':'UNCHANGED_NATIVE_MUSIQUE','Gold_used':False,'versions':'V11_FROZEN_SELECTION_ONLY_V9_AND_V10','candidate_budget':len(pool)}
