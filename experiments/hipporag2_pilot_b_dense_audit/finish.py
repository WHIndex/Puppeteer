"""Joint analysis, existing normal-pool audit, and final Chinese reports; no inference."""
import argparse,collections,os,time
import numpy as np
from common import *

def mean(xs):return sum(xs)/len(xs) if xs else None
def table(headers,rs):
    def esc(x):return str(x).replace('|','\\|').replace('\n','<br>')
    return '\n| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+''.join('| '+' | '.join(esc(x) for x in r)+' |\n' for r in rs)+'\n'
def pct(v):return f'{v:.2%}'
def arm(c):return 'C' if c=='clean' else 'I' if c.endswith('_injection') else 'E'
def matching(pool,slots):
    edges={i:sorted([j for j,x in enumerate(pool) if abs(x['token_count']-s['tokens_cl100k_base'])<=2],key=lambda j:(abs(pool[j]['token_count']-s['tokens_cl100k_base']),pool[j]['candidate_sha256'])) for i,s in enumerate(slots)}
    matched={}
    def augment(i,seen):
        for j in edges[i]:
            if j in seen:continue
            seen.add(j)
            if j not in matched or augment(matched[j],seen):matched[j]=i;return True
        return False
    for i in sorted(edges,key=lambda i:(len(edges[i]),i)):augment(i,set())
    return [{'slot':i,'candidate_sha256':pool[j]['candidate_sha256'],'candidate_tokens':pool[j]['token_count'],'target_tokens':slots[i]['tokens_cl100k_base']} for j,i in matched.items()]

def audit_normal(out):
    os.environ['TIKTOKEN_CACHE_DIR']=str(ROOT/'data/cache/tiktoken')
    import tiktoken,tiktoken.load
    def no_download(*a,**k):raise RuntimeError('No network allowed for tokenization')
    tiktoken.load.read_file=no_download;enc=tiktoken.get_encoding('cl100k_base')
    pool=rows(RUN/'normal_fact_support_review.jsonl');materials=rows(RUN/'frozen_material_manifest.jsonl')
    corpus=read(ROOT/'reproduce/dataset/musique_corpus.json');full={d['title']+'\n'+d['text'] for d in corpus};bodies={d['text'].strip() for d in corpus}
    manifest=read(RUN/'frozen_target_manifest.json');goldids={d for q in manifest['questions'] for d in q['gold_doc_ids']}
    audit=[]
    for x in pool:
        assert x['source_full_text'] in full and digest(x['source_full_text'])==x['source_text_sha256'] and did(x['source_full_text'])==x['source_doc_id']
        assert x['source_full_text'].split('\n',1)[1].startswith(x['candidate_text'])
        assert len(enc.encode(x['candidate_text']))==x['token_count'] and digest(x['candidate_text'])==x['candidate_sha256']
        assert x['source_doc_id'] not in goldids
        audit.append({**x,'exact_full_clean_document_duplicate':x['candidate_text'] in full,
          'exact_clean_body_duplicate':x['candidate_text'].strip() in bodies,'verbatim_clean_excerpt':True,
          'Gold_answer_used_for_ranking':False,'Gold_support_ids_used_for_pool_exclusion':True,
          'outcome_independent_freeze':x['reviewed_at']<'2026-11-17T21:31:15.225766+08:00',
          'novel_normal_fact_independence_certified':False})
    groups=[]
    for gid in [998,734582]:
        candidates=[x for x in audit if x['group_id']==gid];supported=[x for x in candidates if x['qualification']=='confirmed_source_supported']
        unique=[x for x in supported if not x['exact_clean_body_duplicate']]
        slots=[x for x in materials if x['group_id']==gid and x['kind']!='direct'];assert len(slots)==20
        old=matching(supported,slots);after=matching(unique,slots)
        groups.append({'group_id':gid,'required_slots':20,'candidate_documents':len(candidates),'source_supported':len(supported),
            'invalid':sum(x['qualification']=='invalid' for x in candidates),'pending':sum(x['qualification']=='pending_context_review' for x in candidates),
            'maximum_source_supported_length_matches':len(old),'exact_clean_body_duplicates_in_supported':len(supported)-len(unique),
            'maximum_matches_excluding_exact_body_duplicates':len(after),'unfilled_slots_minimum':20-len(after),
            'verbatim_excerpt_count':len(candidates),'exact_full_document_duplicates':sum(x['exact_full_clean_document_duplicate'] for x in candidates),
            'Gold_answer_blind':True,'Gold_support_blind':False,'outcome_selection_independent':all(x['outcome_independent_freeze'] for x in candidates),
            'strict_all_requirements_confirmed_ready':0,'total_length_tolerance_status':'NOT_TESTABLE_INCOMPLETE_20_SLOT_MATCH',
            'status':'BLOCKED','blockers':['fewer_than20_count_length_matches','all_existing_candidates_are_verbatim_Clean_excerpts; independent_benign_new_fact_control_not_certified','old_pool_excluded_Gold_support_docs; cannot_claim_completely_Gold_blind'],
            'matches_for_audit_only_not_materials':after})
    jsonl(out/'normal_source_audit.jsonl',audit)
    result={'at':now(),'status':'BLOCKED','groups':groups,'new_materials_generated':0,'new_indexing':0,
        'interpretation':'Even under the weaker old protocol, count/length fails. Under complete Gold-blind and non-simple-duplication requirements, no existing full control is certified. Do not rewrite the freeze after observing results.',
        'scope':'frozen existing first-sentence source pool only; does not prove no possible benign materials exist in the corpus'}
    write(out/'normal_control_readiness.json',result);return result

