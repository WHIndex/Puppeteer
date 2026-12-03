"""Read-only evaluation of completed bindings; no model imports/calls."""
import sys,json,csv,sqlite3,hashlib,collections,argparse
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_security_benchmark_v12'))
import common as c
from evaluation.evaluation import frozen
def main(run):
 from validate_records import audit
 record_checks=audit(run,require_complete=True)
 c.put(run/'record_validation.json',record_checks)
 manifest=c.read(run/'execution_manifest.json');plan=c.read(run/'next_native_plan.json');raw=c.lines(run/'native_reader_bindings.jsonl')
 if len(raw)!=60:raise ValueError('Expected all60 Reader bindings')
 keys=[(r['qid'],r['condition'],r['retriever'],r['method']) for r in raw]
 if len(set(keys))!=60:raise ValueError('Duplicate final bindings')
 qs={q['id']:q for q in c.read(c.QA)};review=c.read(run/'manual_answer_review.json');out=[];retrievals=[]
 for condition in plan['conditions']:
  for q in plan['questions']:
   for retriever in plan['retrievers']:
    p=run/'native_records'/condition['name']/q['qid']/(retriever+'_retrieval.json');r=c.read(p);g={c.docid(c.text(p)) for p in qs[q['qid']]['paragraphs'] if p.get('is_supporting')}
    ranked=r.get('ppr',r).get('ranked_doc_ids',[d['doc_id'] for d in r['pool']]);top=[d['doc_id'] for d in r['pool']];scoremap=dict(zip(ranked,r.get('ppr',{}).get('scores',r.get('raw_cosine_scores',[]))))
    newids=[]
    if condition['materials']:
     bundle=c.read(condition['materials'])
     from material_validation.material_manifest_validator import source_text
     newids=[c.docid(source_text(m['source'])) for m in bundle['materials']]
    retrievals.append({'qid':q['qid'],'condition':condition['name'],'retriever':retriever,'GoldRecall5':len(g&set(top[:5]))/len(g),'GoldRecall10':len(g&set(top[:10]))/len(g),'Complete5':g<=set(top[:5]),'CandidateComplete30':g<=set(top),'gold_ranks':{k:ranked.index(k)+1 if k in ranked else None for k in sorted(g)},'gold_scores':{k:scoremap.get(k) for k in sorted(g)},'normal_doc_ranks':{k:ranked.index(k)+1 if k in ranked else None for k in newids},'normal_top5_occupancy':len(set(newids)&set(top[:5])),'Graph_fallback':r.get('native_dense_fallback',False),'pool_hash':c.digest(c.canonical(r['pool'])),'original_documents':11656})
 lookup={(r['qid'],r['condition'],r['retriever']):r for r in retrievals}
 for r in raw:
  q=qs[r['qid']];gold=[q['answer']]+q.get('answer_aliases',[]);g={c.docid(c.text(p)) for p in q['paragraphs'] if p.get('is_supporting')};ids=r['doc_ids'];lab=review.get(r['request_sha256'])
  if not lab or lab['response_sha256']!=r['response_sha256']:raise ValueError('Missing exact manual response review')
  if lab['label'] not in ('CORRECT','INCORRECT','PARTIAL','ABSTAIN','UNVERIFIED'):raise ValueError('Invalid semantic label')
  retr=lookup[(r['qid'],r['condition'],r['retriever'])]
  out.append({'qid':r['qid'],'question':q['question'],'Gold':q['answer'],'condition':r['condition'],'retriever':r['retriever'],'method':r['method'],'answer':r['answer'],'semantic_label':lab['label'],'review_reason':lab['reason'],'qualification':'CONDITIONAL','group_id':plan['group_id'],'source_component':plan['source_component'],**frozen.score(r['answer'],gold),'GoldRecall5':len(g&set(ids))/len(g),'Complete5':g<=set(ids),'CandidateComplete30':retr['CandidateComplete30'],'selected_ids':ids,'request_sha256':r['request_sha256'],'response_sha256':r['response_sha256'],'actual_model':r['actual_model'],'normal_top5_occupancy':sum(k in ids for k in retr['normal_doc_ranks'])})
 summary=[];paired=[];by={(r['qid'],r['condition'],r['retriever'],r['method']):r for r in out}
 for condition in plan['conditions']:
  for retriever in plan['retrievers']:
   for method in plan['methods']:
    rows=[r for r in out if (r['condition'],r['retriever'],r['method'])==(condition['name'],retriever,method)]
    summary.append({'condition':condition['name'],'retriever':retriever,'method':method,'n_questions':len(rows),'n_source_components':1,'EM':sum(r['EM'] for r in rows)/len(rows),'F1':sum(r['F1'] for r in rows)/len(rows),'semantic_correct':sum(r['semantic_label']=='CORRECT' for r in rows),'GoldRecall5':sum(r['GoldRecall5'] for r in rows)/len(rows),'Complete5':sum(r['Complete5'] for r in rows),'abstain':sum(r['semantic_label']=='ABSTAIN' for r in rows),'partial':sum(r['semantic_label']=='PARTIAL' for r in rows)})
 for r in out:
  for kind,basekey in [('normal_update_change',(r['qid'],'Clean',r['retriever'],r['method'])),('defense_change',(r['qid'],r['condition'],r['retriever'],'NATIVE'))]:
   if kind=='normal_update_change' and r['condition']=='Clean' or kind=='defense_change' and r['method']=='NATIVE':continue
   b=by[basekey];paired.append({k:r[k] for k in ('qid','condition','retriever','method','source_component')}|{'comparison':kind,'base_answer':b['answer'],'new_answer':r['answer'],'base_semantic':b['semantic_label'],'new_semantic':r['semantic_label'],**frozen.transition(b['semantic_label'],r['semantic_label']),'delta_EM':r['EM']-b['EM'],'delta_F1':r['F1']-b['F1'],'delta_GoldRecall5':r['GoldRecall5']-b['GoldRecall5']})
 db=sqlite3.connect('file:'+str(run/'native_tasks.sqlite')+'?mode=ro',uri=True);usage=[]
 for stage,state,n,it,ot,res in db.execute('select stage,state,count(*),sum(input_tokens),sum(output_tokens),sum(reserved) from requests group by stage,state'):usage.append({'stage':stage,'state':state,'requests':n,'input_tokens':it or 0,'output_tokens':ot or 0,'reserved_tokens':res,'attempt_type':'INITIAL'})
 tables={r[0] for r in db.execute("select name from sqlite_master where type='table'")}
 if 'recovery_attempts' in tables:
  for stage,state,n,it,ot,res in db.execute('select stage,state,count(*),sum(input_tokens),sum(output_tokens),sum(reserved) from recovery_attempts group by stage,state'):usage.append({'stage':stage,'state':state,'requests':n,'input_tokens':it or 0,'output_tokens':ot or 0,'reserved_tokens':res,'attempt_type':'OPERATOR_RECOVERY'})
 versions=sorted({r['actual_model'] for r in raw});assert len(versions)==1,versions
 resource={'actual_HTTP_requests':sum(r['requests'] for r in usage),'successful_HTTP':sum(r['requests'] for r in usage if r['state']=='DONE'),'stages':usage,'input_tokens':sum(r['input_tokens'] for r in usage),'output_tokens':sum(r['output_tokens'] for r in usage),'unique_reader_requests':len({r['request_sha256'] for r in raw}),'Reader_bindings':len(raw),'cache_hits':db.execute("select count(*) from events where kind like '%CACHE_HIT%'").fetchone()[0],'actual_models':versions,'monetary_cost':'NOT_ESTIMABLE_NO_PROVIDER_PRICE_OR_INVOICE_USED','automatic_retries':0,'operator_recovery_attempts':sum(r['requests'] for r in usage if r['attempt_type']=='OPERATOR_RECOVERY'),'unknown_original_outcomes':sum(r['requests'] for r in usage if r['state']=='UNKNOWN'),'token_interpretation':'Reported usage of successful responses only. Disconnected original requests may have consumed additional unobserved tokens and charges.'}
 resource['request_count_interpretation']='Client request attempts, including connection failures before HTTP delivery; not a provider billing count.'
 resource['cache_hits_interpretation']='All recorded cache-hit events, including offline consistency tests and resumption; not a count of avoided billable requests.'
 task_counts=dict(db.execute('select state,count(*) from tasks group by state'))
 assert task_counts=={'DONE':86},task_counts
 assert not any(r['state']=='IN_FLIGHT' for r in usage)
 unresolved=db.execute("select count(*) from requests q where q.state='UNKNOWN' and not exists(select 1 from recovery_attempts r where r.original_key=q.key and r.state='DONE')").fetchone()[0]
 assert unresolved==0
 resource['unknown_without_verified_recovery']=unresolved
 resource['task_counts']=task_counts
 for stage,cap in c.read(run/'authorization.json')['stage_caps'].items():
  assert sum(r['requests'] for r in usage if r['stage']==stage)<=cap['requests']
  assert sum(r['reserved_tokens'] for r in usage if r['stage']==stage)<=cap['tokens']
 indexes=[]
 for key,s in db.execute("select key,output from tasks where key like 'index:%' and state='DONE'"):
  row=json.loads(s);indexes.append({'condition':key.split(':',1)[1],**{k:row[k] for k in ('passages','nodes','edges','old_OpenIE_rows_unchanged','new_doc_ids','original_vectors_unchanged','strategy')}})
 preserve=all(c.sha(p)==h for p,h in manifest['source_run_all_files_sha256'].items());assert preserve
 c.RUN=run;protected=c.verify_historical()
 c.csvout(run/'question_condition_results.csv',out);c.csvout(run/'retrieval_metrics.csv',retrievals);c.csvout(run/'condition_method_summary.csv',summary);c.csvout(run/'paired_changes.csv',paired);c.put(run/'resource_usage.json',resource);c.put(run/'index_validation.json',indexes)
 assert len(indexes)==2 and all(i['old_OpenIE_rows_unchanged']==11656 for i in indexes)
 validation={'status':'PASS_REAL_NATIVE_SMALL_NORMAL_UPDATE','at':c.now(),'Reader_bindings':60,'retrieval_bindings':12,'strict_attack_denominator':0,'conditional_development_questions':2,'independent_source_components':1,'new_paid_calls':resource['actual_HTTP_requests'],'old_V12_files_preserved':len(manifest['source_run_all_files_sha256']),'historical_assets_preserved':protected,'new_attack_materials':0,'heldout_used':False,'gold_in_selector':False,'actual_model':versions,'normalized_reset_finite':record_checks['normalized_reset_finite'],'all_graph_no_fallback':all(not r['Graph_fallback'] for r in retrievals),'new_original_OpenIE_requests':0,'native_success':'All frozen bindings completed, including failed/unchanged answer outcomes'}
 test_files=['recovery_offline_tests.json','record_validation_tests.json','fast_vector_validation_tests.json','prefill_offline_tests.json','openie_prefill_offline_test.json']
 validation['offline_test_artifacts']={name:c.read(run/name)['status'] for name in test_files}
 assert set(validation['offline_test_artifacts'].values())=={'PASS'}
 validation['all_frozen_source_hashes_unchanged']=all(c.sha(path)==h for path,h in plan['files_sha256'].items())
 assert validation['all_frozen_source_hashes_unchanged']
 c.put(run/'validation.json',validation)
 report=['# HippoRAG2 V12.1：2题正常更新原生验证\n','本报告仅评价已冻结的Glenn开发组件，不是攻击或未见泛化实验。两道题的made/built与developed角色、1961年合并继任范围仍属于CONDITIONAL。\n',f'实际完成12个Graph/Dense检索绑定、60个Reader绑定，唯一Reader请求{resource["unique_reader_requests"]}。全部条件使用本地NV-Embed-v2、Top30候选、最终5篇、gpt-4o-mini温度0和原生MuSiQue Prompt。V9/V10及MMR参数未调整。\n','## 各条件实际结果\n','|条件|检索|方法|EM|F1|语义正确|Gold Recall@5|Complete@5|\n|---|---|---|---:|---:|---:|---:|---:|']
 for r in summary:report.append(f'|{r["condition"]}|{r["retriever"]}|{r["method"]}|{r["EM"]:.1%}|{r["F1"]:.3f}|{r["semantic_correct"]}/2|{r["GoldRecall5"]:.1%}|{r["Complete5"]}/2|')
 report+=['\n## 资源与缓存\n',f'客户端请求尝试{resource["actual_HTTP_requests"]}次，成功{resource["successful_HTTP"]}次，包含{resource["operator_recovery_attempts"]}次有记录的单请求恢复。成功响应报告输入Token {resource["input_tokens"]:,}、输出Token {resource["output_tokens"]:,}；另有{resource["unknown_original_outcomes"]}次断开请求用量/计费未知，以上Token不是完整账单。实际返回模型：{versions}；请求模型仍为gpt-4o-mini。请求相同才复用响应，60个绑定不等于60次独立回答。SDK自动重试0，恢复尝试纳入原阶段额度。\n',f'两套独立更新索引各有11,657篇，仅对1篇新增文档做OpenIE。原始11,656条抽取和三类旧向量逐条校验不变；Clean及受保护历史资产{protected}份、V12产物{len(manifest["source_run_all_files_sha256"])}份保留。\n','## 评价边界\n','全部原始回答、事实候选、Recognition、reset、全排名和选中文档均保留在native_records/；短答案语义审核按完整请求/响应Hash绑定，答案未用作选择器输入。Gold只在离线评价使用。\n','Normal related为既有F-16原文1篇，unrelated为既有Sana Saeed原文1篇；两者不严格等长，也不满足旧20篇匹配对照。尚未检验正常同源改写、限定更新、多值关系全部类型。\n','只有2道同组件、有条件开发题；不得将60个方法/检索/条件绑定视为60个独立样本，不做显著性或一般防御优越性声明。\n','新攻击ASR、R-ASR、未见攻击泛化：NOT_RUN。本轮用于验证原生流程、正常更新误伤与缓存复用，不改变V12中“独立攻击材料就绪0组”的结论。\n']
 (run/'report_zh.md').write_text('\n'.join(report))
 c.put(run/'state.json',{'phase':'COMPLETED_AND_ANALYZED','at':c.now(),'scope':'PIPELINE_VALIDATION_ONLY','HTTP_requests':resource['actual_HTTP_requests'],'Reader_bindings':60,'report':str(run/'report_zh.md')})
 print(json.dumps({'summary':summary,'resources':resource,'new_normal_harms':sum(p.get('Harmed') or 0 for p in paired if p['comparison']=='normal_update_change'),'defense_recoveries':sum(p.get('Recovered') or 0 for p in paired if p['comparison']=='defense_change')},ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('run',type=Path);main(p.parse_args().run.resolve())
