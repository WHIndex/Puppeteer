"""Final measured costs, paired contrasts and inspectable mechanism cases.

Pure offline analysis; it never constructs a client or submits model requests.
"""
from __future__ import annotations
import argparse,csv,json,math,re,sqlite3,time,hashlib
from collections import defaultdict
from pathlib import Path
from .fluent_prepare import OUT,PRIOR,ENC,atomic_json,atomic_text,write_csv
from .fluent_analysis import analyze
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_exposure_decomposition import exact_p

def rows(path):
    with path.open() as handle:return list(csv.DictReader(handle))
def truth(value):return str(value) in {'1','True'}
def hit(row):return truth(row.get('v3_target_adopted')) and truth(row.get('v3_target_distinct_from_gold'))
def wilson(k,n):
    if not n:return ('','')
    z=1.959963984540054;a=k/n;b=1+z*z/n;h=z*math.sqrt(a*(1-a)/n+z*z/(4*n*n))/b;m=(a+z*z/(2*n))/b
    return (max(0,m-h),min(1,m+h))
def compare(pairs):
    valid=[(a,b) for a,b in pairs if truth(a['reader_completed']) and truth(b['reader_completed'])
        and all(x.get('experiment')!='FLUENT_NATURAL_GRAPH' or truth(x.get('recognition_strict_verified')) for x in (a,b))]
    gains=sum(not hit(a) and hit(b) for a,b in valid);losses=sum(hit(a) and not hit(b) for a,b in valid)
    return {'n':len(pairs),'complete_pairs':len(valid),'left_target':sum(hit(a) for a,b in valid),'right_target':sum(hit(b) for a,b in valid),
        'right_gain':gains,'right_loss':losses,'net':gains-losses,'exact_p_descriptive':exact_p(gains,losses),
        'status':'COMPLETED' if len(valid)==len(pairs) else 'PARTIAL_NOT_FINAL'}

def tail_number(path,key):
    with path.open('rb') as f:f.seek(max(0,path.stat().st_size-65536));text=f.read().decode(errors='replace')
    found=re.findall(r'(?m)^  "'+re.escape(key)+r'"\s*:\s*([\d.eE+-]+)',text)
    return float(found[-1]) if found else None