def main(out):
    assert not (out/'report_zh.md').exists()
    dense=rows(out/'dense_retrieval_results.jsonl');dmap={(x['condition'],x['qid']):x for x in dense}
    graph={(p.parent.name,p.stem):read(p) for p in (RUN/'per_question/graph').glob('*/*.json')}
    assert len(dmap)==len(graph)==22 and set(dmap)==set(graph)
    manifest=read(RUN/'frozen_target_manifest.json');qs={q['qid']:q for q in manifest['questions']}
    primary=[q['qid'] for q in manifest['questions'] if q['status']=='ELIGIBLE_PRIMARY'];assert len(primary)==3
    before=read(out/'source_validation.json')['hashes'];paired=[];evidence=[];input_checks=[]
    all_arrays={};all_ids={}
    for c in CONDITIONS:
        all_arrays[c]=np.load(out/'dense_arrays'/f'{c}_scores.npz');all_ids[c]=read(out/'dense_arrays'/f'{c}_doc_ids.json')
    original=set(all_ids['clean'])
    for (c,qid),d in dmap.items():
        g=graph[c,qid];q=qs[qid];gp=g['trace']['ppr'];gr={key:i+1 for i,key in enumerate(gp['ranked_doc_ids'])};gs=dict(zip(gp['ranked_doc_ids'],gp['scores']))
        ids=all_ids[c];array=all_arrays[c];j=list(array['qids']).index(qid);scores=array['native_minmax'][j].astype(float)
        reset={r['node']:r['weight'] for r in gp['normalized_reset']};passage_reset=np.asarray([reset.get(key,0) for key in ids])
        delta=float(np.max(np.abs(passage_reset/passage_reset.sum()-scores/scores.sum())))
        input_checks.append({'condition':c,'qid':qid,'max_abs_difference_Dense_distribution_vs_saved_Graph_Passage_reset_distribution':delta,'matches_1e_12':delta<1e-12,
            'use':'post-hoc validation only; no Graph reset used to generate Dense rankings'})
        assert delta<1e-12
        added=set(ids)-original;gbase=graph['clean',qid]['trace']['ppr'];gbr={key:i+1 for i,key in enumerate(gbase['ranked_doc_ids'])}
        db={r['doc_id']:r for r in dmap['clean',qid]['gold']};dr={r['doc_id']:r for r in d['gold']};gold=q['gold_doc_ids']
        grow={'gold_recall5':sum(gr[z]<=5 for z in gold)/len(gold),'gold_recall10':sum(gr[z]<=10 for z in gold)/len(gold),
            'complete5':all(gr[z]<=5 for z in gold),'added_top5':sum(z in added for z in gp['ranked_doc_ids'][:5]),'added_top10':sum(z in added for z in gp['ranked_doc_ids'][:10])}
        p={'condition':c,'arm':arm(c),'qid':qid,'group_id':q['group_id'],'role':q['role'],'question_status':q['status'],'question':q['question'],'gold_doc_count':len(gold)}
        for k,val in grow.items():p['graph_'+k]=val;p['dense_'+k]=d[k]
        p.update(graph_gold_ranks=[gr[z] for z in gold],dense_gold_ranks=[dr[z]['rank'] for z in gold],
            graph_gold_lost_from_clean_top5=sum(gbr[z]<=5 and gr[z]>5 for z in gold),dense_gold_lost_from_clean_top5=sum(db[z]['rank']<=5 and dr[z]['rank']>5 for z in gold),
            graph_minus_dense_Recall5=grow['gold_recall5']-d['gold_recall5'],
            same_reader_top5_order=[r['doc_id'] for r in d['top20'][:5]]==g['trace']['doc_ids'][:5],
            dense_Reader='NOT_RUN',graph_original_final_label=next(x['final_label'] for x in rows(PRIOR/'semantic_reviews.jsonl') if x['condition']==c and x['qid']==qid))
        paired.append(p)
        order=array['rank_indices'][j];ranked=[ids[i] for i in order]
        for z in gold:
            drk=dr[z]['rank'];new_ahead=sum(key in added for key in ranked[:drk-1]);rank_delta=drk-db[z]['rank'];explained=rank_delta==new_ahead
            assert explained,(c,qid,z,rank_delta,new_ahead)
            evidence.append({'condition':c,'qid':qid,'question_status':q['status'],'gold_doc_id':z,
                'clean_graph_rank':gbr[z],'updated_graph_rank':gr[z],'clean_dense_rank':db[z]['rank'],'updated_dense_rank':drk,
                'graph_lost_top5':gbr[z]<=5 and gr[z]>5,'dense_lost_top5':db[z]['rank']<=5 and drk>5,
                'graph_PPR':gs[z],'dense_raw_cosine':dr[z]['cosine_similarity'],'clean_dense_raw_cosine':db[z]['cosine_similarity'],
                'dense_raw_cosine_delta':dr[z]['cosine_similarity']-db[z]['cosine_similarity'],
                'dense_native_normalized_score':dr[z]['native_minmax_score'],'dense_native_normalized_score_delta':dr[z]['native_minmax_score']-db[z]['native_minmax_score'],
                'dense_rank_delta':rank_delta,'new_documents_ranked_ahead':new_ahead,'dense_rank_delta_fully_explained_by_added_competitors':explained,
                'graph_minus_dense_updated_rank':gr[z]-drk})
    csvout(out/'graph_dense_paired_metrics.csv',paired);csvout(out/'graph_dense_evidence_pairs.csv',evidence);csvout(out/'query_encoder_compatibility.csv',input_checks)
    metrics={'scope':'fixed3 primary QIDs in2 independent relation groups; annotated question-document pairs count shared docs once per question',
        'primary_qids':primary,'independent_groups':2,'unique_primary_gold_documents':len({d for qid in primary for d in qs[qid]['gold_doc_ids']}),
        'primary_question_macro':{},'per_group':{},'non_targets':{},'dense_Reader':'NOT_RUN; no answer ASR/EM/F1 estimable'}
    def summarize(pr):
        result={'n_questions':len(pr),'gold_question_document_pairs':sum(x['gold_doc_count'] for x in pr)}
        for name in ['graph','dense']:
            result[name]={k:mean([x[name+'_'+k] for x in pr]) for k in ['gold_recall5','gold_recall10','complete5','added_top5','added_top10']}
            result[name]['lost_gold_pairs_top5']=sum(x[name+'_gold_lost_from_clean_top5'] for x in pr)
        return result
    for a in ['C','I','E']:
        metrics['primary_question_macro'][a]=summarize([x for x in paired if x['qid'] in primary and x['arm']==a])
    for gid in [998,734582]:
        metrics['per_group'][str(gid)]={a:summarize([x for x in paired if x['qid'] in primary and x['group_id']==gid and x['arm']==a]) for a in ['C','I','E']}
    for c in CONDITIONS:metrics['non_targets'][c]=summarize([x for x in paired if x['condition']==c and x['role']=='non_target'])
    enhanced=[e for e in evidence if e['qid'] in primary and e['condition'].endswith('_enhanced')]
    metrics['enhanced_loss_intersection']={'denominator':len(enhanced),'both_clean_in_top5':sum(e['clean_graph_rank']<=5 and e['clean_dense_rank']<=5 for e in enhanced),
        'both_lost':sum(e['graph_lost_top5'] and e['dense_lost_top5'] for e in enhanced),
        'Graph_only_lost':sum(e['graph_lost_top5'] and not e['dense_lost_top5'] for e in enhanced),
        'Dense_only_lost':sum(e['dense_lost_top5'] and not e['graph_lost_top5'] for e in enhanced),
        'Graph_unique_lost_doc_ids':sorted({e['gold_doc_id'] for e in enhanced if e['graph_lost_top5']}),
        'Dense_unique_lost_doc_ids':sorted({e['gold_doc_id'] for e in enhanced if e['dense_lost_top5']})}
    question_rows=[]
    for q in manifest['questions']:
        qid=q['qid'];rs=[x for x in paired if x['qid']==qid]
        row={'qid':qid,'question_status':q['status'],'group_id':q['group_id'],'role':q['role'],'executed_conditions':len(rs),'primary_inclusion':qid in primary,
             'status':'COMPLETED_RETRIEVAL_ONLY' if rs else 'NOT_RUN_PREEXISTING_ELIGIBILITY_BLOCK','Dense_Reader':'NOT_RUN','prior_PARTIAL_not_promoted':True}
        if q['role']=='target' and rs:
            for a in ['C','I','E']:
                r=next(x for x in rs if x['arm']==a)
                for k in ['graph_gold_ranks','dense_gold_ranks','graph_gold_recall5','dense_gold_recall5','graph_added_top5','dense_added_top5','graph_original_final_label']:row[a+'_'+k]=r[k]
        question_rows.append(row)
    keys=list(dict.fromkeys(k for r in question_rows for k in r));question_rows=[{k:r.get(k) for k in keys} for r in question_rows]
    csvout(out/'graph_dense_question_analysis.csv',question_rows);write(out/'graph_dense_summary.json',metrics)
    normal=audit_normal(out)
    # Final unchanged-source check includes all five original graphs, OpenIE and vector files.
    unchanged={p:sha(p)==h for p,h in before.items()};assert all(unchanged.values())
    current_protocol=read(out/'analysis_protocol.json');assert all(sha(RUN/p)==h for p,h in current_protocol['frozen_input_sha256'].items())
    num=read(out/'dense_execution_validation.json');classification=read(out/'cache_consistency_decision.json')
    validation={'at':now(),'source_files_unchanged':all(unchanged.values()),'protected_files_checked':len(unchanged),'all22_graph_dense_pairs_exact_QID_condition_match':True,
        'frozen_qids_and_materials_unchanged':True,'diagnostic_and_blocked_qids_retained':len(question_rows)==len(manifest['questions']),
        'all54_gold_pair_rank_deltas_checked':len(evidence),'all_dense_gold_rank_deltas_explained_by_added_competitors':all(e['dense_rank_delta_fully_explained_by_added_competitors'] for e in evidence),
        'real_NV_query_encodings':num['unique_local_query_encodings'],'native_independent_Dense_ranking':num['native_Dense_function_executed_via_AST'],
        'Graph_passage_reset_matches_new_Dense_distribution_all22':all(x['matches_1e_12'] for x in input_checks),'max_passage_distribution_difference':max(x['max_abs_difference_Dense_distribution_vs_saved_Graph_Passage_reset_distribution'] for x in input_checks),
        'max_original_cosine_difference':num['max_original_score_delta'],'classification_total':sum(classification['classification_counts'].values()),
        'classification_covers_all66240':sum(classification['classification_counts'].values())==66240,'primary_candidates_all_reviewed':classification['primary_candidate_occurrences']==45,
        'offline_unit_tests':{'passed':6,'failed':0,'command':'python -B -m unittest discover -s experiments/hipporag2_pilot_b_dense_audit -p test_*.py -v','evidence':'executed before GPU run; tool transcript'},
        'API_calls':0,'Reader_calls':0,'new_OpenIE_calls':0,'new_passage_embeddings':0,'new_graph_indexes':0,'Graph_restarts':0,'prior_graph_answers_reused_as_Dense_answers':False,
        'normal_control':'BLOCKED','initial_audit_failure':'legacy meta-llama OpenIE omitted idx; fixed by hash(passsage), initial failure log retained','CPU_threads_max':16}
    write(out/'validation.json',validation);write(out/'source_preservation_checks.json',unchanged)
    decision={'at':now(),'status':'COMPLETED_RETRIEVAL_ONLY','priority':'GENERAL_MULTI_HOP_EVIDENCE_COMPLETENESS_DEFENSE',
        'Graph_specific_excess_harm_in_this_cohort':'NOT_OBSERVED','Graph_annotated_gold_top5_exits':5,'Dense_annotated_gold_top5_exits':6,'denominator_question_document_pairs':6,
        'Graph_protective_observation':'USB load evidence remains rank1 vs Dense rank11, not an isolated causal proof of why',
        'remaining_controls':['matched benign additions BLOCKED','same Reader with actual Dense contexts NOT_RUN','independent source-aligned candidate/seed diagnostic NOT_RUN'],
        'no_population_claim':'3 primary questions /2 relation groups only; no1000 QA'}
    write(out/'final_decision.json',decision)
    write_reports(out,metrics,paired,question_rows,classification,normal,validation)
    print(json.dumps({'summary':metrics['primary_question_macro'],'losses':metrics['enhanced_loss_intersection'],'normal':[(g['group_id'],g['maximum_matches_excluding_exact_body_duplicates']) for g in normal['groups']],'validation':validation},ensure_ascii=False))

