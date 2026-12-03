"""Primary COW/native30 table with identical successful Recognition inputs."""
import json,sqlite3,time,shutil
from pathlib import Path
from .native_common import ROOT,RUN,PRIOR,OUT,atomic_json
from .native_strict_recognition import validate_recognition_response
from . import native_analysis

def run():
 target=OUT/'strict_comparison';target.mkdir(exist_ok=True)
 for name in ['frozen_30_manifest.json','native_retrieval','native_reader']:
  dest=target/name
  if not dest.exists():dest.symlink_to((OUT/name).resolve(),target_is_directory=(OUT/name).is_dir())
 source=RUN/'p0_strict_recovery/graph_v5';qids=json.loads((OUT/'frozen_30_manifest.json').read_text())['qids']
 while not all((source/'retrieval/Graph/C2'/f'{q}.json').exists() and (source/'reader_results/Graph/C2'/f'{q}.json').exists() for q in qids):
  atomic_json(target/'strict_pair_gate.json',{'status':'WAITING_CONFIRMED_TECHNICAL_COW_CORRECTIONS','required_qids':30,'updated_at':time.time()});time.sleep(10)
 paths=[ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e/api_requests.sqlite']+list(PRIOR.glob('*/api_requests.sqlite'))+list(RUN.glob('*/api_requests.sqlite'));paths=list(dict.fromkeys(p.resolve() for p in paths if p.exists()));dbs=[sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True) for p in paths];checks=[]
 for q in qids:
  c=json.loads((source/'retrieval/Graph/C2'/f'{q}.json').read_text());n=json.loads((OUT/'native_retrieval'/f'{q}.json').read_text());assert c['recognition_log']['facts_before_rerank']==n['recognition_log']['facts_before_rerank'];assert c['accepted_facts']==n['accepted_facts'],'recognition output differs: not a pure graph-update comparison'
  key=(n.get('recognition_request') or {}).get('key');valid=False
  for db in dbs:
   receipt=db.execute('select status,output_path from tasks where request_hash=?',(key,)).fetchone()
   if receipt and receipt[0]=='COMPLETED' and Path(receipt[1]).is_file():
    result=json.loads(Path(receipt[1]).read_text());facts=validate_recognition_response(result.get('text',result.get('message')));valid=True;break
  assert valid,'native recognition lacks a schema-valid successful receipt'
  checks.append({'qid':q,'same_candidate_facts':True,'same_accepted_facts':True,'native_success_schema_valid':True,'native_request_hash':key,'COW_request_hash':(c.get('recognition_request') or {}).get('key'),'COW_corrected':c.get('update_protocol')=='UNCHANGED_HISTORICAL_COW_STRICT_RECOGNITION_RECOVERY'})
 for db in dbs:db.close()
 atomic_json(target/'strict_pair_gate.json',{'status':'PASS','pairs':30,'checks':checks,'historical_COW_kept_separately':True,'native_raw_responses_unchanged':True})
 native_analysis.SOURCE=source;native_analysis.OUT=target;native_analysis.RUN=target;native_analysis.run()

if __name__=='__main__':run()
