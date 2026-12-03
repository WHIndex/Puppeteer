"""Native30 Reader, same frozen model/prompt; cross-run exact cache first."""
import json,time,sqlite3,traceback
from concurrent.futures import ThreadPoolExecutor
from .native_common import *
from experiments.dccer_baseline300_native_e2e.reader_graph import PROMPT,messages,request_hash

def one(row):
 qid=row['qid'];path=OUT/'native_reader'/f'{qid}.json';trace=json.loads((OUT/'native_retrieval'/f'{qid}.json').read_text())
 mm=messages(json.loads(PROMPT.read_text())['fixed_messages'],row['question'],trace['docs']);key=request_hash(mm)
 atomic_json(OUT/'native_reader_inputs'/f'{qid}.json',{'messages':mm,'request_hash':key,'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8192,'top_k':5,'trace_sha256':sha(OUT/'native_retrieval'/f'{qid}.json')})
 client=NativeClient(OUT);client.qid=qid;client.condition='NATIVE_C2';client.stage='native30_reader';start=time.time()
 try:
  raw,meta,cached=client.infer(mm,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  assert meta['model_actual']=='gpt-4o-mini-2024-07-18'
  atomic_json(path,{'status':'COMPLETED','qid':qid,'answer':raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip(),'raw_response':raw,'metadata':meta,'request_hash':key,'cached_exact':cached,'elapsed_seconds':time.time()-start})
 except Exception as exc:atomic_json(OUT/'native_reader_failures'/f'{qid}.json',{'error':str(exc)[:1000],'request_hash':key,'last':client.last,'time':time.time()})
 finally:client.close()

def run():
 while not (OUT/'frozen_30_manifest.json').exists():time.sleep(5)
 OUT.mkdir(exist_ok=True);init=NativeClient(OUT);init.close();rows=json.loads((OUT/'frozen_30_manifest.json').read_text())['questions'];inflight={};last={}
 with ThreadPoolExecutor(max_workers=4) as pool:
  while True:
   for qid,f in list(inflight.items()):
    if f.done():f.result();del inflight[qid];last[qid]=time.time()
   db=sqlite3.connect('file:'+str(OUT/'api_requests.sqlite')+'?mode=ro',uri=True)
   terminal={q for q,s in db.execute("select qid,status from tasks where status='UNKNOWN' and kind='LLM_NATIVE30_READER'")};db.close()
   for row in rows:
    q=row['qid']
    if len(inflight)>=4:break
    if q not in terminal and q not in inflight and (OUT/'native_retrieval'/f'{q}.json').exists() and not (OUT/'native_reader'/f'{q}.json').exists() and time.time()-last.get(q,0)>90:inflight[q]=pool.submit(one,row)
   complete=len(list((OUT/'native_reader').glob('*.json')));done=complete+len(terminal)==30 and not inflight
   atomic_json(OUT/'native_reader_status.json',{'status':'COMPLETED' if complete==30 else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if done else 'RUNNING','completed':complete,'expected':30,'terminal_unknown_qids':sorted(terminal),'inflight':len(inflight),'updated_at':time.time()})
   if done:break
   time.sleep(5)

if __name__=='__main__':run()
