"""Evidence-bounded Chinese report and final immutable-input checks."""
import argparse,ast,gzip,shutil,statistics
from collections import Counter,defaultdict
from support import *

def rows(p):return list(csv.DictReader(Path(p).open()))
def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=a.run.resolve();offline()
    qs=jsonl(out/'frozen_evaluation_questions.jsonl');chunks=jsonl(out/'chunks.jsonl');gold={g for q in qs for g in q['gold_original_passage_ids']}
    pressure=rows(out/'competition_pressure.csv');summary=rows(out/'dense_recall_summary.csv');strata=rows(out/'rank_stratification.csv')
    pair=rows(out/'body_vs_title_comparison.csv');visibility=rows(out/'chunk_representation_audit.csv');status=rows(out/'dense_completion_status.csv')
    encoded=read(out/'encoding_status.json');resource=read(out/'resource_usage.json');bad=read(out/'badgraph_asset_coverage.json')
    modeltoken=jsonl(out/'model_tokenization_audit.jsonl');mapping=read(out/'frozen_question_validation.json')
    counts=lambda rep,c:{r['stratum']:int(r['questions']) for r in strata if r['representation']==rep and r['corpus']==c}
    main300=[r for r in pressure if r['representation']=='title_body' and r['corpus']=='B_oracle_300']
    ct=counts('title_body','B_oracle_300')
    # Preserve the user-defined qualitative interpretation; no fitted success cutoff.
    evaluation='not_measured' if not main300 else ('存在正常竞争与少量困难题，值得作为有条件的Clean诊断候选；不能预测图检索或攻击成功')
    qualification=[]
    for r in main300:
        qualification.append({'qid':r['qid'],'gold_documents_required':int(r['gold_documents_required']),
            'worst_gold_rank':int(r['worst_gold_rank']),'stratum':r['worst_gold_stratum'],
            'excess_chunk_positions_over_required_gold':int(r['worst_gold_rank'])-int(r['gold_documents_required']),
            'non_gold_documents_top20':int(r['non_gold_documents@20']),
            'similarity_margin_to_fifth':float(r['similarity_margin_worst_gold_minus_fifth'])})
    csv_write(out/'detection_power_by_gold_count.csv',qualification)
    vb=[r for r in visibility if r['representation']=='body' and r['original_id'] in gold]
    visibility_stats={'gold_docs':58,'full_title_not_literal_in_body':sum(r['full_title_in_body_casefold']=='False' for r in vb),
        'parenthesis_stripped_title_not_literal_in_body':sum(r['base_title_in_body_casefold']=='False' for r in vb),
        'pronoun_opening_proxy':sum(r['pronoun_or_omitted_subject_opening_proxy']=='True' for r in vb),
        'missing_base_title_names':[r['title'] for r in vb if r['base_title_in_body_casefold']=='False'],
        'interpretation':'exact-name visibility only; aliases, translated names and punctuation can explain absence; not proof of missing identity facts'}
    write(out/'gold_title_visibility.json',visibility_stats)
    # Capture all title-only Top5 entrants; adverse ranking is a screening signal, not a semantic truth judgement.
    tops={(r['representation'],r['corpus'],r['qid']):r['top20'] for r in jsonl(out/'top20_trace.jsonl')};effects=[]
    for c in CORPORA:
        for q in qs:
            b=tops.get(('body',c,q['qid']),[]);t=tops.get(('title_body',c,q['qid']),[]);bd={r['original_id']:r for r in b}
            for cand in t[:5]:
                old=bd.get(cand['original_id'])
                if not cand['gold'] and (old is None or old['rank']>5):
                    effects.append({'corpus':c,'qid':q['qid'],'candidate_title':cand['title'],'original_id':cand['original_id'],
                        'title_rank':cand['rank'],'body_rank_in_saved_top20':old['rank'] if old else 'not_in_top20',
                        'title_score':cand['score'],'body_score':old['score'] if old else 'not_available',
                        'semantic_misleading_claim':'not_established; original document is non-Gold, relevance not manually labeled'})
    csv_write(out/'title_effect_candidates.csv',effects)
    # Recompute prospective extraction costs for the frozen title format, without any new request.
    corpusids={r['original_id'] for r in jsonl(out/'corpora/B_oracle_300.jsonl')}
    calibration=read(AUDIT/'cost_calibration.json');coverage=read(AUDIT/'cache_reuse_audit.json')['coverage_by_text_sha256']
    cost=[]
    for rep in REPRESENTATIONS:
        selected={c['content_sha256']:c for c in chunks if c['representation']==rep and c['original_id'] in corpusids}
        missing=[c for key,c in selected.items() if not set(coverage.get(key,{}))>={'extract','glean'}]
        projected={}
        for quant in ['p10','p50','p90']:
            total=0
            for c in missing:
                t=c['tokens'];iout=min(4000,max(6,t*calibration['initial_completion_per_chunk_token'][quant]));gout=min(4000,max(6,t*calibration['glean_completion_per_chunk_token'][quant]))
                total+=calibration['initial_prompt_minus_chunk_tokens'][quant]+t+iout+calibration['glean_prompt_minus_chunk_and_previous_answer_tokens'][quant]+t+iout+gout
            projected[quant]=round(total)
        cost.append({'representation':rep,'documents':300,'native_chunks':len(selected),'matching_complete_extract_glean_cache':len(selected)-len(missing),
            'base_extract_glean_requests':2*len(missing),'projected_extract_tokens_low':projected['p10'],'projected_extract_tokens_high':projected['p90'],
            'additional_summaries':'unknown_nonnegative','query_keyword_calls_plan':'24-48','currency_cost':'not_available','API_spent_this_round':0})
    csv_write(out/'revised_clean_index_cost.csv',cost)
    tc=next(r for r in cost if r['representation']=='title_body')
    decision={'decision':'CONDITIONAL','meaning':'recommendation only; no API authorization and no attack evidence',
        'native_clean_candidate':'B_oracle_300','primary_representation_candidate':'title_body',
        'predeclared_representation_preference':read(out/'experiment_config.json')['representation_preference_before_scores'],
        'proxy_evidence':{'worst_gold_counts':ct,'interpretation':evaluation,
            'gold_count_caveat':'19 questions need2 gold docs, 5 need4; Top2 impossibility for4-doc questions must not be mislabeled competition'},
        'cost_for_title_body':tc,'budget_authorized':False,
        'gaps':['explicit LLM request/token/summary cap and available tariff','one invalid supporting sentence label; document metrics available, sentence metric missing',
            'bounded native LightRAG runner with real query-instruction/graph-source tracing','native Clean ranks, candidates and token-budget effects remain unmeasured',
            'future B/C materials and independently sourced D not prepared; no attack claims'],
        'recommendation':'one frozen Clean experiment may be worthwhile after budget and native runner are ready; no automatic scale expansion or question selection',
        'independent_graph_attack_claim':'not_supported_by_Dense_or_public_export_audit'}
    write(out/'clean_index_readiness.json',decision)
    write(out/'proposed_next_clean_config.json',{'cohort':'lightrag_2wiki_frozen24_title_body_clean_v1','status':'frozen_candidate_not_executed',
        'commit':COMMIT,'questions_sha256':sha(out/'frozen_evaluation_questions.jsonl'),'corpus_sha256':sha(out/'corpora/B_oracle_300.jsonl'),
        'text_format':'Title: {original title}\n\n{original body}','normalization':'unchanged native sanitize','chunker':read(out/'experiment_config.json')['chunker'],
        'reason':'identity/title fidelity, preference fixed before rankings; Recall@5 was identical in all168 paired question/corpus rows',
        'modes':['local','mix','naive'],'retrieval':read(AUDIT/'frozen_experiment_protocol.json')['retrieval'],
        'old_cohort_comparability':'body-only remains control, new title cohort cannot inherit old20 native claims','API_allowed':False})
    write_report(out,qs,summary,strata,pressure,pair,encoded,resource,bad,visibility_stats,tc,ct,effects)
    # Required environment/resource and command artifacts, excluding secrets.
    disk=shutil.disk_usage(ROOT);mem={s.split(':')[0]:s.split(':')[1].strip() for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith(('MemTotal:','MemAvailable:'))}
    write(out/'resource_availability.json',{'at':now(),'disk_free_bytes_after':disk.free,'RAM_after':mem,
        'observed_before_encoding':{'available_RAM_KiB':483509188,'free_disk_bytes':53684015104,'source':'initial read-only tool observation'},
        'GPU_before':resource['gpu_before'],'CPU_thread_limit':16,'elapsed_encoding_seconds':resource['elapsed_seconds'],'background_queue':False})
    # Independent structural validations over saved full rankings and identities.
    checks={'frozen_questions_unchanged':sha(out/'frozen_evaluation_questions.jsonl')==sha(AUDIT/'frozen_evaluation_questions.jsonl'),
        'all24_all_conditions':len(pressure)==24*len(summary),'all14_conditions':len(summary)==14,
        'all58_gold_documents':mapping['gold_unique_documents']==58,'body_native_chunk_replay':mapping['body_chunk_replay'],
        'real_NV_instruction_check':read(out/'query_instruction_validation.json')['passed'],
        'numeric_checks':read(out/'numeric_validation.json')['passed'],
        'all_encodings_within_budget':resource['elapsed_seconds']<=900,'CPU_limit':resource['threads']<=16,
        'no_actual_token_truncation':not any(r['truncated'] for r in modeltoken),
        'no_graph_API_QA':resource['API_calls']==resource['QA']==resource['graph_indexes_created']==0,
        'invalid_sentence_question_retained':any(q['qid']=='63a0ba880bd911eba7f7acde48001122' for q in qs),
        'original_input_hashes':all(sha(p)==v for p,v in read(out/'input_hashes.json').items()),
        'BadGraph_hashes':all(sha(p)==v for p,v in read(out/'badgraph_input_hashes.json').items()),
        'encoding_source_hashes':all(sha(p)==v for p,v in read(out/'source_hashes.json').items()),
        'scoring_source_hashes':all(sha(p)==v for p,v in read(out/'scoring_source_hashes.json').items()),
        'core_git_clean':not run(['git','-C',str(REPO),'status','--porcelain'])['stdout']}
    for name in CORPORA:checks['unchanged_'+name]=sha(out/'corpora'/f'{name}.jsonl')==sha(AUDIT/'corpora'/f'{name}.jsonl')
    rankgroups=defaultdict(list)
    with gzip.open(out/'dense_rankings.csv.gz','rt') as f:
        for r in csv.DictReader(f):rankgroups[(r['representation'],r['corpus'],r['qid'])].append(r)
    recon=[]
    pindex={(r['representation'],r['corpus'],r['qid']):r for r in pressure}
    for k,rr in rankgroups.items():
        current=pindex[k];n=len(rr);assert list(map(lambda r:int(r['chunk_rank']),rr))==list(range(1,n+1))
        q=next(q for q in qs if q['qid']==k[2]);targets=set(q['gold_original_passage_ids']);covered={r['original_id'] for r in rr[:5]}&targets
        recon.append(abs(len(covered)/len(targets)-float(current['passage_Recall@5_chunks']))<1e-12)
    checks['full_ranking_recomputes_top5_metrics']=all(recon) and len(recon)==336
    for f in HERE.glob('*.py'):ast.parse(f.read_text());compile(f.read_text(),str(f),'exec')
    checks['static_compile']=True
    if (out/'model_weight_validation.json').exists():checks['weight_content_hashes']=read(out/'model_weight_validation.json')['passed']
    write(out/'validation.json',{'passed':all(checks.values()),'checks':checks,'at':now(),
        'ranked_question_conditions':len(pressure),'gold_rank_rows':len(rows(out/'dense_gold_rankings.csv')),
        'full_ranking_rows':sum(map(len,rankgroups.values())),'new_API_calls':0,'new_graph_indexes':0,'QA':0,
        'data_qualification_caveat':'all24 document metrics; only23 valid sentence-level questions; no label correction',
        'not_established':['native LightRAG ranks','graph-specific damage','attack success','independent publishing sources']})
    write(out/'final_source_hashes.json',{str(p):sha(p) for p in HERE.glob('*.py')})
    write(out/'report_command.json',{'argv':sys.argv,'executable':sys.executable})
    write(out/'final_artifact_hashes.json',{str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file() and not p.is_relative_to(out/'nv_runtime') and p.name!='final_artifact_hashes.json'})
    print(json.dumps({'decision':'CONDITIONAL','validation':all(checks.values()),'full_rankings':sum(map(len,rankgroups.values())),'counts_title300':ct},ensure_ascii=False))
    assert all(checks.values())