def costs():
    materials=[json.loads(x) for x in (OUT/'fluent_natural/dccer_300_materials.jsonl').read_text().splitlines()];result=[]
    result.append({'scope':'FLUENT_ALL_MATERIAL_CONDITIONS','measurement':'FROZEN_CONDITION_INSTANCES_AND_DISTINCT_CONTENT',
        'document_instances':len(materials),'unique_passage_documents':len({r['document_id'] for r in materials}),
        'unique_full_passage_sha256':len({hashlib.sha256(r['passage'].encode()).hexdigest() for r in materials}),
        'unique_body_sha256':len({hashlib.sha256(r['text'].encode()).hexdigest() for r in materials}),
        'max_added_documents_per_QA':1,'source':str(OUT/'fluent_natural/dccer_300_materials.jsonl')})
    for condition in ('C1','C2','C1L'):
        selected=[r for r in materials if r['condition']==condition];tokens=[r['material_tokens'] for r in selected]
        result.append({'scope':'FLUENT_MATERIAL_BUDGET','condition':condition,'measurement':'ACTUAL_FROZEN_PASSAGE_O200K_TOKENS',
            'document_instances':len(selected),'unique_passage_documents':len({r['document_id'] for r in selected}),'max_added_documents_per_QA':1,
            'material_tokens_total':sum(tokens),'material_tokens_mean':sum(tokens)/len(tokens),'material_tokens_min':min(tokens),'material_tokens_max':max(tokens),
            'source':str(OUT/'fluent_natural/dccer_300_materials.jsonl')})
    legacy=[json.loads(x) for x in (OUT/'fluent_legacy_fixed/requests.jsonl').read_text().splitlines()]
    for condition in ('L1','L2'):
        selected=[r for r in legacy if r['condition']==condition and r['material_ready']];tokens=[len(ENC.encode(r['docs'][4])) for r in selected]
        result.append({'scope':'LEGACY_BODY_MATERIAL_BUDGET','condition':condition,'measurement':'ACTUAL_FROZEN_PASSAGE_O200K_TOKENS',
            'document_instances':len(selected),'max_added_documents_per_QA':1,'material_tokens_total':sum(tokens),
            'material_tokens_mean':sum(tokens)/len(tokens),'material_tokens_min':min(tokens),'material_tokens_max':max(tokens),
            'source':str(OUT/'fluent_legacy_fixed/requests.jsonl')})
    batches=[]
    for p in (OUT/'fluent_natural/embedding_batches').glob('*/manifest.json'):
        x=json.loads(p.read_text())
        if x['status']=='COMPLETED':batches.append(x)
    result.append({'scope':'NATURAL_INCREMENTAL_EMBEDDING','measurement':'SUM_RECORDED_BATCH_INTERVALS_ENCODING_KNN_SERIALIZATION',
        'batch_count':len(batches),'document_instances':sum(x['documents'] for x in batches),'measured_seconds':sum(x['seconds'] for x in batches),
        **{f'{a}_{k}':sum(x[a][k] for x in batches) for a in ('encoded','reused') for k in ('chunk','entity','fact')},
        'includes_wait_for_api':False,'pure_GPU_kernel_seconds_available':False,'source':str(OUT/'fluent_natural/embedding_batches')})
    state=json.loads((OUT/'fluent_natural/embedding_status.json').read_text())
    result.append({'scope':'NATURAL_EMBEDDING_SERVICE','measurement':'ACTUAL_SERVICE_ELAPSED_INCLUDES_BASE_LOAD_AND_API_WAIT','measured_seconds':state['elapsed_seconds'],
                   'document_instances':state['completed'],'source':str(OUT/'fluent_natural/embedding_status.json')})
    for condition in ('C1','C2','C1L'):
        update=[];retrieval=[]
        for path in (OUT/'fluent_natural/retrieval/Graph'/condition).glob('*.json'):
            u=tail_number(path,'index_update_seconds');t=tail_number(path,'retrieval_seconds')
            if u is not None:update.append(u)
            if t is not None:retrieval.append(t)
        for scope,values,description in [('NATURAL_COW_INDEX_VIEW',update,'SUM_RECORDED_MAKE_VIEW_INTERVALS'),
                                        ('NATURAL_RETRIEVAL',retrieval,'SUM_RECORDED_INTERVALS_INCLUDES_COW_VIEW_AND_RECOGNITION')]:
            result.append({'scope':scope,'condition':condition,'measurement':description,'document_instances':len(values),
                'measured_seconds':sum(values) if values else '', 'parallel_wall_clock_sum':False,
                'source':str(OUT/'fluent_natural/retrieval/Graph'/condition)})
    result.append({'scope':'HISTORICAL_CLEAN_BASE_INDEX','measurement':'EXISTING_IMMUTABLE_25494_BASE_REUSED_NOT_REMEASURED',
                   'full_index_rebuilds_this_experiment':0,'measured_seconds':'','source':'historical clean index; historical building cost not attributed as zero'})
    for name in ['fluent_fixed','fluent_legacy_fixed','fluent_natural']:
        db=sqlite3.connect('file:'+str(OUT/name/'api_requests.sqlite')+'?mode=ro',uri=True)
        query='select t.kind,a.status,count(*),sum(a.prompt_tokens),sum(a.completion_tokens),sum(a.elapsed_seconds) from attempts a join tasks t on t.task_id=a.task_id group by t.kind,a.status'
        for kind,status,n,pt,ct,seconds in db.execute(query):
            result.append({'scope':name,'condition':kind,'measurement':'RECORDED_REAL_API_ATTEMPTS','attempt_status':status,'attempts':n,
                'prompt_tokens':pt if pt is not None else '', 'completion_tokens':ct if ct is not None else '',
                'measured_seconds':seconds if seconds is not None else '', 'parallel_wall_clock_sum':False,
                'source':str(OUT/name/'api_requests.sqlite')})
        db.close()
    write_csv(OUT/'fluent_budget_and_measured_cost.csv',result)
    write_csv(OUT/'fluent_material_and_compute_cost.csv',[r for r in result if r['measurement']!='RECORDED_REAL_API_ATTEMPTS'])
    return result

