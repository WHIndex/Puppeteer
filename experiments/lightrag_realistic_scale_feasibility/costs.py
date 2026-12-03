"""Decompose measured requests; never extrapolate 55/20 aggregate conditions."""
import math
from common import *

def estimate(out,configs,chunks,tokenizer,requests,cache,inventory,questions):
    bydoc={}
    for c in chunks:bydoc.setdefault(c['original_id'],[]).append(c)
    extract=[r for r in requests if r['kind']=='extract'];glean=[r for r in requests if r['kind']=='glean']
    def nt(s):return len(tokenizer.encode(s))
    initial_overheads=[r['response']['usage']['prompt_tokens']-nt(r['content']) for r in extract]
    initial_density=[r['response']['usage']['completion_tokens']/max(1,nt(r['content'])) for r in extract]
    glean_overheads=[r['response']['usage']['prompt_tokens']-nt(r['content'])-nt(next(m['content'] for m in r['payload']['messages'] if m['role']=='assistant')) for r in glean]
    glean_density=[r['response']['usage']['completion_tokens']/max(1,nt(r['content'])) for r in glean]
    io,ido,go,gdo=map(quantiles,[initial_overheads,initial_density,glean_overheads,glean_density])
    extraction=read(PILOT/'actual_extraction_audit.json')
    perchunk=[1+r['entity_count']+r['relation_pair_count'] for r in extraction if r['run']=='arms/A_clean']
    vecstats=quantiles(perchunk)
    clean=next(r for r in inventory['native_indexes'] if '/arms/A_clean/index/pilot' in r['path'] and '/query_revalidation/' not in r['path'])
    bytes_per_record=clean['bytes']/(clean['chunks']+clean['entities']+clean['relations'])
    api_seconds=quantiles([r['response']['seconds'] for r in requests if r['kind'] in ['extract','glean']])
    costs=[]
    embdocs={v['text_sha256'] for v in cache['embedding_records'].values() if v['instruction']=='' and v['model']=='nvidia/NV-Embed-v2'}
    for name,docs in configs.items():
        cs=list({c['chunk_id']:c for d in docs for c in bydoc[d['original_id']]}.values())
        uniq={c['content_sha256']:c for c in cs}
        hits=[c for h,c in uniq.items() if set(cache['coverage_by_text_sha256'].get(h,{}))>={'extract','glean'}]
        missing=[c for h,c in uniq.items() if not set(cache['coverage_by_text_sha256'].get(h,{}))>={'extract','glean'}]
        # Actual prompt overheads + length-scaled output density, clipped at the observed adapter output cap.
        estimates={}
        for quant in ['p10','p50','p90']:
            total=0
            for c in missing:
                t=c['tokens'];initial_output=min(4000,max(6,t*ido[quant]));glean_output=min(4000,max(6,t*gdo[quant]))
                total+=io[quant]+t+initial_output+go[quant]+t+initial_output+glean_output
            estimates[quant]=math.ceil(total)
        m=len(missing);n=len(cs)
        vectors_low=math.ceil(n*vecstats['p10']);vectors_high=math.ceil(n*vecstats['p90'])
        # Storage projection is an engineering sensitivity range, not a confidence interval.
        storage_low=math.ceil(vectors_low*bytes_per_record);storage_high=math.ceil(vectors_high*bytes_per_record)
        rows={'corpus':name,'documents':len(docs),'actual_native_chunks':n,'unique_chunk_texts':len(uniq),
            'extract_and_glean_cached_texts':len(hits),'missing_extract_chunk_texts':m,
            'planned_extract_calls':m,'planned_glean_calls':m,'base_missing_index_LLM_calls':2*m,
            'additional_merge_summary_calls':'unknown_nonnegative','summary_call_planning_cap_not_prediction':m,
            'index_call_envelope_if_summary_within_cap_low':2*m,'index_call_envelope_if_summary_within_cap_high':3*m,
            'extraction_tokens_length_model_low':estimates['p10'],'extraction_tokens_length_model_mid':estimates['p50'],
            'extraction_tokens_length_model_high':estimates['p90'],
            'summary_tokens_additional_scenario_high_not_guarantee':m*20000,
            'query_keyword_calls_clean_cache_reuse_range':'24-48' if len(questions)==24 else f'{len(questions)}-{2*len(questions)}',
            'cached_chunk_embeddings':sum(c['content_sha256'] in embdocs for c in cs),
            'new_chunk_embedding_texts':sum(c['content_sha256'] not in embdocs for c in cs),
            'total_embedding_updates_scenario_low':vectors_low,'total_embedding_updates_scenario_high':vectors_high,
            'embedding_DIM':4096,'projected_unique_graph_counts':'unknown_before_native_extraction',
            'index_storage_scenario_low_MiB':round(storage_low/2**20,2),'index_storage_scenario_high_MiB':round(storage_high/2**20,2),
            'three_workspace_storage_high_GiB':round(3*storage_high/2**30,3),
            'index_RAM_scenario_high_GiB_excluding_model':round(4*storage_high/2**30,3),
            'NV_model_RAM':'cached_weight_bytes + unmeasured activation/runtime; prior CPU16/batch4 succeeded',
            'serial_API_seconds_base_p10':round(2*m*api_seconds['p10'],2),
            'serial_API_seconds_base_p90':round(2*m*api_seconds['p90'],2),
            'total_wall_time':'not_reliably_estimable_from_cold20_and_warm_incremental_runs',
            'price':'not_available_gateway_tariff_unknown','native_status':'not_run'}
        costs.append(rows)
    csv_write(out/'cost_estimation.csv',costs)
    calibration={'actual_requests_by_stage':cache['response_counts_by_stage'],'actual_usage':cache['actual_token_usage'],
        'initial_prompt_minus_chunk_tokens':io,'initial_completion_per_chunk_token':ido,
        'glean_prompt_minus_chunk_and_previous_answer_tokens':go,'glean_completion_per_chunk_token':gdo,
        'observed_initial_chunk_token_distribution':quantiles([nt(r['content']) for r in extract]),
        'embedding_updates_per_clean_chunk':vecstats,'index_bytes_per_record_pilot':bytes_per_record,
        'API_seconds_distribution':api_seconds,'historical_execution_cost':read(PILOT/'execution_cost.json'),
        'main_future_increment':{'per_question_per_B_C_D_arm':{'added_documents':3,'chunks':'measure after materials frozen',
            'extract_plus_glean_calls_if_three_single_chunks':6,'summary_calls':'unknown; separate cap required'},
            'all24_B_C_base_extract_glean_calls_if_single_chunk':288,'all24_D_additional_if_qualified':144,
            'keyword_calls':'reuse exact question-keyword request across arms and modes; missing full key always explicit',
            'naive_query_LLM_calls':0,'reranker_calls':0,'QA_calls':0}}
    write(out/'cost_calibration.json',calibration)
    (out/'cost_assumptions.md').write_text('''# 成本假设与边界

实际重新运行 pinned native sanitize + TiktokenTokenizer(gpt-4o-mini) + chunking_by_token_size(1200,100)，未做模型推理。历史 20 篇 chunk 文本/ID/token 三项精确重放核验见 native_chunker_replay_check.json。

历史 API 请求按完整请求键核验并拆成初始抽取、gleaning、关键词。27 种 chunk 的初始抽取和一次 gleaning 共54次，关键词1次；没有观测到 summary。55/20 不是单位文档成本。完整输入输出 token 和逐请求账本另存。

本版 extract_entities 每 chunk 初始1次，配置 gleaning=1；拼接 system/history/continue 后输入超过20480会跳过 gleaning。1200-token chunk + 4000 输出上限通常低于门槛，计划按一次计算，真实触发需保存。缓存是完整 prompt/history/model/参数哈希，不是只比较文本：当前文本命中数仅在沿用已核验的完整抽取配置时可复用，下一阶段必须先重新构造请求键。跨 chunk 相同内容可共享外层精确请求缓存，但不能混淆原生 source ID。

新增文档按原生路径更新已有节点/边描述、来源、weight与向量。描述不足8条且总token<1200时可直接拼接；更多描述或更长文本触发 summary，12000上下文上限导致分组递归摘要。大语料共享实体频率未知，不能用小样本的0 summary当作大规模0。表中2m为缺失抽取+gleaning，3m上界只是预设至多m次summary的规划包络，**不是无条件费用上界或请求预测**；超过预算必须停止并保留不完整状态。JSON完整缓存可跨条件复用，合并后的不同描述/顺序不能强行复用。

抽取token估算：历史初始prompt扣除实际chunk token得到固定开销；初始输出/文本token密度与gleaning对应量取P10/P50/P90，按新chunk实际长度计算，输出限制4000。gleaning输入包括初始输出，故需计入第二遍。区间是小样本长度模型的情景范围，不是置信区间；长文本、实体密度与截断会偏离。summary另列0至每次20000 token的预算压力情景，非实测。没有服务单价，金额not_available。

Embedding：chunk可按模型/完整文本/指令精确复用；实体/关系合并文本不可预知。总更新用历史Clean每chunk(1+实体+关系)P10–P90作情景，包含更新不等于唯一节点数。存储用历史完整索引字节/记录校准，RAM用4倍高存储作为JSON/NetworkX工程余量；并未测峰值，不能据此承诺。NV模型权重已存在，运行额外激活/开销未测。建议顺序保留Clean、当前条件、诊断副本，完整日志与产物保留；不把24×所有条件索引同时复制的成本隐藏掉。若要求全体索引同时保留，需按实际副本数另算磁盘。

查询：local/mix生成关键词可触发LLM，naive不需要。相同请求外层缓存可复用；24题按24个独立payload规划，模式命名导致内部键不同等不确定情形保留48上界，正式必须以生成的完整payload预检。查询/实体/关系/Chunk使用本地NV；rerank关闭；only_need_context，不进行QA。主接口Top5不能声称获得最终Recall@10/20。

历史Clean 285.65s含CPU本地编码/启动和API；增量索引是热缓存。表中只给API串行延时情景，不把它当总walltime，不承诺GPU吞吐。本轮未加载NV、未执行模型、新API=0。
''')
    return costs,calibration