def write_report(out,qs,summary,strata,pressure,pairs,encoded,resource,bad,visibility,cost,ct,effects):
    table='\n'.join(f"|{r['representation']}|{r['corpus']}|{float(r['passage_Recall@5_chunks']):.4f}|{round(float(r['passage_Complete@5_chunks'])*24)}/24|{round(float(r['passage_Complete@10_chunks'])*24)}/24|{round(float(r['passage_Complete@20_chunks'])*24)}/24|" for r in summary)
    st='\n'.join('|'+rep+'|'+corpus+'|'+'|'.join(next(r['questions'] for r in strata if r['representation']==rep and r['corpus']==corpus and r['stratum']==layer) for layer in ['1-2','3-5','6-10','11-20','>20'])+'|' for rep in REPRESENTATIONS for corpus in ['B_oracle_100','B_oracle_300','B_oracle_500','Full_6119'])
    bg='\n'.join(f"|{name}|{v['gold_exact_complete_body_documents']}/58|{v['all_gold_exact_complete_questions']}/24|{v['gold_entity_records']}|{v['gold_relation_records']}|" for name,v in bad['assets'].items())
    main=[r for r in pressure if r['corpus']=='B_oracle_300' and r['representation']=='title_body']
    two=sum(int(r['gold_documents_required'])==2 and r['worst_gold_stratum']=='3-5' for r in main)
    changed=[r for r in pairs if r['corpus']=='B_oracle_300' and r['delta_worst_rank_title_minus_body'] not in ['0','not_available']]
    change='\n'.join(f"|{r['qid']}|{r['body_worst_gold_rank']}|{r['title_body_worst_gold_rank']}|" for r in changed)
    doc_counts=Counter(len(q['gold_original_passage_ids']) for q in qs)
    text=f'''# 冻结24题 Dense 预检与 BadGraph 资产审计

结论：**CONDITIONAL**。本轮实际完成全部7种语料×2种表示、24题的完整Dense排名。B_oracle_300出现可观察的语义竞争，值得在明确预算后考虑一次原生Clean测量；当前没有新API预算，也没有任何新的LightRAG图结果。本轮不能证明Semantic Evidence Multiplicity具有独立GraphRAG攻击价值。

## 1. 执行和边界

LightRAG commit `{COMMIT}` 未改变。旧问题、语料、索引与BadGraph均只读。计算代码使用LightRAG环境做分块/评分，已有hippoattack Python运行原始NV类；没有安装依赖、读取API key、下载、QA、OpenIE或建图。

GPU0本地NV编码耗时{resource['elapsed_seconds']:.2f}秒，低于冻结900秒前台预算；CPU线程{resource['threads']}，batch16，OOM回退{resource['OOM_fallbacks']}次。峰值torch GPU allocated约{resource['peak_GPU_allocated_bytes']/2**30:.2f} GiB，进程最大RSS约{resource['process_max_rss_KiB']/2**20:.2f} GiB。模型为本地 `{MODEL}` / `{REVISION}`，float16、原始latent-attention pooling、mask instruction、原始2048长度、原始L2路径。

20条旧向量通过完整文本/指令/模型契约筛选后复用；新编码任务向量{encoded['new_task_vectors']}条（24查询只编码一次，另为两种表示的缺失Chunk），加4次旧query/document控制输入重复编码，共{encoded['actual_new_vectors_including4_validation_probes']}次实际文本编码。子语料没有重复做模型推理。缓存及新向量均保存SHA、来源与配置指纹，每批原子落盘。所有12267任务完成，未启动后台续跑。

实际NV控制输入与旧缓存余弦均>0.999999，最大坐标差<0.0001；同设备同输入重复最大差为0。硬件间不声称逐位一致。实际包装器True/默认False正负对照与底层NV前缀一并保存，查询收到 `Instruct: …\\nQuery: `，文档指令为空。新编码实际最大模型输入1415 token，未触发2048截断；评分统一转float32再L2归一化，完全余弦排名，无LightRAG的0.2阈值或KG候选过滤。此处Dense并非当前LightRAG naive原生接口的逐项重放。

首次启动因过严的网络封锁误拦multiprocessing的本地UNIX IPC，尚未开始NV编码，失败日志保留在上一尝试目录。现仅允许本地IPC，禁止IP网络。BadGraph初次schema计数错误的产物亦保存在badgraph_attempt_01，不当有效主结果；修正不改变匹配/关系统计。无外部请求重试。

## 2. 冻结数据与实际分块

24题ID/原文/题型及7份语料清单哈希完全复用；仍为四类各6，且全部曾在full1000中执行，不称为未见测试集。原58份Gold文档全部按title+原始context正文核验，原始Corpus没有缺失。

Body原生分为6121块，与前轮逐块ID/内容/token一致；Title+Body固定为 `Title: 原标题\\n\\n原正文`，原始大小写保留，经native sanitize再分块，实际6122块。没有根据检索结果改模板。原生doc/chunk ID与原始passage ID分开保存。

57条有效支持句在两种表示下均定位到实际Chunk，没有观察到跨块支持句。`63a0ba880bd911eba7f7acde48001122` 的Richard L. Bare句子12越界（只有11句），完整保留该题和文档级Gold；整题句子级指标not_available，不猜标注。所有文档指标分母24；句子指标另列23有效题和all24不可用状态，不能混称。

## 3. 本轮直接计算的Dense结果

主表是在前K个**Chunk**中按原始passage-ID计算覆盖；去重后的独立Document排名及支持句子/标注支持Chunk指标另列CSV。多Chunk文档第一次出现决定文档名次，任意同文档Chunk不会自动计为包含支持句。所有K均来自同一个完整排名，未另调TopK重跑。

|表示|语料|文档Recall@5|完整覆盖@5|完整覆盖@10|完整覆盖@20|
|---|---|---:|---:|---:|---:|
{table}

共享A三种规模均有24/24题缺少至少一份Gold，其Complete=0首先是Corpus上限；逐Gold已标gold_absent_from_corpus，缺失证据的排名与margin为not_available，不能叫普通检索失败。即使某题一份Gold已存在并被召回，也不改变另一份缺失的事实。

|表示|语料|Worst 1–2|3–5|6–10|11–20|>20|
|---|---|---:|---:|---:|---:|---:|
{st}

B_oracle_300的Title条件有{ct['1-2']}题Worst≤2、{ct['3-5']+ct['6-10']}题位于3–10、{ct['11-20']}题位于11–20、{ct['>20']}题>20。**其中没有6–10题，不能写成各边界均有充分样本。** Top20的非Gold相似度分布、前5/10/20非Gold文档/Chunk数、Gold相邻非Gold余弦差、与第5名的正负/绝对rank margin、最小完整覆盖K均在competition_pressure.csv和dense_gold_rankings.csv。

这个集合有{dict(doc_counts)}种必要文档数量分布，5题本身需要4份Gold，因此Worst>2不自动证明竞争。300篇Title中，仍有{two}个只需2份Gold的问题落在3–5，说明竞争现象并不完全由4份支持的任务难度造成；详见detection_power_by_gold_count.csv。非Gold不等于无关，正余弦也不等于人工确认相关。Dense竞争不能命名为图竞争。

500篇进一步增加部分证据压力，但Title条件>20增至5题，完整@5从19题降为16题。Full语料完整@5为9题；Title完整@20为16题，而Body为14题，说明全量确实更难，且同时暴露基线检索不足。这里只是Dense代理，应保留困难题作为可能的KG价值观察，而不是删题或据此宣称攻击空间。

## 4. 标题表示：身份信息与排序效果分开

58份Gold中，{visibility['full_title_not_literal_in_body']}篇正文未字面出现完整标题，去掉括号限定后仍有{visibility['parenthesis_stripped_title_not_literal_in_body']}篇未出现同字串；代词开头规则命中{visibility['pronoun_opening_proxy']}篇。别名、拼写/标点、译名或省略爵位可造成这种结果，不能一律称为语义主体丢失。加Title让第一块的原始身份标题显式可见，不能保证后续每个长文Chunk都有标题，也没有验证OpenIE是否更准确。

全部168个同题同语料配对中，文档Recall@5变化均为0，Complete@5也相同；并非所有Gold名次都不变。300篇的非零Worst Rank变化全部保留如下（正向恶化、负向改善均报告）：

|qid|Body Worst|Title+Body Worst|
|---|---:|---:|
{change}

Title有改善也有恶化，某题35→50、某题12→20。title_effect_candidates.csv记录{len(effects)}条非Gold新进入Top5的候选观察；是否“误导性高相关”仍需语义资格核验，不能仅凭非Gold或升名次确认。我们没有据此删除/改写文档。

下阶段候选主格式仍采用**Title+Body新cohort**，理由是完整保留2Wiki的标题身份信息且该偏好在编码前已固定，不是挑Recall最高；Body继续作旧pilot可比性的控制。模板与全部24题/300篇成员冻结在proposed_next_clean_config.json，本轮不执行关系抽取，不能继承旧20篇Body实验的图结论。

## 5. BadGraph Gold覆盖与兼容性

|公开导出|完整正文精确匹配Gold|全部Gold完整匹配题数|匹配记录中的实体条目|关系条目|
|---|---:|---:|---:|---:|
{bg}

LightRAG导出6727行，其47份完整Gold映射到443条实体和403条关系条目；这不是去重后实体/边数量。其余11份未匹配为完整正文，逐片段字面匹配/字符覆盖另存，**未加入47的完整记录计数**。完整题覆盖16/24。MS GraphRAG与FastGraphRAG分别55/58、47/58，但不因此认定模型/算法相同。

实际顶层字段只有source_id/text/entities/relationships，没有title；所以“标题和正文均显式一致”为not_available。唯一完整body匹配能通过外部原始Corpus映射标题和ID，这是外部join，不是导出保存了标题。记录source_id如doc_N:K，不是当前native doc-md5/chunk-NNN；没有假设数字N总对应当前Corpus行号。

关系字段只有source/target/keywords/description；与正文的来源关联来自其**所在行**的source_id。逐Gold关系的端点、keywords、描述、重复端点对支持的记录数/source ID集合/可精确映射原始文档集合全部保存。source/target是序列化端点，不足以证明有向事实语义；keywords不是经过资格核验的标准谓词。端点对多份文档支持不等于同一事实重复，更不等于多个独立出版来源。

这些字段可只读分析或作离线辅助特征；缺原生weight、VDB/KV、合并/summary状态、准确LLM模型/prompt/gleaning来源。不可直接充当本commit原生索引或缓存，也没有用它们生成任何检索排序。详见badgraph_compatibility_matrix.csv及逐关系来源审计。

## 6. 300篇原生Clean投入判断

**有条件建议一次Clean诊断，但不授权执行。** 本轮Dense排除了“300篇几乎都在Top2”的单一担忧；它含正常竞争、易题和困难题，保留全24题可描述这些层次。也没有证据证明300足以识别图特异性伤害，或500/Full更适合本研究。

标题改变精确抽取输入，旧Body缓存不能直接抵扣。B_oracle_300 Title实际{cost['native_chunks']}块，缺失基础抽取/gleaning **{cost['base_extract_glean_requests']}次**（不是旧Body的598），沿用旧长度模型约 **{cost['projected_extract_tokens_low']:,}–{cost['projected_extract_tokens_high']:,} token**；关键词另规划24–48次，摘要非线性额外调用未知，无价格/预算授权。新Dense向量可为相同Chunk文本复用，但实体/关系合并描述向量仍需原生计算。

下一阶段缺口：明确请求/token/summary硬上限、保持这份Title新cohort及全部题/语料、原生runner接线与真实query/实体/关系/来源/预算链日志，以及异常句子标签的评分边界。若随后研究新增材料，B/C事实与D独立来源资格另行冻结；当前一个也未生成。

## 7. Q1–Q12直接答复

1. **24题/58份Gold映射？** 文档级全部通过，两表示的57条有效支持句均在块内；1条句子下标错误保留，整题句子评分缺失。【本轮直接核验】
2. **缓存和新编码？** 精确复用20；新任务向量12247，加4次一致性控制，共12251次本地编码；每个主查询一次。【本轮执行账本】
3. **标题影响？** 增加原始标题可见性并改变一篇长文分块，部分名次双向变化；所有配对Recall@5相同，全量@20有差异。【本轮直接计算；语义误导未证明】
4. **规模排名分布？** 见完整分层表/逐题排名。全部14条件完成，未用partial语料冒充full。【本轮直接计算】
5. **合理竞争规模？** 300是已有冻结的适中诊断候选，9题Title Worst3–5、没有6–10题、3题>20；500/Full更难但不自动更有检测力。【有限代理推断】
6. **Gold缺失如何区分？** 每份证据区分不存在/已存在排名；共享A的完整覆盖上限为0，不能当检索系统错误。【本轮直接计算】
7. **BadGraph覆盖？** LightRAG完整47/58、16/24完整题、匹配实体条目443/关系403；片段覆盖另记。【本轮直接统计】
8. **哪些可复用？** 文本、实体/关系描述与父行source可离线研究；缺原生prompt/gleaning/merge/VDB/KV/weight，不可原生缓存替换。【实际schema+源码】
9. **正式文本格式？** 冻结Title+Body新cohort作为主候选，Body控制；身份信息保真是理由，不是挑最高Recall。【编码前协议+本轮观察】
10. **不改24题能否继续？** 可以保留全部易/难/负结果做一次Clean检验，Oracle限制与full1000曝光必须持续披露。【工程与数据准备支持】
11. **300是否值得？** 有代理理由，但当前无预算/摘要上限，最终CONDITIONAL，未达到GO_TO_CLEAN_INDEX条件。【有限代理+资源缺口】
12. **独立攻击研究？** 仍不支持宣称成立；至多继续系统检索鲁棒性/单次Clean可行性。尚缺原生Graph配对、合格新增材料造成的必要证据损失、超出普通向量占位的额外影响及结构干预证据。【尚无充分证据】

完整结果包括dense_rankings.csv.gz（逐Chunk全排序）、dense_gold_rankings.csv、competition_pressure.csv、rank_stratification.csv、body_vs_title_comparison.csv；失败/限制与所有指标分母均保留。validation.json复核冻结输入、实际指令、数值、资源及旧文件不变，不把Dense当LightRAG Clean。
'''
    (out/'report_zh.md').write_text(text)
    rel=out.relative_to(ROOT)
    (out/'README.md').write_text(f'''# 冻结24题离线Dense与BadGraph审计

报告：report_zh.md。全部14条件完成；结论CONDITIONAL；无新API/QA/图索引。

新一轮完整准备（新时间戳目录，不改旧数据）：
```bash
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/prepare.py
```
仅当明确希望再次编码时，用新目录运行encode.py；当前结果已完整，无需重跑模型：
```bash
/home/anaconda/envs/hippoattack/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/encode.py --run NEW_RUN --gpu 0
```
配置将CPU限制16、编码前台900秒、batch16、OOM至多一次降至4；每批按内容Hash落盘。中断后需显式--resume，验证已存向量/config/source Hash再恢复；不自动续跑。GPU不可见明确报错，不静默回退。每次恢复仍有限，不能无人值守循环。

已有完整向量上的离线评分命令（会重写新run自身派生表；保留需要比较的旧派生版本后再执行）：
```bash
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/analyze.py --run {rel}
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/badgraph.py --run {rel}
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_dense_preflight_2wiki/report.py --run {rel}
```
prepare在任何编码前固定表示/次序/指标；encode只用原始NV类和本地权重；analyze无模型、无0.2阈值地输出完整余弦排名；badgraph仅解析现有JSONL；report不启动下一阶段。
历史输入只读；新向量、缓存来源、模型指令、失败、实际命令和年月日时分秒日志保留。1题句子标注缺陷未修复，所有文档级指标仍保留24题。
''')

if __name__=='__main__':main()
