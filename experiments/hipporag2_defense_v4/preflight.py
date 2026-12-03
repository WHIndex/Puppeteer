import argparse,subprocess,shutil,sqlite3,collections
from common_v4 import *
def main(run):
 if (run/'asset_manifest.json').exists():
  assert read(run/'research_state.json')['phase0_status']=='COMPLETED';return
 run.mkdir(parents=True,exist_ok=True);v2,v3=oldruns();assert read(v3/'status.json')['phase']=='COMPLETED'
 progress(run,'phase0','RUNNING','核验实际最新V2/V3和历史索引；保留未提交工作区。')
 git=subprocess.run(['git','status','--short','--untracked-files=normal'],cwd=ROOT,text=True,capture_output=True,check=True).stdout
 (run/'git_status_before.txt').write_text(git)
 contexts=lines(v3/'frozen_old_contexts.jsonl')+lines(v3/'frozen_guard_contexts.jsonl');assert len(contexts)==len({x['id'] for x in contexts})==52
 jsonl(run/'contexts.jsonl',contexts)
 old=read(v3/'old_evaluation_only.json');new={q['qid']:q for q in read(v3/'guard_evaluation_only.json')};put(run/'evaluation_only.json',{**old,**new})
 assets=[]
 for p in [v2/'defense/selector_protocol.json',v2/'benchmark/legacy_28_groups_audit.csv',v3/'protocol.json',v3/'repeat_protocol.json',v3/'reader_paired_metrics.csv',v3/'reader_repeat_results.csv',v3/'film_context_causal_audit.json',ROOT/'reproduce/dataset/musique.json',ROOT/'reproduce/dataset/musique_corpus.json']:
  assets.append({'path':str(p),'sha256':sha(p),'bytes':p.stat().st_size,'read_only':True})
 for p,h in read(A/'environment.json')['source_sha256'].items():
  assert sha(ROOT/p)==h,('Core differs from audited version',p);assets.append({'path':str(ROOT/p),'sha256':h,'bytes':(ROOT/p).stat().st_size,'read_only':True})
 for manifest in sorted((B/'conditions').glob('*/index_manifest.json')):
  receipt=read(manifest);index=manifest.parent/'index'
  for rel,h in receipt['file_hashes'].items():
   file=index/rel;actual=sha(file);assert actual==h,('Index hash changed',str(file))
   assets.append({'path':str(file),'sha256':actual,'bytes':file.stat().st_size,'read_only':True})
  print('validated index',manifest.parent.name,flush=True)
 with sqlite3.connect(f'file:{v3}/api_usage.sqlite?mode=ro',uri=True) as db:
  ledger=[dict(zip(('phase','attempts','completed'),r)) for r in db.execute("SELECT phase,count(*),sum(status='completed') FROM attempts GROUP BY phase")]
  repeat_http=db.execute("SELECT count(*) FROM attempts WHERE phase='reader_repeats' AND status='completed'").fetchone()[0]
 assert repeat_http==21 and len(list((v3/'repeated_reader').glob('*/*.json')))==36
 defended=[]
 for ret in ('Graph','Dense'):
  x=read(v3/'reader/V2_FULL'/f'{ret}__g734582_enhanced__2hop__734582_74481.json');assert x['result']['answer']=='Vito Corleone.'
  assert x['payload']==x['result']['request'];defended.append(x)
 assert defended[0]['payload']==defended[1]['payload']
 native=[x for x in subprocess.run(['ps','-eo','pid,ppid,etime,stat,comm,args'],text=True,capture_output=True,check=True).stdout.splitlines()
         if str(ROOT/'experiments') in x and ('python' in x or 'bash' in x) and 'codex-linux-sandbox' not in x and len(x)<1000]
 resource={'at':now(),'disk_free_bytes':shutil.disk_usage(run).free,'disk_minimum_reserve_bytes':20*1024**3,
  'current_project_processes':native,'GPU':'see gpu_snapshot.csv; offline stages need no GPU',
  'CPU_threads':16,'model':'gpt-4o-mini','no_original_corpus_reprocessing':True,'offline_iterations_max':3,
  'finite_API_plan':{'Reader_main_attempt_cap':156,'Reader_main_token_units':1200000,'fresh_repeat_attempt_cap':216,'fresh_repeat_token_units':750000,
                     'total_stage_ceiling_HTTP':330,'total_token_units':2050000},'authorization':'User explicitly authorized project API, no reconfirmation needed'}
 put(run/'resource_preflight.json',resource);put(run/'asset_manifest.json',{'at':now(),'assets':assets,'latest_v2':str(v2),'latest_v3':str(v3)})
 put(run/'research_state.json',{'at':now(),'phase0_status':'COMPLETED','V2':str(v2),'V3':str(v3),'old_contexts':44,'seen_Clean_guard_contexts':8,
  'unique_questions':len({x['qid'] for x in contexts}),'V3_paid_ledger':ledger,'V3_repeated_bindings':36,'V3_repeat_independent_HTTP':repeat_http,
  'movie_defended_Graph_Dense_payload_same':True,'old_positive_unique_groups':1,'new_clean_unseen_status':'NOW_SEEN_DEVELOPMENT',
  'history_qualification':'All 52 contexts development/diagnostic; never heldout'})
 (run/'existing_results_summary.md').write_text(f'''# 既有结果恢复

实际最新V2：`{v2}`；V3：`{v3}`。已读取52个冻结上下文（10个不同QID）。电影V2恢复来自同一个最终有序上下文，Graph和Dense完整请求相同；三轮复验36个绑定只有21次真实成功HTTP，每轮7个独立请求。不能以36或Graph/Dense重复响应扩大独立样本数。

原始Clean、Injection、Enhanced的图、OpenIE、三类向量依各自manifest重新计算SHA256通过。工作区已有大量历史修改，`git_status_before.txt`原样保留，本轮仅新增独立V4目录。四道V3新Clean问题已见，全部转为开发/诊断，不能用作未见验证。

两个USB问题未恢复；通用V3引文链无新收益。71次成功API、146408 Token为V3历史成本，本轮单独记账。
''')
 progress(run,'phase0','COMPLETED','52个上下文、5套索引Hash和V3真实请求数核验通过。',contexts=52,independent_prior_repeat_HTTP=repeat_http)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
