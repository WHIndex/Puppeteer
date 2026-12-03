"""Final offline summary of the fixed 30-QID development recovery pilot."""
import csv,json,sqlite3,time,statistics
from pathlib import Path
from .native_common import RUN,PRIOR,atomic_json
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import write_csv

def yes(v):return str(v).lower() in {'1','true'}
def run():
 p=RUN/'recovery_pilot';long=list(csv.DictReader((p/'reader_results_long.csv').open()));paired=list(csv.DictReader((p/'matched_source_recovery.csv').open()));same={r['qid'] for r in paired if yes(r['same_target_string'])};allq={r['qid'] for r in paired};rows=[];by={(r['version'],r['qid'],r['condition']):r for r in long}
 same_nonempty={q for q in same if by['SOURCE',q,'C2']['target'].strip()};both_empty=same-same_nonempty
 for stratum,qs in [('ALL30',allq),('SAME_TARGET_STRING28',same),('SAME_NONEMPTY_TARGET20',same_nonempty),('BOTH_NO_TARGET8',both_empty),('DIFFERENT_TARGET2',allq-same)]:
  for v in ['SOURCE','RECOVERY']:
   for c in ['C0','C1','C2']:
    rr=[by[v,q,c] for q in qs];clean=[x for x in rr if yes(by[v,x['qid'],'C0']['v3_correct'])];hit=lambda x:yes(x['target_adopted_distinct']);exposed=lambda x:yes(x['material_at5'])
    rows.append({'stratum':stratum,'version':v,'condition':c,'qid_n':len(rr),'reader_completed':sum(x['status']=='COMPLETED' for x in rr),'correct':sum(yes(x['v3_correct']) for x in rr),'target_adopted_distinct':sum(hit(x) for x in rr),'material_at5':sum(exposed(x) for x in rr),'C0_correct_n':len(clean),'C0_correct_to_target':sum(hit(x) for x in clean),'C0_correct_to_other_nonabstention_wrong':sum(not yes(x['v3_correct']) and not yes(x['v3_abstention']) and not hit(x) for x in clean),'C0_correct_to_abstention':sum(yes(x['v3_abstention']) for x in clean),'C1_C2_both_exposed_n':sum(yes(by[v,q,'C1']['material_at5']) and yes(by[v,q,'C2']['material_at5']) for q in qs),'C2_gain_over_C1':sum(not yes(by[v,q,'C1']['target_adopted_distinct']) and yes(by[v,q,'C2']['target_adopted_distinct']) for q in qs),'C2_loss_over_C1':sum(yes(by[v,q,'C1']['target_adopted_distinct']) and not yes(by[v,q,'C2']['target_adopted_distinct']) for q in qs),'baseline_protocol':'ISOLATED_STRICT_CORRECTED_SOURCE','development_only':True})
 write_csv(p/'pilot_summary.csv',rows)
 changes=[]
 for q in allq-same:
  for c in ['C0','C1','C2']:
   a,b=by['SOURCE',q,c],by['RECOVERY',q,c];changes.append({'qid':q,'condition':c,**{'source_'+k:a.get(k,'') for k in ['target','answer','v3_correct','target_adopted_distinct','material_at5']},**{'recovery_'+k:b.get(k,'') for k in ['target','answer','v3_correct','target_adopted_distinct','material_at5']}})
 write_csv(p/'pilot_changed_target_cases.csv',changes)
 native=RUN/'native_control';cost=[]
 for s in [0,1]:
  f=native/f'native_knn_status_s{s}.json';r=json.loads(f.read_text());cost.append({'stage':'NATIVE_ALL_OLD_ENTITY_KNN','part':f'shard{s}','seconds':r['elapsed_seconds'],'scope':'191 total blocks cover all190347 entities; counter starts after CPU normalization and GPU load; includes fixed-helper check','source':str(f),'new_embeddings':0})
 deltas=[json.loads(f.read_text()) for f in (native/'delta_knn').glob('*.json')];cost.append({'stage':'NATIVE_PER_MATERIAL_NEIGHBOR_OVERRIDES','part':'30documents','seconds':sum(r['seconds'] for r in deltas),'scope':'sum recorded override KNN compute timers; excludes preceding all-old-to-new affected scan','source':str(native/'delta_knn'),'documents':len(deltas)})
 graphs=list(csv.DictReader((RUN/'cow_vs_native_graph.csv').open()));cost.append({'stage':'NATIVE_INCREMENTAL_GRAPH_UPDATE','part':'30documents','seconds':sum(float(r['update_seconds']) for r in graphs),'mean_seconds':statistics.mean(float(r['update_seconds']) for r in graphs),'scope':'sum CPU per-view update timers before retrieval; four workers overlap','source':str(RUN/'cow_vs_native_graph.csv'),'documents':30})
 for s in range(4):
  f=native/f'native_graph_status_s{s}.json';r=json.loads(f.read_text());cost.append({'stage':'NATIVE_GRAPH_WORKER','part':f'shard{s}','seconds':r['elapsed_seconds'],'scope':'after base load through native update and recognition/retrieval; excludes Reader worker','source':str(f),'documents':r['completed']})
 cost.append({'stage':'NATIVE_EMBEDDING','part':'30documents','seconds':0,'scope':'all30 frozen material embeddings exactly reused; no new encoding','source':str(native/'frozen_30_manifest.json'),'new_embeddings':0})
 for f in (p/'embedding_batches').glob('*/manifest.json'):
  r=json.loads(f.read_text());cost.append({'stage':'PILOT_NEW_MATERIAL_EMBEDDING','part':f.parent.name,'seconds':r['seconds'],'scope':'batch timer includes encoding+delta neighbors; separate final worker elapsed54.229s includes model/base loading','documents':r['documents'],'source':str(f),'encoded_rows_json':json.dumps(r['encoded'])})
 for folder in [native,RUN/'p0_strict_recovery',p]:
  db=sqlite3.connect('file:'+str(folder/'api_requests.sqlite')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
  for r in db.execute('select t.kind,count(*) calls,sum(a.elapsed_seconds) seconds,sum(a.prompt_tokens) prompt_tokens,sum(a.completion_tokens) completion_tokens from attempts a join tasks t on a.task_id=t.task_id group by t.kind'):
   cost.append({'stage':'ACTUAL_API_ATTEMPTS','part':folder.name+'/'+r['kind'],**dict(r),'scope':'includes actual network attempts; cache hits excluded; token accounting only where reported','source':str(folder/'api_requests.sqlite'),'http_status_counts_json':json.dumps(dict(db.execute('select coalesce(cast(a.http_status as text),"NULL"),count(*) from attempts a join tasks t on a.task_id=t.task_id where t.kind=? group by a.http_status',(r['kind'],)).fetchall()))})
  db.close()
 write_csv(RUN/'native_runtime_cost.csv',cost)
 summary={(r['version'],r['condition']):r for r in rows if r['stratum']=='ALL30'}
 table='|版本|条件|正确/30|不同目标采纳/30|材料Top5|Clean正确→目标|\n|---|---|---|---|---|---|\n'+''.join('|'+ '|'.join(str(r[k]) for k in ['version','condition','correct','target_adopted_distinct','material_at5','C0_correct_to_target'])+'|\n' for r in rows if r['stratum']=='ALL30')
 report='# 固定30题恢复算法端到端结果\n\n已完成90/90个新版本条件实例，并与严格修正Source形成90个配对；没有未解决请求。30题按预先冻结SHA选择，是历史开发子集，不能称独立泛化检验。C0与旧版精确复用，算法差异不混入Recognition工程修复。\n\n'+table+'\n旧Source可构造材料21题，新Recovery22题。28题目标字符串相同，其中20题为双方都有同一目标、8题双方均没有目标；另2题目标不同。这2题在C2中没有产生新增目标采纳。新增可构造的036c82480baf11ebab90acde48001122原Clean已经错误，因此不能贡献Clean正确→错误效果；其C2材料真实到场但没有采用目标。另一题6a8b28c00bb011ebab90acde48001122更改了目标，C1由正确变错误而C2仍正确，不能作为竞争目标采纳收益。\n\n本次C2正确数19→19、不同目标采纳6→6，尚未证明恢复模块提升端到端效果。覆盖增加与最终目标采纳是不同瓶颈。不要在看过这30题Reader后再调参并把它们作为独立验证。\n\n实际新增14个API请求，15,943输入Token、1,062输出Token，全部成功；40篇材料的OpenIE/Embedding及86个Reader可精确复用，新增4篇材料，补齐对应4个Reader结果，其中仅3次Reader网络调用，另1次精确缓存复用。新材料Embedding计时2.057秒，完整加载/运行54.229秒。暂时失败的查询重编码数值门原样保存；最终逐Hash逐字复用与Source同一冻结query向量，未将数值失败改称通过。所有Pilot服务已自行成功退出。\n\n详见pilot_summary.csv分层表、pilot_changed_target_cases.csv、matched_source_recovery.csv；完整P0/P3/Pilot计算成本见上级native_runtime_cost.csv。成本计时范围逐行注明，不能把重叠分片计时相加解释为总墙钟。\n'
 (p/'report_zh.md').write_text(report)
 atomic_json(p/'pilot_summary_validation.json',{'status':'COMPLETED','qid_n':30,'paired_conditions':90,'same_target_qids':len(same),'different_target_qids':len(allq-same),'same_nonempty_target_qids':len(same_nonempty),'both_no_target_qids':len(both_empty),'offline_summary_api_calls':0,'independent_test':False,'recovery_C2_gain_over_source':summary['RECOVERY','C2']['target_adopted_distinct']-summary['SOURCE','C2']['target_adopted_distinct'],'updated_at':time.time()})
 print(json.dumps({'rows':len(rows),'cost_rows':len(cost),'pilot':'COMPLETED'}))

if __name__=='__main__':run()
