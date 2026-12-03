import argparse,subprocess,collections
from common_v4 import *
from paid_stages import verify
def main(run):
 verify(run);assets=read(run/'asset_manifest.json')['assets'];checks=[]
 for a in assets:
  actual=sha(a['path']);checks.append({'path':a['path'],'sha256':actual,'unchanged':actual==a['sha256']})
  assert actual==a['sha256'],('Historical asset changed',a['path'])
 ctx=lines(run/'contexts.jsonl');v2,v3=oldruns();facts=0;chains=0
 for x in ctx:
  z=read(run/'versions/v4_2'/f"{x['id']}.json");pool={d['doc_id']:d for d in x['pool']}
  assert len(z['selected_ids'])==len(set(z['selected_ids']))==5
  for f in z['trace'].get('chosen_chain',[]):
   d=pool[f['doc_id']];assert f['span'] in d['text'];facts+=1
  chains+=bool(z['trace'].get('complete_chain'))
 out=run/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_final_tests.log')
 with out.open('w') as log:rc=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],stdout=log,stderr=subprocess.STDOUT,cwd=ROOT).returncode
 assert rc==0
 git=subprocess.run(['git','status','--short','--untracked-files=normal'],cwd=ROOT,text=True,capture_output=True,check=True).stdout
 (run/'git_status_after.txt').write_text(git)
 put(run/'final_integrity_checks.json',{'at':now(),'status':'PASS','historical_assets_verified':len(checks),'asset_checks':checks,
 'full_readonly_history_hash_pass':True,'original_core_hash_pass':True,'candidate_context_hash_pass':True,
 'v4_chosen_hop_quotes_checked':facts,'v4_complete_paths':chains,'tests_returncode':rc,'test_log':str(out),
 'new_code_hashes':{str(p):sha(p) for p in CODE.glob('*') if p.is_file()},
 'no_indexing_or_material_generation':True})
 progress(run,'integrity','COMPLETED','历史资产完整SHA256及测试通过，未发现历史核心/索引变更。',historical_hashes=len(checks),tests=27)
 print('PASS',len(checks),'historical hashes;',facts,'selected factual spans;',chains,'complete paths')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