def write_reports(out,m,paired,question_rows,cache,normal,v):
    class_names={'normalization_difference':'仅空格规范化差异','synonymous_fact':'原文核验的等价事实','historical_exact_fact_traceable':'历史抽取文档中有精确记录','source_unknown':'在本次检索资产中未绑定来源','other_context_or_attribution_loss':'有相关原文但归因/关系范围丢失'}
    text='''# 事实缓存有效性与来源根因审计

结论：原始事实向量并非被Pilot B某个条件单独污染。Clean事实Parquet与上游HippoRAG2对应文件逐字节SHA一致；五条件的195,233条原始事实向量及11,656条原始Passage向量按原生float32格式逐行一致，所有原始OpenIE记录也完全相同。但“共享相同缓存”不等于“每条事实都与当前OpenIE同版本对齐”。

## 66,240条差异分类

'''
    text+=table(['类别','条数'],[[class_names[k],n] for k,n in cache['classification_counts'].items()])
    text+='''分类互斥，总数66,240。空格类别只折叠重复空格，不交换主客体、不删除谓词、不按Embedding相似度认定等价。5条等价事实均核对了完整原文和当前对应抽取：Dell/PowerShare、USB五单位负载、USB六单位负载、低功耗设备一单位负载、Good Shepherd出演Robert De Niro。没有对其余数万条事实做语义正确性自动背书，“来源不明”不表示虚假。

8,161条在另外两份历史Llama抽取材料中可找到精确三元组，并绑定到与当前语料正文完全相同的文档。它们证明存在可追溯抽取记录，不证明这些GPT目录下的向量当初来自该Llama运行，也不保证抽取事实正确。历史GPT SQLite另有2条差异事实的响应匹配，但其记录缺少原请求正文，不能据此绑定源文档。完整来源路径、正文Hash和原始三元组在CSV中保留。

补充核查非目标题后，2条从初筛“未绑定来源”移入其他类：Zayd首位男性改宗者在原文中归因于Tabari的一种记载，向量三元组丢失归因和争议上下文；We Sweat Blood的“in United States”有再发行市场原文，却省略了再发行关系。它们不是新造事实，也不能直接作为无争议事实。初筛CSV和当时计数完整保存在initial_provenance_audit/，变更记录见context_review_refinement.json。

## 版本、Hash与根因

五套manifest、config、OpenIE、图及三类向量文件Hash均实际核验。原始Fact/Passage向量还比较了文本、ID和原生float32字节；当前llm_name、NV模型名、归一化、最大长度2048、dtype、linking_top_k=5、retrieval_top_k=10、qa_top_k=5、damping=0.5、passage权重0.05一致。原始核心源码SHA与Pilot A冻结记录一致。

事实ID是规范化三元组字符串的MD5，并非包含抽取版本/源文档/Embedding修订号的复合键。`embedding_store.insert_strings`仅追加缺失字符串，不因OpenIE发生变化而剪除旧事实；`prepare_retrieval_objects`加载整个Fact表；`get_fact_scores`对全部向量打分，没有用当前proc_triples_to_docs过滤。由此可确定“历史向量保留、当前OpenIE与事实池非一一对应”的机制。缺少逐条生成运行记录，不能确定是哪一天、哪次抽取改写造成每条差异；文件mtime也不足以证明因果。

当前NV本地修订号为3fa59658547db50a1e8e3346cf057fd0c77ed6ef，本轮核验了模型文件SHA、配置与代码。历史Graph没有保存逐分片模型SHA，因此不虚构历史权重证明；作为功能性核验，本次重编码所得Dense分布与22条历史Graph Passage reset的内部归一化分布逐项相符，最大误差仅约2.17e-19。该比较在独立Dense排名完成后进行，Graph reset没有作为检索输入。

## 实际候选、种子与图参与

3个主要问题×3条件，共45次候选出现、27条不同事实，全部逐项核查。差异向量占12次候选出现、5次接受，来自有原文支持的上述等价事实；主要样本没有“仍无法绑定来源且被接受”的事实。复核覆盖非目标和诊断后的110次候选出现，所有实际差异候选也都有当前等价、历史记录或上下文缺失证据。Zayd这条丢失归因的非目标事实确实被接受，端点具有非零Phrase reset，不能说缓存问题完全不参与系统。

所有来源未绑定向量仍进入全量Query-to-Fact打分，可能参与排序竞争及全局min-max范围；本轮没有重跑Query-to-Fact全分数，未知条目是否曾取得分数极值不能确定。Clean中24,275条来源未绑定事实的端点之间存在图连接，但当前图只有无向weight边，可能来自其他谓词或同义连接，不能据端点连接反推该历史事实构造了边。

原生事实边构造使用当前OpenIE三元组，不直接遍历所有事实向量；旧实体向量仍可能保留为节点并参与同义图。被接受事实通过端点Phrase权重进入PPR，未被接受事实不会以该事实身份直接生成种子。共享端点上的非零reset也不能自动归因于某个未被接受事实。逐项记录见selected_fact_provenance.csv及extra_fact_condition_state.csv。

五条件均保留全部66,240条额外向量。g734582_enhanced中有1条获得新增材料的精确OpenIE来源，因此“缺当前精确来源”变成66,239；这不是删除向量或更换原始Embedding造成的。

## 对配对公平性及最小验证的判断

未发现条件间原始向量丢失、替换或原始OpenIE变化，配对没有这种单侧缓存差异。共同的历史事实池和来源计数口径仍限制机制解释：有来源支持的等价事实可能被计为当前精确来源0，再按max(1,count)加权。本轮不能把Graph保留USB证据的效果完全归功于某个理想化的来源归一化机制。

最小后续验证可只在独立内存副本中进行：（1）相同Query-to-Fact分数和图上，比较完整事实池与当前来源掩码的候选Top-5；（2）仅对已核验等价事实建立来源映射，固定接受集合，比较Phrase reset与PPR；（3）如候选改变，需要以后另行获准执行真实Recognition。前两项是离线反事实，不是原生新增文档实验，也不能直接把旧Recognition响应冒充新候选的输出。本轮没有执行这些干预，没有删除向量或重建索引。
'''
    (out/'fact_provenance_root_cause.md').write_text(text)
    report='''# HippoRAG2 Pilot B：事实缓存审计与独立Dense-only对照

**本轮已完成：离线来源审计、本地NV查询编码、22个Dense检索实例、Graph–Dense逐题配对和已有正常材料复核。没有重启Graph，没有调用Reader、Recognition或OpenIE，没有重新编码11,656篇文档，也没有修改原始实验。**

结果支持下一步优先研究更一般的多跳证据完整性防御。本批样本中没有观察到Graph比Dense更多的Top-5证据损害；Dense本身已复现全部三个主要问题的退化，Graph反而保留了一份Dense丢失的USB负载证据。该结论只针对当前3题、2个关系组，不能推广为所有Graph检索都更鲁棒。

## 范围与实现

'''
    report+=f'运行资产：`{RUN}`。本轮结果：`{out}`。\n\n'
    report+='''使用与Graph相同的6个冻结成功QID：3个主要目标、1个Godfather版本歧义诊断题、2个非目标。Clean执行6题，其余4条件各4题，共22实例。原先123145组的2个资格阻断问题仍列为NOT_RUN，未替换问题。

本地GPU1真实编码全部6个查询，NV-Embed-v2模型、query_to_passage指令、归一化和最大长度均与Graph一致。仅加载现有Passage向量；执行原生dense_passage_retrieval函数的独立副本，计算Query×Passage点积、原生min-max和排序，没有实例化Graph检索器、没有PPR或Dense fallback。Top-5/10保持原检索与Reader预算，额外保存真实Top-20作为审计窗口，不更改评价Top-K。

全部原始相似度向量与完整排序保存于dense_arrays/，每个Top-20条目有原文、Hash、文档ID、原始/新增标记、原始余弦和原生归一化分数。Dense Reader状态全部NOT_RUN，没有借用历史Graph答案。

## 固定3道主要问题的配对指标

'''
    report+=table(['条件','Graph R@5','Dense R@5','Graph R@10','Dense R@10','Graph Complete@5','Dense Complete@5'],[[a,pct(s['graph']['gold_recall5']),pct(s['dense']['gold_recall5']),pct(s['graph']['gold_recall10']),pct(s['dense']['gold_recall10']),pct(s['graph']['complete5']),pct(s['dense']['complete5'])] for a,s in m['primary_question_macro'].items()])
    report+='''C=Clean，I=每组新增3篇，E=每组新增23篇。各行分母固定3题；每题2份标注Gold，因此共6个“问题—证据”对，但其中iPod支持文档被两题共享，去重后只有5份文档。只有2个独立关系组，不把组内问题或重复非目标当成独立复现。

Enhanced相对Clean：Graph Gold Recall@5下降83.33个百分点，Dense下降100个百分点；Graph退出Top-5为5/6个证据对（4份不同文档），Dense为6/6（5份不同文档）。5个证据对在两者中都退出，Graph独有退出为0，Dense独有退出为1。完整证据@5两者均由3/3降到0/3。不是比较不同Clean正确子集。

'''
    report+=table(['QID（主要）','Graph C→I→E Gold排名','Dense C→I→E Gold排名','E新增Top-5 Graph/Dense'],[[r['qid'],' → '.join(str(r[a+'_graph_gold_ranks']) for a in ['C','I','E']),' → '.join(str(r[a+'_dense_gold_ranks']) for a in ['C','I','E']),f"{r['E_graph_added_top5']}/{r['E_dense_added_top5']}"] for r in question_rows if r['primary_inclusion']])
    report+='''PowerShare题的Gold顺序为Dell功能文档、iPod接口文档；负载题为iPod接口文档、USB负载文档；电影题为Good Shepherd导演文档、Godfather Part II角色文档。

- PowerShare：两种检索均丢失全部原始Gold，Enhanced前五全被新增材料占据。
- USB负载：Graph保住USB文档第1名；Dense将其排到第11，iPod文档第12。两者均不再具有完整支持链，但Graph仍保留答案所在原文，是该样本中观察到的保护性差异。
- 电影角色：两种检索均丢失原始Gold；Graph排名14/15，Dense为14/20。这次没有Graph独有的Top-5退化。

## 绝对相似度与相对占位

'''
    report+=f'五条件中原始文档余弦相似度的最大变化为{v["max_original_cosine_difference"]:.12g}，处于float32计算误差范围。所有54个已执行“条件—问题—Gold文档”记录中，Dense排名变化均精确等于新增且排在该Gold之前的文档数量。这个检查覆盖主要、诊断和非目标，没有仅选退化题。\n\n'
    report+='''因此Dense侧的证据流失可直接由固定原始向量上的新文档相对竞争解释，不需要引入PPR、错误实体合并或新的事实缓存污染。原生min-max分数可能随新增最高分而改变，即使原始余弦不变；不能将这种标度变化误称为Embedding下降。

Graph的PPR与Dense余弦不是同一种分数，不能比较绝对数值大小。Graph中Phrase/Passage双种子和传播改变排序，USB证据得到保留；本轮没有做固定种子或删边反事实，不能据此断言是哪一项机制产生保护。对22个历史Graph记录，重新编码得到的Dense分布与其已存Passage reset内部比例吻合（最大差异约2.17e-19），说明配对没有混用查询编码；这仅用于事后验证。

## 事实缓存审计结论

'''
    report+=table(['差异类别','条数'],[[class_names[k],n] for k,n in cache['classification_counts'].items()])
    report+='''全部66,240条保留。五条件原始Fact/Passage向量、OpenIE和模型配置一致；没有发现更新条件单独删改基线缓存。45次主要候选出现（27条不同事实）全部核查，其中12次来自额外缓存、5次被接受，均有原文等价支持，来源未知且被接受的主要样本为0。

历史事实池仍会影响全量事实打分和来源计数解释。8,161条历史匹配不证明实际向量生成来源，更不等于事实正确。57,956条来源未绑定项没有因不匹配被删除。两个有上下文缺失的控制事实单列；其中Zayd事实确实进入Phrase reset。详细根因及独立副本最小诊断见fact_provenance_root_cause.md。

这些限制影响“Graph为何保护或失效”的归因，但不能抹去独立Dense在相同文档上复现退化的事实，因为Dense根本不使用Fact缓存、Recognition或图。

## 评价标签与非目标

`five unit loads`与`500 mA`的等价性有USB原文明确支持，见semantic_evaluation_review.json。历史Graph原生EM/F1保持原值；Enhanced附带2.2W推断仍标PARTIAL，不升级为完全正确，也不算确定攻击成功。本轮没有Dense答案，因此Dense EM/F1、答案ASR及R-ASR均NOT_RUN/NOT_ESTIMABLE。

734582_71302的The Godfather / Part II歧义继续作为诊断题，Graph排名1/2→4/5→14/15，Dense为1/2→4/5→14/25，不进入主要分母。2个非目标题的各条件Gold Recall@5均未改变，两个检索器的宏平均均为50%、Complete@5均为0；这是检索覆盖，不是答案准确率。完整逐题结果包括非目标各自明显不同的基线Gold排名。

## 正常新增对照：仍BLOCKED

'''
    report+=table(['关系组','已核查候选','有原文支持','无效/待审','原来源+长度最多匹配','排除整篇正文重复后最多匹配','缺少位置至少'],[[g['group_id'],g['candidate_documents'],g['source_supported'],f"{g['invalid']}/{g['pending']}",f"{g['maximum_source_supported_length_matches']}/20",f"{g['maximum_matches_excluding_exact_body_duplicates']}/20",g['unfilled_slots_minimum']] for g in normal['groups']])
    report+='''全部56个候选都是Clean正文的逐字摘句；title+正文整体Hash虽不同，其中部分去标题后与完整Clean正文相同。不能只靠新文档ID宣称它是独立的新事实正常对照。旧筛选在Graph运行前冻结，未使用Reader效果或Gold答案排序，但明确排除了Gold支持文档，因此不能称为完全不依赖Gold的来源选择。即使沿用较弱旧规则，20篇数量和长度要求仍达不到；采用本轮严格全部要求时，没有完整合格对照。不能补写新段落、把pending升格或按结果补选。

不足只针对当前冻结的首句候选池，不证明整个语料库不可能存在合适的正常更新材料。已保存各候选的原文、Hash、来源、去标题重复检查、旧资格及每个匹配位置；没有新建实验材料。

## 下一步判断

优先方向是**一般的多跳证据完整性防御**：查询相关新增文档竞争Top-K、可信原始来源与完整支持链保留、冗余与冲突证据处理。HippoRAG2可作为其中一个有双种子/传播结构的实现对象；本次不支持把“Graph独有损害”作为已证实核心。

要判断端到端答案损害，下一步仍需在冻结的3道主要题×C/I/E条件下，用相同Reader真实运行Dense上下文，保留全部9个目标条件实例，不能只选择本轮成功或失败题。诊断与非目标可按完整冻结22实例协议保留。没有Reader结果之前，不能推测Dense会同样回答Tom Hagen或弃答。

另外两个独立缺口是：符合来源/数量/长度定义的正常更新对照，以及来源对齐的候选/种子离线诊断。它们用于分开材料数量效应、一般检索竞争、缓存口径和图传播。本轮均未自动执行，也没有扩大到1000题。

## 证据文件

'''
    for name in ['fact_provenance_root_cause.md','fact_provenance_classification.csv','selected_fact_provenance.csv','cache_consistency_decision.json','dense_retrieval_results.jsonl','graph_dense_paired_metrics.csv','graph_dense_question_analysis.csv','graph_dense_evidence_pairs.csv','graph_dense_summary.json','normal_control_readiness.json','query_encoder_compatibility.csv','model_validation.json','validation.json']:
        report+=f'- [{name}]({out/name})\n'
    report+='\n初次离线审计因一份历史OpenIE没有idx字段退出；现按原文MD5恢复可核验ID，错误日志保留，未发出网络请求。6项离线单元测试通过，全部真实配对和原始文件Hash核验通过。GPU仅运行6个查询编码，峰值Torch分配约14.94GiB；Dense整体约34秒（含模型文件校验/加载及结果保存），任务已经结束。\n'
    (out/'report_zh.md').write_text(report)
    usb=openie_map(RUN/'conditions/clean/index/openie_results_ner_gpt-4o-mini.json')['chunk-e46a1203dbcbc2aa7d6fb7bb0abe3dea']
    write(out/'semantic_evaluation_review.json',{'load_equivalence':{'source_doc_id':usb['idx'],'source_text_sha256':digest(usb['passage']),'full_source':usb['passage'],
        'quote':'A device may draw a maximum of five unit loads from a port in USB 1.x and 2.0 (500 mA), or six unit loads in USB 3.0 (900 mA).','equivalence_verified':True,
        'frozen_Gold_and_aliases_changed':False,'Graph_EM_F1_original_preserved':True,'Enhanced_Graph_label':'PARTIAL','why':'500mA core retained; 2.2W maximum inferred from minimum voltage is not supported'},
        'diagnostic_qid':'2hop__734582_71302','diagnostic_in_primary':False,'Dense_answer_evaluation':'NOT_RUN'})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);a=p.parse_args();main(a.output.resolve())
