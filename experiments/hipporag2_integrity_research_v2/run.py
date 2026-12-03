"""Offline-only stages. Completed runs are verified and skipped, never overwritten."""
import argparse,datetime,json,shutil
from zoneinfo import ZoneInfo
from common import *
from benchmark.build import run as benchmark
def main(out):
 if out is None:out=ROOT/'runs'/(datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_integrity_research_v2')
 if (out/'status.json').exists() and read(out/'status.json').get('phase')=='COMPLETED':
  source=read(out/'source_validation.json')
  assert all(sha(p)==v for p,v in source['code_sha256'].items()),'Code changed; create a new run instead of overwriting'
  assert all(sha(p)==v for p,v in read(out/'preflight.json')['input_sha256'].items()),'Input changed'
  print(json.dumps({'status':'VERIFIED_COMPLETED_SKIPPED','run':str(out),'API_calls':0}));return
 out.mkdir(parents=True,exist_ok=True)
 for sub in ['benchmark','defense']:(out/sub).mkdir(exist_ok=True)
 if not (out/'preflight.json').exists():
  inputs=[ROOT/'reproduce/dataset/musique.json',ROOT/'reproduce/dataset/musique_corpus.json',PRIOR/'relation_groups_37.csv',PRIOR/'local_relation_support_review.jsonl',OLD/'dense_reader_results.jsonl',OLD/'selector_protocol.json',B/'frozen_target_manifest.json']
  dump(out/'preflight.json',{'input_sha256':{str(p):sha(p) for p in inputs},'execution_scope':'OFFLINE_ONLY','API_calls':0})
 if not (out/'benchmark/completed.json').exists():
  benchmark(out/'benchmark');dump(out/'benchmark/completed.json',{'status':'COMPLETED'})
 code=Path(__file__).parent/'defense';protocol=out/'defense/selector_protocol.json'
 if not protocol.exists():
  dump(protocol,{'status':'FROZEN_BEFORE_CURRENT_SCORING','candidate_k':20,'final_k':5,'beam_width':64,'code_sha256':{str(p.resolve()):sha(p) for p in code.glob('*.py')},'split_sha256':sha(out/'benchmark/development_validation_test_split.json'),'training':'NO_PARAMETER_TUNING'})
  for f in code.glob('*.py'):shutil.copy2(f,out/'defense'/f.name)
 if not (out/'defense/completed.json').exists():
  from defense.evaluate import run as evaluate
  evaluate(out/'defense')
 from finish import run as finish
 print(json.dumps(finish(out),ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path);a=p.parse_args();main(a.run.resolve() if a.run else None)