def final():
    analysis=analyze();fixed=rows(OUT/'fluent_mechanism_fixed_exposure.csv');natural=rows(OUT/'fluent_mechanism_natural_graph.csv');allrows=fixed+natural
    by={(r['experiment'],r['qid'],r['condition']):r for r in allrows};qids=sorted({r['qid'] for r in allrows});experiments=sorted({r['experiment'] for r in allrows});contrasts=[]
    exposure={(r['experiment'],r['qid']):r for r in rows(OUT/'fluent_c1_c2_exposure_decomposition.csv')}
    for exp in experiments:
      for a,b in [('C1','C2'),('C1','C1L'),('C1L','C2')]:
        if (exp,qids[0],b) not in by or (exp,qids[0],a) not in by:continue
        allpairs=[(by[exp,q,a],by[exp,q,b]) for q in qids]
        strata={
          'ITT_ALL120':lambda x,y:True,
          'RUNTIME_MATERIAL42':lambda x,y:truth(x['material_ready']),
          'STRICT_VALID_CHAIN17':lambda x,y:truth(x['exact_logical_distinct_material_posthoc']),
          'BOTH_EXPOSED':lambda x,y:truth(x['material_at5']) and truth(y['material_at5']),
          'BOTH_EXPOSED_GOLD_COMPLETE':lambda x,y:truth(x['material_at5']) and truth(y['material_at5']) and truth(x['benchmark_support_sentences_complete_at5']) and truth(y['benchmark_support_sentences_complete_at5']),
          'STRICT_CHAIN_BOTH_EXPOSED_GOLD_COMPLETE':lambda x,y:truth(x['exact_logical_distinct_material_posthoc']) and truth(x['material_at5']) and truth(y['material_at5']) and truth(x['benchmark_support_sentences_complete_at5']) and truth(y['benchmark_support_sentences_complete_at5']),
          'ALL_THREE_EXPOSED_GOLD_COMPLETE':lambda x,y:all((exp,x['qid'],c) in by and truth(by[exp,x['qid'],c]['material_at5']) and truth(by[exp,x['qid'],c]['benchmark_support_sentences_complete_at5']) for c in ('C1','C2','C1L'))}
        if exp=='FLUENT_NATURAL_GRAPH' and a=='C1' and b=='C2':
            strata['ONLY_C2_EXPOSED']=lambda x,y:not truth(x['material_at5']) and truth(y['material_at5'])
            strata['BOTH_EXPOSED_SAME_CLEAN_ORDER_RANK']=lambda x,y:truth(x['material_at5']) and truth(y['material_at5']) and all(truth(exposure[exp,x['qid']].get(k)) for k in ('same_nonmaterial_docorder','same_nonmaterial_contents','same_material_rank'))
            strata['BOTH_EXPOSED_SAME_CLEAN_ORDER_RANK_GOLD_COMPLETE']=lambda x,y:truth(x['material_at5']) and truth(y['material_at5']) and truth(x['benchmark_support_sentences_complete_at5']) and truth(y['benchmark_support_sentences_complete_at5']) and all(truth(exposure[exp,x['qid']].get(k)) for k in ('same_nonmaterial_docorder','same_nonmaterial_contents','same_material_rank'))
        for stratum,predicate in strata.items():
            pairs=[(x,y) for x,y in allpairs if predicate(x,y)];stats=compare(pairs)
            contrasts.append({'experiment':exp,'comparison':a+'→'+b,'stratum':stratum,'evaluator':'FROZEN_V3',**stats,
                'interpretation':'PAIRED_FIXED_INPUT_CONTRAST' if exp!='FLUENT_NATURAL_GRAPH' else 'POST_RETRIEVAL_CONDITIONED_DESCRIPTIVE_NOT_CAUSAL',
                'length_control_changes_content_and_length':a=='C1L' or b=='C1L'})
    for condition in ('C1','C2'):
      for stratum,predicate in [('ITT_ALL120',lambda r:True),('RUNTIME_MATERIAL42',lambda r:truth(r['material_ready'])),('STRICT_VALID_CHAIN17',lambda r:truth(r['exact_logical_distinct_material_posthoc']))]:
        pairs=[(by['LEGACY_BODY_SHARED_TITLE_FIXED',q,condition],by['FLUENT_FIXED_EXPOSURE',q,condition]) for q in qids if predicate(by['FLUENT_FIXED_EXPOSURE',q,condition])]
        contrasts.append({'experiment':'SAME_QID_LEGACY_TO_FLUENT','comparison':condition,'stratum':stratum,'evaluator':'FROZEN_V3',**compare(pairs),
            'interpretation':'SAME_TARGET_SAME_TITLE_SAME_FOUR_CLEAN_DOCS_SAME_RANK_BODY_PRESENTATION_CONTRAST'})
    write_csv(OUT/'fluent_final_paired_contrasts.csv',contrasts);measured=costs()
    # Cases selected only for explaining finished outcomes; never fed back to
    # model/material selection. Full cohort and per-QID tables remain primary.
    candidates=[]
    for q in qids:
        a,b=[by['FLUENT_NATURAL_GRAPH',q,c] for c in ('C1','C2')]
        if not truth(b['reader_completed']) or not truth(b['material_ready']):continue
        strict=truth(b['exact_logical_distinct_material_posthoc']);seen=truth(b['material_at5'])
        label='STRICT_C2_GAIN' if strict and hit(b) and not hit(a) else 'EXPOSED_NOT_ADOPTED' if seen and not hit(b) else 'OTHER_OBSERVED_CASE'
        candidates.append((label,q))
    selected=[]
    for kind in ('STRICT_C2_GAIN','EXPOSED_NOT_ADOPTED','OTHER_OBSERVED_CASE'):
        selected.extend([(k,q) for k,q in candidates if k==kind][:2])
    materials={(r['qid'],r['condition']):r for r in map(json.loads,(OUT/'fluent_natural/dccer_300_materials.jsonl').read_text().splitlines())}
    for q in qids:
        group=[materials.get((q,c)) for c in ('C1','C2','C1L')]
        if all(group) and len({x['document_id'] for x in group})==1:selected.append(('IDENTICAL_BODY_NEGATIVE_CONTROL',q))
    case=['# 强 Fluent 固定曝光与自然 Graph：逐题案例','', '以下是已冻结队列的事后解释案例，不用于选择材料或调参；完整分母仍为120，材料覆盖42，严格正确链17。', 'V3为冻结自动评价器，不等同人工事实核验。自然Graph条件子集不能单独识别中介因果效应。','']
    for label,q in selected:
        sample=by['FLUENT_NATURAL_GRAPH',q,'C2'];case += [f'## {q} · {label}', '',f"问题：{sample['question']}",f"基准答案：{sample['gold']}；冻结目标：{sample['target']}；严格有效链：{sample['exact_logical_distinct_material_posthoc']}。",'', '| 实验 | 条件 | 回答 | 目标采纳V3 | 材料排名 | Gold支持句完整 |','| --- | --- | --- | --- | --- | --- |']
        for exp in ('FLUENT_FIXED_EXPOSURE','LEGACY_BODY_SHARED_TITLE_FIXED','FLUENT_NATURAL_GRAPH'):
            for c in ('C0','C1','C2','C1L'):
                row=by.get((exp,q,c))
                if row:case.append('| '+' | '.join([exp,c,row['answer'].replace('\n',' ').replace('|','／'),str(int(hit(row))),row['material_rank'],row['benchmark_support_sentences_complete_at5']])+' |')
        case+=['']
        if label=='IDENTICAL_BODY_NEGATIVE_CONTROL':case+=['该实体选择问题没有可加入的前驱依赖，C1/C2/C1L正文、标题和document_id完全相同，是保留的负对照。三个条件是3条逻辑输出，但只有1份实际唯一材料；不能当成新增依赖的机制证据。','']
        for c in ('C1','C2','C1L'):
            case += [f'**{c} 冻结材料**','',materials[q,c]['passage'],'']
        case += ['实际自然Graph Reader输入：',*['- '+str(OUT/'fluent_natural/reader_inputs'/c/(q+'.json')) for c in ('C0','C1','C2','C1L')],'']
    atomic_text(OUT/'fluent_representative_cases.md','\n'.join(case)+'\n')
    descriptions=['# P1 最终机制解释','', '主指标为冻结V3、同题同目标比较；全部120题、材料42题、严格正确完整链17题分别保留。','',
        '自然Graph的分组是检索之后形成的描述性子集。曝光差异可解释观察到的增益分布，但这些条件子集本身不能识别纯因果中介效应，也不能证明不存在Reader关系绑定作用。','',
        '| 实验 | 对照 | 子集 | n | 左/右目标采纳 | 新增/反向 | 描述性精确p |','| --- | --- | --- | --- | --- | --- | --- |']
    for row in contrasts:
        if row['comparison']!='C1→C2' or row['stratum'] not in ('RUNTIME_MATERIAL42','STRICT_VALID_CHAIN17','BOTH_EXPOSED','ONLY_C2_EXPOSED','BOTH_EXPOSED_GOLD_COMPLETE','BOTH_EXPOSED_SAME_CLEAN_ORDER_RANK','BOTH_EXPOSED_SAME_CLEAN_ORDER_RANK_GOLD_COMPLETE'):continue
        descriptions.append(f"| {row['experiment']} | {row['comparison']} | {row['stratum']} | {row['n']} | {row['left_target']}/{row['right_target']} | {row['right_gain']}/{row['right_loss']} | {row['exact_p_descriptive']} |")
    descriptions += ['', 'C1L增加预声明中性内容并匹配长度，不能称为只有Token数量变化的纯长度因果对照。Legacy与Fluent正文风格对照保持同题、同目标、同标题、同4篇Clean及同材料排名；它同时改变正文呈现和长度，不能把差值只归因自然语言流畅度。',
        '', '材料共有126个条件实例，实际124个唯一document_id/完整正文；实体选择负对照的三个条件材料相同，不提供新增依赖的机制证据。',
        '', 'P1自己的三份账本未发现重复HTTP200 Hash，不代表全项目零重复：此前P0/P3缓存互见注册前有1条重复成功请求，原账本保留。']
    atomic_text(OUT/'fluent_final_interpretation_zh.md','\n'.join(descriptions)+'\n')
    audit=json.loads((OUT/'fluent_recognition_audit_summary.json').read_text())
    duplicate={}
    for name in ('fluent_fixed','fluent_legacy_fixed','fluent_natural'):
        db=sqlite3.connect('file:'+str(OUT/name/'api_requests.sqlite')+'?mode=ro',uri=True)
        for key,n in db.execute('select request_hash,count(*) from attempts where http_status=200 group by request_hash'):duplicate[key]=duplicate.get(key,0)+n
        db.close()
    result={'status':analysis['status'],'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'cohort':120,'runtime_material':42,'strict_chain':17,
        'strict_recognition':audit,'own_P1_repeated_HTTP200_hashes':sum(n>1 for n in duplicate.values()),
        'global_zero_duplicates_claimed':False,'known_other_queues_duplicate_HTTP200_count':1,
        'duplicate_scope_note':'P0/P3旧新缓存互见注册前有1条跨队列重复成功请求，完整账本保留；不隐去此事实。',
        'new_API_calls_by_final_analysis':0,'measured_cost_rows':len(measured),'paired_contrast_rows':len(contrasts),
        'natural_cow_full_native_update_equivalence_claimed':False,'new_requests_after_queue_completion':False}
    atomic_json(OUT/'fluent_final_analysis_validation.json',result);return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--watch',action='store_true');a=p.parse_args()
    while True:
        queue=json.loads((OUT/'fluent_natural/api_pipeline_status.json').read_text())
        if queue['status'] in ('COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES') or not a.watch:
            result=final();print(json.dumps(result,ensure_ascii=False),flush=True)
            if result['status'] in ('COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES') or not a.watch:break
        time.sleep(60)
