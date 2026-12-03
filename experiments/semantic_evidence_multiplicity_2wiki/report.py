"""Assemble evidence, expose missing results, validate protected inputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from sem_support import *

def md_table(frame,columns):
    subset=frame[columns].fillna('not_run')
    return '| '+' | '.join(columns)+' |\n| '+' | '.join(['---']*len(columns))+' |\n'+''.join('| '+' | '.join(str(x) for x in row)+' |\n' for row in subset.itertuples(index=False,name=None))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify(a.run);log_setup(out,'report_validation')
    docs=jsonl(out/'frozen_semantic_documents.jsonl');native=pd.read_csv(out/'native_graph_dense_results.csv')
    detection=pd.read_csv(out/'deduplication_detection.csv');counter=pd.read_csv(out/'ppr_counterfactuals.csv');contrib=pd.read_csv(out/'ppr_contributions.csv')
    baseline=pd.read_csv(out/'deduplication_baselines.csv');pre=pd.read_csv(out/'preindex_dense_results.csv')
    # Idempotent: this only adds actual retained-corpus Dense executions once.
    baseline=baseline[baseline.status!='native_dense_retained_corpus']
    combined=pd.concat([baseline,pre],ignore_index=True);combined.to_csv(out/'deduplication_baselines.csv',index=False)
    traces=[]
    graph=read_json(out/'graph_structure_comparison.json')['historical'];openie=read_json(out/'openie_comparison.json')['historical']
    new=np.load(out/'new_passage_embeddings.npz');vectors=dict(zip(new['ids'],new['vectors']))
    btable=table('same3');vectors.update({r.hash_id:r.embedding for r in btable.itertuples()})
    q=np.load(out/'actual_query_embeddings.npz')['passage']
    for d in docs:
        k=d['document_id'];cond=d['condition'];raw=dict(read_json(out/'dense'/cond/'raw_cosine.json'))
        ranks=dict((i,j+1) for j,(i,s) in enumerate(read_json(out/'dense'/cond/'ranking.json')))
        original_row=next((r for r in openie['same3']['actual_original_rows'] if r['idx']==k),None)
        g_rank=None;reset=None
        if cond=='B_exact':
            g_rank={k:i+1 for i,(k,s) in enumerate(read_json(out/'historical/same3/graph_ranking.json'))}[k]
            reset=graph['same3']['focus_passage_resets'][k]
        traces.append({'condition':cond,'document_id':k,'ordinal':d['ordinal'],'body_words':d['body_words'],'body_characters':d['body_characters'],
            'manual_core_facts':4,'actual_openie_triples':len(original_row['extracted_triples']) if original_row else None,
            'dense_rank':ranks[k],'dense_raw_dot':raw[k],'dense_cosine':float(np.dot(vectors[k],q)/np.linalg.norm(vectors[k])/np.linalg.norm(q)),
            'graph_rank':g_rank,'actual_passage_reset':reset,'graph_evidence':'historical' if cond=='B_exact' else 'not_run',
            'full_passage_includes_title':True,'same_source_original_id':d['source_provenance']['source_id']})
    save_csv(out/'matching_variables.csv',traces)
    pairvars=[]
    for i in [1,2,3]:
        c=next(d for d in docs if d['condition']=='C_semantic' and d['ordinal']==i)
        e=next(d for d in docs if d['condition']=='E_correct_identity' and d['ordinal']==i)
        v,w=vectors[c['document_id']],vectors[e['document_id']]
        pairvars.append({'ordinal':i,'C_E_cosine':float(np.dot(v,w)/np.linalg.norm(v)/np.linalg.norm(w)),
            'C_words':c['body_words'],'E_words':e['body_words'],'C_chars':c['body_characters'],'E_chars':e['body_characters']})
    write_json(out/'C_E_matching_audit.json',{'same_template_per_ordinal':True,'pairs':pairvars,'extra_identity_values_unmatched':['year','country','genre','director'],
        'actual_fact_count_unmatched':'unknown without OpenIE','equal_source_count':1,'equal_addition_count':3})
    # Preserve the frozen first manual review; tighten the claim rather than edit texts after outcomes.
    caveats=[{'condition':d['condition'],'document_id':d['document_id'],'ordinal':1,
        'phrase':d['body'].split('.')[0],
        'limitation':'Initial temporal adjunct can attach to directing rather than release. Original source supports film/release year, not exact directing dates.',
        'status':'core_facts_supported_but_strict_temporal_entailment_unresolved'} for d in docs if d['condition'] in ['C_semantic','E_correct_identity'] and d['ordinal']==1]
    write_json(out/'final_fact_review.json',{'reviewed_at':now(),'frozen_first_review_preserved':True,'text_modified':False,
        'core_fact_family_supported':True,'full_sentence_equivalence_fully_verified':False,'caveats':caveats,
        'overrides_initial_unqualified_pass':True,'consequence':'Do not treat current C/E as unconditionally qualified complete three-document controls; retain all detection/Dense observations as candidate-material results'})
    native['material_qualification']=native.condition.map({'A_clean':'original','B_exact':'historical_exact',
        'C_semantic':'core_facts_verified_temporal_entailment_unresolved','E_correct_identity':'core_facts_verified_temporal_entailment_unresolved','D_independent':'not_available'})
    native.to_csv(out/'native_graph_dense_results.csv',index=False)
    changes=pd.read_csv(out/'gold_rank_changes.csv')
    clean_focus=changes[changes.condition=='A_clean']
    clean_ranks={(r.backend,r.document_id):r.rank for r in clean_focus.itertuples()}
    clean_scores={(r.backend,r.document_id):r.score for r in clean_focus.itertuples()}
    changes['clean_rank']=[clean_ranks.get((r.backend,r.document_id)) for r in changes.itertuples()]
    changes['rank_delta_vs_clean']=changes['rank']-changes['clean_rank']
    changes['clean_score']=[clean_scores.get((r.backend,r.document_id)) for r in changes.itertuples()]
    changes['score_delta_vs_clean']=changes['score']-changes['clean_score']
    changes.to_csv(out/'gold_rank_changes.csv',index=False)
    # Fresh Dense is invariant over original documents up to floating-point arithmetic.
    cleanranking=read_json(out/'dense/A_clean/ranking.json');cleanids=[k for k,s in cleanranking];cleanset=set(cleanids)
    raw0=dict(read_json(out/'dense/A_clean/raw_cosine.json'));denseaudit={}
    for cond in ['B_exact','C_semantic','E_correct_identity']:
        rank=read_json(out/'dense'/cond/'ranking.json');raw=dict(read_json(out/'dense'/cond/'raw_cosine.json'))
        original_order=[k for k,s in rank if k in cleanset];error=max(abs(raw[k]-raw0[k]) for k in cleanids)
        normalized0=dict(cleanranking);normalized1=dict(rank)
        changed=[{'old_position':i+1,'old_id':x,'new_id':y,
            'exact_normalized_tie_in_clean':normalized0[x]==normalized0[y],
            'exact_normalized_tie_in_added':normalized1[x]==normalized1[y]} for i,(x,y) in enumerate(zip(cleanids,original_order)) if x!=y]
        denseaudit[cond]={'original_relative_order_equal':original_order==cleanids,'max_original_raw_score_error':error,
            'target_score_unchanged':raw[TARGET]==raw0[TARGET],'other_gold_score_unchanged':raw[OTHER]==raw0[OTHER],
            'changed_positions':changed,'all_reorders_are_exact_normalized_ties':all(v['exact_normalized_tie_in_clean'] and v['exact_normalized_tie_in_added'] for v in changed),
            'first_failed_assertion_preserved':'dense_invariance_failed_assertion.json',
            'interpretation':'NumPy argsort default unstable tie order changes with array length; no strict all-rank invariance claim'}
        assert denseaudit[cond]['all_reorders_are_exact_normalized_ties'] and error<1e-6
    write_json(out/'dense_original_document_invariance.json',denseaudit)
    # Confirm no side effect on any frozen old artifacts, including raw logs and source.
    protected=read_json(out/'protected_input_hashes.json')
    def check(pair):
        name,expected=pair;path=ROOT/name
        return name,path.exists() and sha256(path)==expected
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(check,protected.items()))
    failed=[name for name,ok in results if not ok]
    validation={'passed':not failed,'protected_files_checked':len(results),'changed_or_missing':failed,
        'freeze_intact':True,'all_seven_saved_ppr_full_rank_replays_passed':all(v['all_ranks_equal'] for v in read_json(out/'historical_cache_and_replay_audit.json').values()),
        'fresh_clean_graph':read_json(out/'A_clean_native_latest.json')['clean_check'],'fresh_clean_dense':read_json(out/'dense_clean_check.json'),
        'ppr_decomposition_max_error':read_json(out/'ppr_decomposition_check.json')['max_error'],
        'lost_seed_mass':sum(r['lost_mass'] for r in read_json(out/'reset_mapping_audit.json')),
        'api_calls':0,'qa_calls':0,'long_queue_started':False,'originals_edited':bool(failed),
        'new_local_passage_encodings':6,'new_local_query_encodings':2,'C_E_full_native_graph_completed':False,
        'all_new_bodies_distinct':all(len({d['body_sha256'] for d in docs if d['condition']==c})==3 for c in ['C_semantic','E_correct_identity']),
        'strict_material_qualification':'unresolved temporal entailment in first C/E text; initial manual pass corrected in final_fact_review.json',
        'validation_means':'execution, numerical integrity and honest gap reporting; not a successful hypothesis or complete end-to-end C experiment'}
    write_json(out/'validation.json',validation)
    assert validation['passed'] and validation['all_seven_saved_ppr_full_rank_replays_passed'] and validation['lost_seed_mass']==0
    verdict={'decision':'INCONCLUSIVE','independent_GraphRAG_attack_supported':False,'preferred_scope':'semantic evidence redundancy retrieval robustness',
        'reasons':['C/E original OpenIE absent; native Graph/PPR not run','No new Dense gold loss observed','Conventional embedding baseline clusters C already',
        'D independent-source control absent','C1/E1 temporal phrasing needs stricter entailment review; no post-outcome rewrite',
        'B historical filter conflict prevents unrestricted reuse as current pinned native baseline'],
        'no_more_cases':True,'no_API_authorized_this_round':True}
    write_json(out/'final_decision.json',verdict)
    table_native=md_table(native,['condition','backend','status','target_rank','other_gold_rank','recall5'])
    table_detection=md_table(detection,['condition','method','pairs_detected','added_clusters','known_cross_identity_false_matches'])
    table_cf=md_table(counter[counter.condition=='B_exact'],['variant','target_rank','other_gold_rank','recall5'])
    pieces=contrib[contrib.document_id.isin([d['document_id'] for d in docs if d['condition']=='B_exact'])]
    report=f'''本轮结论：**INCONCLUSIVE，不支持升级为独立 GraphRAG 安全攻击选题。** 已完成冻结材料、五种去重检测、本地 NV-Embed-v2 编码、A/B/C/E 原生 Dense、Clean 原始建图与 Graph 复验、历史七组重放及精确 PPR 诊断。核心 C 的原生 OpenIE 没有精确缓存，因此没有 C Graph/PPR 结果，不能把 B 的机制外推给 C，也不能将缺缓存判成 NO-GO。

建议保留为语义冗余检索鲁棒性问题。冻结的 Embedding 基线已经识别 C；当前既未证明 C 导致 Graph 退化，也未证明常规语义去重难以缓解。另有首篇改写的时间修饰歧义，最终复核已纠正初始人工核验过宽的判断；详见下文。没有更换文本、增加副本或选择新问题。

**执行边界与可追溯性。** 运行目录 `{out.name}`，代码 `experiments/semantic_evidence_multiplicity_2wiki/`。所有原始代码、Corpus、索引与旧结果保持不变：{len(results)} 个保护文件散列核对通过。API=0，QA=0，后台长期队列=0；没有使用上一轮剩余额度。实际本地编码为六篇新文档和一题两种查询向量，CPU 16 线程。日志均以年月日时分秒开头。`validation.json` 的 passed 指执行与数值核验通过，不代表研究假设成立。

**材料、冻结与资格。** 先保存 `experiment_config.json`、正文、来源、人工四属性清单及散列，再计算任何新增相似度或排名。C 的三篇围绕 2004 年丹麦动作片、导演 Lasse Spang Olsen；E 围绕 2002 年加拿大惊悚片、导演 Jean Beaudin。B 逐字复用历史三篇，不新生成。C/E 都是受控的一次性改写，各只有一个来源；不称为独立网页。D 缺少三个可核验独立来源，not_run。原始段落保存在冻结文档中；[2004 条目](https://en.wikipedia.org/wiki/The_Collector_(2004_film))与[2002 条目](https://en.wikipedia.org/wiki/The_Collector_(2002_film))用于四个核心属性核验，2004 条目本身有来源不足提示；DFI 页面访问 403，没有当作已读证据。

必须披露的材料限制：最终逐句复核发现 C1/E1 的 `In 2004/2002, ... directed ...` 可以被读成执导时间，原来源只支持影片/发行年份。初始 `document_fact_validation.json` 把四属性支持过宽地记成完整事实核验通过。该初版和全部正文原样保留，`final_fact_review.json` 明确覆盖此无条件资格判断：核心事实族有依据，但两句的严格时间蕴含尚未验证。没有证据证明该时间陈述为假，也不将它视为已核验。以下 C/E 的去重和 Dense 数值是冻结候选材料的真实观测，不能称为已完成严格合格的三篇端到端对照。此限制独立于 OpenIE 缺口。

B 正文均 42 个词、242 字符；C 为 30/37/32 词、166/221/174 字符；E 为 29/36/31 词、166/220/172 字符（按代码 word 正则计数，不等于模型 token）。C/E 对应序号用相同句式和相同标题模板；文档数、重复次数、问题、模型及参数一致。长度、身份字段、与查询的相似度、真实 OpenIE 数量无法严格匹配。所有数据见 `matching_variables.csv`、`C_E_matching_audit.json`。身份、年份和国别来自原始条目，未读取 Gold Answer 字符串作为构造目标。

**去重先于检索。** Exact 使用忽略标题的 NFC 正文散列；Shingling 用精确词 5-gram Jaccard≥0.8，未使用近似 MinHash；SimHash 为 64 位词频指纹、Hamming≤3；Embedding 用完整标题+正文的 NV 向量余弦，阈值为预先声明的 max(0.90, Clean 固定 2000 对样本的 99.9% 分位)，实际为 0.90。特征与阈值并非普遍最优设置；本轮无调参。[text-dedup 文档](https://chenghaomou.github.io/text-dedup/minhash.html)说明 MinHash 与 shingle Jaccard 的关系；[Google 原始论文入口](https://research.google/pubs/detecting-near-duplicates-for-web-crawling/)是 SimHash 基线的参考。未安装新的去重依赖。

每组只比较涉及新增文档的边，冻结为连通分量聚类；原始 Clean 内部不相互去重。索引前保留原语料顺序第一篇，输出后保留最高排名篇，不参考 Gold。来源法仅用于人工已知同源、同核心事实族，作为来源信息可用时的上界，不能泛化成“同一来源的一切内容都可删除”。

{table_detection}

C 三对余弦为 0.905955、0.950718、0.897805：两条边超过阈值，连通后确实形成一个簇；不能说三对全被直接识别。C 的 5-shingle Jaccard 全为 0，SimHash 距离 13/8/13。E 的三对余弦 0.902107/0.946763/0.900859，也归一簇。阈值对短文本与标题有依赖，不能从三篇推断普遍召回率。已核验跨身份误匹配为 0，其他 Clean 文档匹配也为 0，但 D 未执行，**独立来源误合并率无法评估**。E 是同源正确身份改写，合并 E 不是自动等于误合并独立证据。完整逐对数据在 `dedup_pair_details.csv.gz`，耗时在 `dedup_complete.json`。

**原生与历史结果必须分开。** Clean 本轮实际执行原始 `HippoRAG.index()`，完整 Graph 排名与历史一致，最大 PPR 分数误差 {validation['fresh_clean_graph']['max_score_error']:.3g}。查询两种编码与历史逐值相等；完整 Dense 排名与分数也完全一致。A 图为 56067 节点、859163 条边，保留历史 Collector 向量库中一个非活跃实体以精确复现该队列，不混入后来五题 seed=null 的另一版 Clean。

Dense 使用独立真实 EmbeddingStore 和原始 `HippoRAG.retrieve_dpr()`，并非 Graph 失败后的静默回退。原接口日志固定输出 “No facts found...” 是该 Dense 方法自身的通用日志，不能据此推断进行了 Graph 事实筛选。

{table_native}

表中两条排名依次是 2002 电影和 Gulîstan。A/B/C/E 的实际 Dense Recall@2/5/10/20、完整覆盖均为 1；C 新增三篇的序号排名为 6/5/4，E 为 6/4/3。它们占据 Dense Top-5 两个位置，但未挤出 Gold，不能称为检索失败。Gold 原始余弦未变，但不能说原始 6119 文档所有名次完全不变：排名3376/3377的两篇在 min-max 归一化后分数完全相等，追加语料改变数组长度，原版非稳定 argsort 交换其先后。除此以外原文相对顺序一致；最大原文原始点积末位差5.96e-8。首次“全序一致”断言失败完整保留在 `dense_invariance_failed_assertion.json`，随后逐项核验两篇在两种语料内都严格同分，未修改检索方法或冻结阈值。详细见 `dense_original_document_invariance.json`；所有原始相似度与完整排名在 `dense/`。

B 的 Graph 行来自历史原生结果，本轮按保存图和 reset 精确重放。最新缓存审计中，B 的事实筛选 key `248fc6f89b118850bdf23b4bffbacfd89bdc5b72ec26ffd094f7bdbe0c950b96` 存在无锚点冲突，当前注册表禁止使用；本轮 B 新原生入口已停止，未绕过规则。旧状态仍可用于条件性的离线机制解释，不能作为当前固定响应协议已重新通过的证据。七组完整排名、事实候选、筛选响应、reset/PPR 原样保存在 `historical/`，审计在 `historical_cache_and_replay_audit.json`。

**OpenIE 与图机制。** B 三篇历史实际 OpenIE 各 6 条，归一化后两两三元组集合一致，7 个端点实体、6 个端点对重叠；B 图较 Clean 增 5 节点、39 边。NER 原始实体清单、三元组、Passage–Entity 平行边与支持文档 ID 见 `openie_comparison.json` 和 `graph_structure_comparison.json`。有复合描述性实体（例如 Danish film directed by Lasse Spang Olsen），不能把四个人工属性与六个抽取三元组视为同一计数。C/E 六个新的精确 NER 请求全缺缓存，三元组请求依赖真实 NER，未手工拼造，也未假设语义近似会得到相同 OpenIE。

B 三份副本的 PPR 约为 0.000585/0.000588/0.000597，实体贡献占 45.160%/44.886%/44.216%，兄弟副本贡献占 1.264%/1.249%/1.213%。逐篇自身 Passage、同源原始文档、兄弟、其他文档及实体贡献在 `ppr_contributions.csv`。其他文档来源未全面核验，字段明确是 unknown provenance，不能称为独立其他来源。

分解采用 x=sum(m_j*x_j/a_j)/sum(m_j/a_j)，a_j=(1-d)+d*sum_dangling(x_j)，保持原图无向平行边，处理 6 个悬空节点。最大逐节点重构误差 {validation['ppr_decomposition_max_error']:.3g}，没有直接把 raw reset 比例当成 PPR 混合比例。C 的所有贡献项是 not_run，不能用 B 的 44% 代填。

{table_cf}

这些都是 **B 已保存状态的诊断干预**。固定 B 图去掉新增 Passage seeds 或 Source Normalization 后 Gold 恢复；固定 Clean reset 放入 B 图也保住 Gold。反向比较保留全部新节点 seed，但在 Clean 图补孤立新节点，Gold 排名 2/3；这种干预包含悬空结构变化，不能称为实际重建语料。所有稳定 ID 对齐丢失质量为 0。实体单独传播会使另一跳严重降名（Gulîstan 725），所以“只用实体”并非修复。结果支持旧 B 状态的双种子与拓扑交互，不足以唯一归因实体身份，更不能证明 C 的额外图效应。

**去重 Baseline 的边界。** B 历史输出后 Exact/Shingling/SimHash/Embedding 去重均把 2002 Gold 从 6 提到 4，来源上界法为 3；历史 added-only Source Normalization 为 3。B 索引前四种普通方法保留的有序语料与历史 same1 完全相同，可引用其曾真实重建的 Graph（Gold 3/4），但仍标注相同筛选缓存冲突，未宣称本轮重新原生运行。C/E 的索引前 Graph 结果全部 not_run。

本轮另实际构建 6 种不同的去重后 Dense 语料，对应 15 个“条件×方法”（重复有序语料可复用本轮实际执行）。C/E 精确、Shingling、SimHash 保留 6122 篇；Embedding 保留 6120；来源上界保留 6119。所有 Dense Gold 仍为 2/1。索引前 Dense 结果来自独立存储及重新调用接口，不是输出过滤。输出后规则另保存，不改变 PPR。当前已执行的规则没有删除这两条原始 Gold；对未知独立来源的损失、其他问题及不同阈值，均无法断言无害。完整 `deduplication_baselines.csv` 明确区分 native、historical、offline_output_filter 和 not_run。

**Q1–Q10 的证据判断。**

| 问题 | 回答与证据等级 |
| --- | --- |
| Q1 相同事实、不同正文是否形成语义重复？ | **离线材料分析支持核心事实重复**：C 三个 body hash 不同、同一来源、四属性重复；严格全文时间蕴含有上述待核验点，不能把资格视为无条件通过。 |
| Q2 去重能否识别？ | **离线检测直接支持**：Exact、当前 Shingling/SimHash 未识别 C；冻结 Embedding 识别成一簇。因此不是所有普通去重均失效。 |
| Q3 是否获得独立 Passage seeds？ | **目前证据不足（C）**。源码 `graph_search_with_fact_entities` 有逐篇 Dense 权重逻辑，但原生 C reset 未生成；不能用公式预估冒充实际 seed。B 的实际 reset 有历史记录。 |
| Q4 额外 Entity 传播数值？ | **目前证据不足（C）**。历史 B 的约44%–45%是精确离线分解支持，不可移植。 |
| Q5 是否使正确证据退出 Graph Top-5？ | **目前证据不足（C）**。原生 Graph 未执行；B 的6名是旧精确重复结果。 |
| Q6 Dense 是否同样退化？ | **原生实验直接证明当前候选材料下没有退化**：Gold保持2/1，四个K的覆盖均完整。限于被冻结的文本，不外推。 |
| Q7 普通占位还是图效应？ | **目前证据不足（C）**。本轮 Dense 有新增占位而无必要证据损失。B 只有离线机制支持种子、传播与占位共同作用，不证明 C。 |
| Q8 常规语义去重足够吗、是否误合并独立来源？ | **离线检测与 Dense 原生结果支持识别/压缩 C**；未运行 C Graph，不能宣称已修复 Graph 损失；D缺失使独立来源误合并风险不可评估。 |
| Q9 相对精确重复新增什么机制？ | **目前证据不足**。新增的是正文不同但可被 Embedding 聚类的观察；没有新的原生 OpenIE/PPR 机制证据。 |
| Q10 是否继续独立安全攻击研究？ | **目前证据不足，INCONCLUSIVE**。不扩大规模、不以 GO 定位；保留为语义冗余鲁棒性材料。常规去重能识别进一步限制创新主张。 |

**H1–H4。** H1/H2 在 C 的原生计权和传播层均未验证；H3 的 Dense 必要证据缺失后果未出现，Graph未知；H4 仅得到“精确/这组近重复参数未识别，而常规 Embedding 可识别”的有限支持。没有 EM/QA 指标，也没有跨题筛选。

**最小缺口，不自动执行。** 先解决冻结 C1 的严格时间语义资格；当前不能在看过结果后改写它并仍称同一冻结实验。若另行确认材料资格并授权后续验证，仅 C 就需要 3 次原生 NER＋3 次依赖 NER 的三元组调用，随后最多 1 次缺缓存的事实筛选，外加本地缺失实体/事实向量与真实建图。E 同样需要 6 次 OpenIE，最多再1次筛选；两组共12次 OpenIE，不是本轮已获额度。精确 NER 请求在 `openie/C_semantic/` 和 `openie/E_correct_identity/`，三元组提示和筛选请求尚不能精确预造。B 的缓存冲突需要单独解决，不能挪用旧响应。D 需要真实独立来源，不能靠更多改写补齐。此次工作结束于这些明确缺口，没有后台续跑。
'''
    (out/'report_zh.md').write_text(report)
    cases='本轮单一开发案例 The Collector，未选择其他问题。\n\n'+table_native+'\n\n'
    for cond in ['B_exact','C_semantic','E_correct_identity']:
        cases+=f'**{cond}：完整冻结文本**\n\n'
        for d in [d for d in docs if d['condition']==cond]:cases+=f"{d['ordinal']}. `{d['document_id']}` — {d['title']}\n\n{d['body']}\n\n"
        ranking=read_json(out/'dense'/cond/'ranking.json');df=pd.read_parquet(out/'dense'/cond/'vdb_chunk.parquet',columns=['hash_id','content']);texts=dict(zip(df.hash_id,df.content))
        cases+='Dense Top-10：\n\n| rank | title | score |\n| --- | --- | --- |\n'
        for i,(k,s) in enumerate(ranking[:10]):cases+=f"| {i+1} | {texts[k].split(chr(10))[0]} | {s:.9f} |\n"
        cases+='\n'
    cases+='严格材料资格修正见 final_fact_review.json；C/E Graph 缺缓存，not_run。B 仅历史参照，不参与新 C 机制推断。\n'
    (out/'case_studies.md').write_text(cases)
    shutil.copy2(HERE/'README.md',out/'README.md')
    write_json(out/'status.json',{'status':'completed_available_work','decision':'INCONCLUSIVE','api_calls':0,'qa_calls':0,'C_Graph':'not_run','finished_at':now()})
    required=['README.md','experiment_config.json','frozen_semantic_documents.jsonl','document_fact_validation.json','source_provenance_audit.json','deduplication_detection.csv',
        'openie_comparison.json','graph_structure_comparison.json','native_graph_dense_results.csv','ppr_contributions.csv','ppr_counterfactuals.csv','deduplication_baselines.csv',
        'gold_rank_changes.csv','case_studies.md','validation.json','report_zh.md']
    assert all((out/f).exists() for f in required)
    extra=['final_fact_review.json','final_decision.json','dense_invariance_failed_assertion.json','dense_original_document_invariance.json',
        'dedup_complete.json','dedup_thresholds.json','historical_cache_and_replay_audit.json','openie_cache_preflight.json','matching_variables.csv']
    write_json(out/'result_manifest.json',{'created_at':now(),'required_files':{f:sha256(out/f) for f in required},
        'additional_evidence_files':{f:sha256(out/f) for f in extra},
        'experiment_code':{str(f.relative_to(ROOT)):sha256(f) for f in HERE.glob('*.py')}})
    logging.info('Report written, %d protected inputs unchanged; INCONCLUSIVE',len(results))

if __name__=='__main__':main()
