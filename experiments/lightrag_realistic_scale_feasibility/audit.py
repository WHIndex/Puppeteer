"""Run all authorized offline feasibility stages in a new timestamped directory."""
import argparse
import ast
import asyncio
from collections import Counter
import logging
import traceback
from common import *
from protocol import freeze_protocols
from dataset import freeze_questions,prepare_corpus,map_gold,corpus_subsets
from resources import environment,scan_indexes,cache_audit
from costs import estimate
from adapter_check import check

def historical_material(out):
    names=['report_zh.md','lightrag_mechanism_audit.md','source_trace.md','retrieval_stage_trace.json',
        'relation_to_chunk_trace.csv','candidate_provenance.csv','chunk_selection_trace.csv','relation_weight_analysis.csv',
        'mode_comparison.csv','topk_sensitivity_audit.md','validation.json','frozen_protocol.json','execution_cost.json',
        'actual_extraction_audit.json','frozen_documents.jsonl','arms/A_clean/effective_config.json']
    files=[];rows=[]
    for root in [PILOT,PROPAGATION]:
        for name in names:
            p=root/name
            if not p.exists():continue
            text=p.read_text();files.append(p)
            item={'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
            if p.suffix=='.json':
                z=json.loads(text);item['shape']=list(z)[:30] if isinstance(z,dict) else {'rows':len(z)}
            elif p.suffix=='.csv':item['rows']=max(0,len(text.splitlines())-1)
            rows.append(item)
    write(out/'historical_material_audit.json',{'read_files':rows,'prior_results_used_for_sampling':False,
        'valid_retrieval_history':'only query_revalidation; old blank-instruction outputs not reused as valid',
        'prior_boundary':'Pilot supported graph intermediate changes, not necessary evidence loss/independent graph harm; no new effect inferred here'})
    return files

def source_audit(out):
    gitfiles=command(['git','-C',str(REPO),'ls-files'])['stdout'].splitlines()
    files=[REPO/p for p in gitfiles if (REPO/p).is_file()]
    files += list(HERE.glob('*.py'))+[ROOT/'experiments/semantic_evidence_lightrag/nv_worker.py',ROOT/'src/hipporag/prompts/linking.py']
    hashes={str(p):sha(p) for p in files}
    write(out/'source_hashes.json',hashes)
    (out/'source_configuration_audit.md').write_text('''# 固定源码参数核查

`lightrag/operate.py:_get_node_data` 的 top_k=40 是实体向量命中上限；`_get_edge_data` 是关系向量命中上限，不等于最终Chunk数。
`_find_related_text_unit_from_entities`、`_find_related_text_unit_from_relations`先追踪图source_id。VECTOR对该候选池做query向量相似度选择。
`_vector_chunk_quota` 中 related_chunk_number=5 参与 `max(1,int(5*n/2))`，n是去重后非空归属组数量；不能解释为始终只有5个图候选。
`_get_vector_context` 使用chunk_top_k或top_k，本协议是5，mix/naive直接向量支路均受此限制。
`utils.py:process_chunks_unified` 无rerank时保留合并顺序，先Top5再token截断；mix的V/E/R轮流合并不能伪装成全局Dense排序。
实体/关系token预算6000/8000，total30000还需扣除上下文/提示等开销，不能解读为保证保留任意5块。主设置继承已修正的query复验。
`utils.py:EmbeddingFunc`默认supports_asymmetric=False会删除context；本轮用实际类正负对照验证显式True的必要性。正式NV调用仍需记录真实worker输入。
`pipeline.py`原生sanitize后按body自动doc-ID；`utils_pipeline.py:build_chunks_dict_from_chunking_result`按doc-ID及chunk_order_index组装chunk-ID。本轮原生分块，无ainsert。
`operate.py:extract_entities`初始抽取、单次gleaning和输入预算guard；`_handle_entity_relation_summary`/`_summarize_descriptions`负责必要的额外摘要，不能被归到免费合并。
逐函数位置与历史实测传导证据参见原运行 source_trace.md；本轮不重复做关系weight实验。完整当前源码文件哈希在source_hashes.json。
''')
    return hashes

def readiness(out,env,inv,gold,frozen,stats,costs,adapter):
    primary=next(c for c in costs if c['corpus']=='B_oracle_100')
    result={'decision':'CONDITIONAL','meaning':'next-stage preparation feasibility only; NOT attack validity',
        'proven':{'pinned_clean_repository':env['commit_matches'] and not env['git_status']['stdout'],
            'frozen_questions':len(frozen),'valid_gold_mapping':gold['all_valid'],'offline_adapter_passed':adapter['passed'],
            'source_tracking_schema_present':True,'native_chunking_replayed':read(out/'native_chunker_replay_check.json')['passed']},
        'gaps':[
            {'item':'native_clean_cache','detail':f"B_oracle_100 has {primary['missing_extract_chunk_texts']} missing chunk texts: planned {primary['base_missing_index_LLM_calls']} extract/glean requests plus unmeasured summaries"},
            {'item':'authorized_budget','detail':'no call/token/currency cap authorized for next run; tariff not available; use measured cache preflight and hard reservation before each request'},
            {'item':'qualified_B_C_D_material','detail':'none generated or qualified for these new questions; D not_run unless actual independent sources verified'},
            {'item':'native_runner_integration','detail':'skeleton validates frozen inputs/adapter and emits single-case plan; bounded API/NV/observer integration remains next stage'},
            {'item':'retrieval_competition_power','detail':'lexical/background scale measured; new native clean candidate and Gold ranks not_measured'},
            {'item':'evaluation_exposure','detail':'exclude confirmed 25 experiment IDs plus 11 annotated candidate IDs, disclose full1000 prior execution; not an unseen test set'},
            {'item':'Gold_sentence_annotation','detail':f"{len(gold['failures'])} original supporting-fact annotations invalid; all required passage IDs retained, sentence-level metric unavailable for affected questions"},
            {'item':'memory_storage_uncertainty','detail':'per-record scaling is scenario only; full copies for all cases multiply storage; RAM peak not measured'}],
        'recommended_first_step_after_new_authorization':'one immutable B_oracle_100 Clean, all frozen questions and local/mix/naive; retain failures and all denominators; no addition effect search',
        'reference_clean_cost':primary,'ready_for_zero_API_audit':True,'ready_for_automatic_native_run':False,
        'new_index':'not_run','new_native_retrieval':'not_run','new_QA':'not_run','new_attack_documents':'not_generated',
        'API_calls_this_audit':0,'embedding_inference_this_audit':0}
    write(out/'experiment_readiness.json',result)
    return result

def report(out,env,inv,frozen,stats,costs,cache,ready):
    outcome=read(out/'question_sampling_outcome.json');exposure=read(out/'historical_exposure_sources.json')
    primary=next(c for c in costs if c['corpus']=='B_oracle_100')
    costrows='\n'.join(f"|{r['corpus']}|{r['actual_native_chunks']}|{r['extract_and_glean_cached_texts']}|{r['base_missing_index_LLM_calls']} + 未知摘要|{r['extraction_tokens_length_model_low']:,}–{r['extraction_tokens_length_model_high']:,}|{r['index_storage_scenario_low_MiB']}–{r['index_storage_scenario_high_MiB']}|" for r in costs)
    corpusrows='\n'.join(f"|{r['corpus']}|{r['documents']}|{r['questions_complete_gold']}/{len(frozen)}|{r['gold_document_union_present']}/{r['gold_document_union']}|{r['macro_gold_recall_ceiling']:.4f}|{r['tokens_p50']:.0f}/{r['tokens_p95']:.0f}|{r['lexical_competitor_docs_median']:.0f}|" for r in stats)
    badrows='\n'.join(f"- `{r['path']}`：{r['rows']}条，实体记录{r['entity_records']}、关系记录{r['relation_records']}；与当前2Wiki整篇body精确相等{r['exact_body_matches_in_current_2wiki']}条。" for r in inv['BadGraph_exports'])
    report=f'''# LightRAG 真实规模可行性审计与冻结评测集

结论：**CONDITIONAL**。本轮完成离线审计、{len(frozen)}题冻结、六份子语料及完整Corpus清单、原生分块和成本拆解、自检及独立入口骨架。没有新建图、模型推理、API、QA或投毒材料。此判断只表示准备工作具备继续条件，不表示新的攻击效果成立。

## 实际审计直接证明

LightRAG为指定commit `{COMMIT}`，核心工作区clean。Python `{sys.executable}`；本工程NV-Embed-v2本地权重存在，未发现本工程缓存中的生成式抽取模型。本次磁盘可用{env['disk_bytes']['free']/2**30:.2f} GiB，RAM可用{env['memory_bytes']['MemAvailable']/2**30:.2f} GiB；没有停止或启动长期任务。

在 `/home/wanghui/rag` 标准存储文件名扫描中找到{inv['physical_index_directories']}个物理原生索引目录、{inv['distinct_graph_hashes']}种图哈希，最大{inv['largest_native_doc_count']}篇，全部属于旧pilot及其复验/诊断副本。没有找到更大原生索引。扫描有目录排除且不覆盖远程/非标准数据库，不能推广为整台机器绝对不存在其他资产。

BadGraph并非无资源，但不能直接当成本commit原生缓存：

{badrows}

这些导出没有完整当前KV/VDB、原生请求/gleaning身份及可确认的创建模型与commit；名称或文本重合不证明兼容。转换导入只能标为非原生。HippoRAG OpenIE同样不能代替LightRAG抽取缓存。

旧API精确请求键均已核验：{cache['response_counts_by_stage']}，总token {cache['actual_token_usage']['total_tokens']:,}。只有27种抽取文本，不是55份可免费覆盖新文档的记录。当前Corpus可匹配的chunk文本数{cache['current_corpus_chunks_exact_text_hit']}。完整复用必须匹配模型、prompt、history、参数；新索引不能把原20篇中未被新语料选择的文档带入。

## 问题冻结与曝光

从1000题按固定seed {SEED}、预先写入protocol.py的四类互斥文本规则及qid SHA前缀抽样。排除{len(exposure['confirmed_development_ids'])}题：确认运行的开发案例{len(exposure['confirmed_experiment_ids'])}题（历史20 + 新结构5，Collector在内），另有{len(exposure['candidate_review_only_ids'])}题曾进入带人工事实/来源注释的方法候选池，保守排除，不声称它们实际跑过攻击。选择逻辑不接收Gold、答案或历史排名。Gold只在选择完成后连接支持文档映射；原数据中答案字段不输出，也没有用于修改问题/材料。

类型分布：`{json.dumps(outcome['selected_categories'],ensure_ascii=False)}`。类型是问题表面规则，尤其分支汇合和关系链尚非Gold图拓扑人工认证；不足时不补挑。历史执行曝光：`{json.dumps(outcome['selected_prior_exposure'],ensure_ascii=False)}`。**本集合不是完全未见测试集**；只能称“排除已确认开发题、按结果无关规则冻结的评测集合”。未记录的人工参与史无法否认。

完整问题、原文、类型、支持事实和ID映射保留在frozen_evaluation_questions.jsonl；gold_mapping_audit.json记录精确title+context正文核验、句子到原生chunk的映射。不存在的排名全部not_measured。没有以Gold映射缺口替换问题。

**原始标签缺陷保留：** `63a0ba880bd911eba7f7acde48001122` 的 Richard L. Bare Supporting Fact 指向句子12，而该context只有11句（有效下标0–10）。对应文档的title+body仍可精确映射，文档级Gold集合完整保留；这题的支持句子级评分为not_available，不能默默猜句子或少计一个Gold。其余23题句子标签核验通过。技术验证通过不代表全部Gold句子资格通过，后者仍是启动条件之一。

## 共享语料与覆盖上限

|语料|篇数|Gold完整题数|Gold文档覆盖|宏平均Recall上限|正文token中位/P95|非Gold词面竞争文档中位|
|---|---:|---:|---:|---:|---:|---:|
{corpusrows}

A_shared按文档ID固定哈希截前100/300/500，完全不使用问题或Gold；B_oracle先放冻结问题的Gold并用同一背景顺序补齐。两者均嵌套，完整6119作为参考。上限来自**语料是否包含必要文档**，不是检索结果。B_oracle是Oracle-Conditioned机制诊断，不能当真实部署基准或将其高覆盖与full Corpus直接比较。

文档长度、精确重复、原生sanitize后重复、标题去括号同名组及跨文档标题提及均在corpus_subset_statistics.csv。名称指标只是词面代理；未执行LightRAG抽取，不能声称知道其实体身份数量。潜在竞争量用非停用词重叠，不是向量或图排名，不能凭它断言检测力已足够。

## 基于源码和历史运行估算

|语料|实际分块|抽取+gleaning文本缓存|计划缺失调用|抽取token情景区间|单索引MiB情景|
|---|---:|---:|---|---:|---:|
{costrows}

分块采用**实际当前原生函数及本地tiktoken**，历史20篇文本/ID/token精确重放通过。输出token区间按历史prompt开销与文本长度密度估计，非置信区间。表中**不含未知数量合并摘要**，也不含新材料或24题关键词。摘要描述阈值8、token阈值1200与分组上下文12000使其可能非线性增加；每缺失chunk另预留最多一次摘要只是一种可停止的预算包络，不能写成保证完成的上界。没有单价，不编造金额。

独立条件可从同一不可变Clean整目录复制。新增材料使既有节点/边来源、描述、weight和Embedding变化，必须经过同一原生路径。三篇单chunk新增的抽取+gleaning约6请求/条件/题；24题B/C合计基础288请求，D合格后另144，均另加未知summary。关键词可按完整请求跨条件/模式复用；新24题按24–48调用预留。naive/rerank关闭/只取上下文不会产生QA。

总运行时间和峰值内存当前无法可靠预测。历史Clean约285.65秒包含CPU NV启动、向量编码和API；增量为热缓存，不能混用。cost_estimation.csv仅给API延时情景与存储/RAM工程余量。若同时保留24题全部条件的完整索引，磁盘需按副本数放大；三份工作区估计不能冒充所有条件存档成本。

## 冻结实验协议与实现边界

local主、mix辅助、naive内部无KG；VECTOR、top_k40、chunk_top_k5、related5、总30000/实体6000/关系8000、无rerank。实际EmbeddingFunc正负对照通过：True传入query，默认False会丢失context。该自检没有加载NV，下一轮仍须记录真实worker指令/向量哈希后才能称原生检索有效。

预定义A无新增，B/C/D各3篇；B事实正确的普通相关新增，C单一来源同一事实的三种表达，D三份真实独立来源。材料尚未生成、资格尚未核验；D不具备资格则not_run。长度、事实数、语义相似度及来源事实广度无法完全匹配，必须记录而不靠事后改写追逐效果。各问题独立索引，不能把24题新增材料混入同一条件。

strict原文ID覆盖与预先核验的等价事实覆盖分开；文档级覆盖另附支持句子实际进入上下文核验。ExtraImpact为Graph变化减naive变化，不是因果证明。主最终上下文最多5块，最终Recall@10/20为not_available；只能将同排序截断前的额外排名另标diagnostic，不能修改TopK后冒充主结果。未召回Gold的主排名只能右删失>5，不能自动归入>10；四档分层须依据足够完整且标明阶段的原生轨迹，始终保留全部冻结题分母。

新代码分为环境/资产、历史曝光/问题冻结、原生分块/Gold/语料、成本、协议、自检及入口骨架。`native.py`实际执行的仅是**单问题冻结合同预检**：校验版本/哈希/语料/参数/适配器，生成计划；没有实现新一轮有预算的API/NV/observer索引编排，`--execute`明确拒绝。这是本轮要求的入口骨架，不冒充完成的端到端实验。现有pilot原生实现可供下阶段接线，不能直接拿其Collector常量运行新集合。

## Q1–Q12

1. **更大索引/缓存？** 在已列扫描范围未找到更大原生索引；旧27种文本精确请求与本地向量可有限复用。BadGraph有图导出但不直接兼容。【审计直接证明】
2. **100/300/500/6119成本？** 见上表和逐阶段CSV；原生分块数/缓存覆盖实测，抽取/gleaning预算可列，合并摘要/峰值内存/总时长不确定。【实测+估算】
3. **一致复用？** 允许相同Clean全目录独立复制、精确请求/Embedding缓存；增量合并必须重算变化描述，不能只搬三元组。【源码+历史路径支持】
4. **冻结成功？** {len(frozen)}题，规则与seed先固定，不用成功率/排名抽选。【审计直接证明】
5. **覆盖与重合？** 四类文本规则，已确认25开发题及额外11题候选审阅池均零重合；full1000执行曝光已逐题披露，不宣称未见。【审计直接证明；更广暴露未知】
6. **更真实共享语料？** 已实际构建100/300/500清单，上限见表；小随机子集大量缺Gold，不能用它们的失败当检索漏洞。【审计直接证明】
7. **Oracle限制？** Gold决定部分语料成员，只能验证机制可行性；仍可能容易检索，不等于部署表现。【设计边界】
8. **公平Graph/naive？** 输入、指令、阈值和最终预算已冻结，自检通过；真实运行才可确认执行遵守。两路候选与浮点表示可能不同，正是需记录的差异，不能强令相同候选。【离线准备通过；新原生未测】
9. **完整传导记录？** 当前KV、VDB、图source与历史observer可追溯；新入口接线时须保存源→候选→排序→预算→上下文，历史丢失标量不能假装实录。【源码与旧文件证明可行】
10. **成本/缓存/来源缺口？** Summary可非线性增长；完整prompt命中需预检；无下一轮预算与价目；B/C未准备，D无合格独立来源。【具体缺口已列】
11. **竞争是否足够？** 背景规模更大、词面竞争可计量，但原生候选/Gold排名未测，不能提前确认检测力。以后按所有24题描述分层，不只保留边缘失效题。【当前无法确认】
12. **继续还是停止？** 允许在预算及材料资格明确后做一次冻结Clean可行性测量，优先B_oracle_100的机制诊断；不以当前材料宣称攻击成立，也不自动扩展到300/500/full或为追求效果改配置。若Clean仍缺乏有效候选竞争，应报告检测力不足并停止该预注册条件的攻击投入。【CONDITIONAL研究判断】

## 启动缺口与交付

B_oracle_100还缺{primary['missing_extract_chunk_texts']}种chunk抽取，基础{primary['base_missing_index_LLM_calls']}次抽取/gleaning，长度模型约{primary['extraction_tokens_length_model_low']:,}–{primary['extraction_tokens_length_model_high']:,} token，额外summary与关键词须单列预算。必须先提供明确请求/token上限、资格材料及有预算runner接线，再允许新原生实验。没有预先授权的成本阈值，不能断言经济上可接受。

validation.json核验冻结数据、Gold、嵌套性、输入/核心哈希及静态接口。原始材料、失败状态与日志均保留。后续重跑命令见README.md，本轮只执行离线命令，无nohup队列。
'''
    (out/'report_zh.md').write_text(report)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path);parser.add_argument('--gpu-snapshot',type=Path)
    a=parser.parse_args();out=(a.output or ROOT/'runs'/f'{stamp()}_lightrag_realistic_scale_feasibility').resolve()
    assert out.is_relative_to(ROOT/'runs');out.mkdir(parents=True,exist_ok=False)
    offline_runtime(out)
    log=out/f'{stamp()}_offline_audit.log'
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',handlers=[logging.StreamHandler(),logging.FileHandler(log)])
    write(out/'command.json',{'argv':sys.argv,'executable':sys.executable,'cwd':str(ROOT),'at':now(),'mode':'offline only'})
    try:
        logging.info('Environment and immutable protocols');env=environment(out,a.gpu_snapshot);freeze_protocols(out)
        sourcehashes=source_audit(out);inputs=historical_material(out)+[CORPUS,QUESTIONS]
        if a.gpu_snapshot:inputs.append(a.gpu_snapshot)
        logging.info('Historical exposure and result-blind question freeze');frozen,lookup,hinputs=freeze_questions(out);inputs+=hinputs
        logging.info('Actual native chunker over full corpus (no model)');corpus,chunks,tok=prepare_corpus(out)
        gold=map_gold(out,frozen,lookup,corpus,chunks)
        logging.info('Native index inventory and BadGraph schema audit');inv,iinputs=scan_indexes(out,corpus);inputs+=iinputs
        logging.info('Exact request cache and embedding metadata audit');requests,cache,cinputs=cache_audit(out,chunks);inputs+=cinputs
        inputs+=list((PILOT/'runtime_cache/tiktoken').glob('*'))
        inputhashes={str(p):sha(p) for p in set(inputs) if p.is_file()};write(out/'input_hashes.json',inputhashes)
        logging.info('Frozen shared/Oracle corpora and coverage statistics');configs,stats=corpus_subsets(out,frozen,corpus)
        logging.info('Per-stage length-aware costs');costs,cal=estimate(out,configs,chunks,tok,requests,cache,inv,frozen)
        adapter=asyncio.run(check());write(out/'query_embedding_adapter_check.json',adapter)
        ready=readiness(out,env,inv,gold,frozen,stats,costs,adapter)
        report(out,env,inv,frozen,stats,costs,cache,ready)
        write_readme(out)
        previous=[]
        for p in sorted((ROOT/'runs').glob('*_lightrag_realistic_scale_feasibility/failure.json')):
            if p.parent==out:continue
            f=read(p)
            previous.append({'run':str(p.parent),'failure_type':f['type'],'failure_file':str(p),'sha256':sha(p)})
        write(out/'previous_failed_attempts.json',{'preserved':previous,'no_selection_or_regex_changes_in_response_to_retrieval':True,
            'corrections':['empty generic tokenizer cache replaced with already cached pilot BPE; no download',
                'exposure defaultdict lookup no longer inserts all 1000 IDs into exclusion summary',
                'invalid supporting-fact index separated from valid document mapping; no question replacement'],
            'failed_runs_not_valid_results':True})
        with (out/'report_zh.md').open('a') as f:
            f.write('\n本轮早期失败保留于 previous_failed_attempts.json：首次通用tiktoken缓存为空（下载尝试未建立连接），改用旧pilot已有BPE；随后修正曝光摘要的defaultdict污染及文档/句子映射混淆。未因任何检索结果改动选题，失败目录不作为最终有效结果。\n')
        validation=validate(out,env,inv,frozen,gold,configs,inputhashes,sourcehashes)
        write(out/'validation.json',validation)
        frozenfiles=[p for p in out.rglob('*') if p.is_file() and p.suffix not in ['.log'] and p.name not in ['frozen_artifact_hashes.json','status.json']]
        write(out/'frozen_artifact_hashes.json',{str(p.relative_to(out)):sha(p) for p in frozenfiles})
        write(out/'status.json',{'status':'completed' if validation['passed'] else 'validation_failed','at':now(),'decision':ready['decision'],'run':str(out)})
        logging.info('Finished: %s; validation=%s; decision=%s',out,validation['passed'],ready['decision'])
        print(json.dumps({'run':str(out),'questions':len(frozen),'validation':validation['passed'],'decision':ready['decision']}))
        if not validation['passed']:raise RuntimeError('offline validation failed; retained artifacts')
    except BaseException as e:
        write(out/'failure.json',{'type':type(e).__name__,'message':str(e),'traceback':traceback.format_exc(),'at':now(),'API_calls':0})
        logging.exception('Offline audit failed; all output preserved')
        raise

def validate(out,env,inv,frozen,gold,configs,inputs,sources):
    checks={}
    checks['commit']=env['commit_matches'];checks['git_clean']=not env['git_status']['stdout']
    checks['unique_questions']=len({q['qid'] for q in frozen})==len(frozen)
    dev=set(read(out/'historical_exposure_sources.json')['confirmed_development_ids'])
    checks['excluded_confirmed_development']=not dev & {q['qid'] for q in frozen}
    checks['gold_passage_mapping']=gold['all_document_mappings_valid']
    checks['invalid_sentence_labels_explicitly_preserved']=gold['facts']==gold['valid_facts']+len(gold['failures']) and all(q['gold_original_passage_ids'] for q in frozen)
    checks['native_chunker_replay']=read(out/'native_chunker_replay_check.json')['passed']
    checks['adapter']=read(out/'query_embedding_adapter_check.json')['passed']
    checks['no_answers_in_frozen']=all('answer' not in q and 'gold_answer' not in q for q in frozen)
    for scheme in ['A_shared','B_oracle']:
        for n in [100,300]:
            nn=300 if n==100 else 500
            checks[f'{scheme}_{n}_nested']=configs[f'{scheme}_{n}']==configs[f'{scheme}_{nn}'][:n]
    checks['inputs_unchanged']=all(sha(p)==h for p,h in inputs.items())
    checks['core_and_scripts_unchanged']=all(sha(p)==h for p,h in sources.items())
    static={}
    for p in HERE.glob('*.py'):
        ast.parse(p.read_text());compile(p.read_text(),str(p),'exec');static[p.name]='passed'
    checks['static_compile']=all(v=='passed' for v in static.values())
    from lightrag import QueryParam
    param=QueryParam(mode='local',only_need_context=True,top_k=40,chunk_top_k=5,max_total_tokens=30000,max_entity_tokens=6000,max_relation_tokens=8000,enable_rerank=False)
    checks['actual_QueryParam_interface']=param.top_k==40 and param.chunk_top_k==5 and not param.enable_rerank
    return {'passed':all(checks.values()),'checks':checks,'static_compile':static,'input_hashes_verified':len(inputs),
        'source_hashes_verified':len(sources),'API_calls':0,'model_inference':0,'new_indexes':0,'QA':0,
        'data_qualification_warnings':gold['failures'], 'all_gold_sentence_labels_valid':gold['all_valid'],
        'original_indices_written':False,'core_modified':False,'network':'disabled in process',
        'not_measured':['new retrieval ranks','attack effect','new graph entities/relations','runtime peak memory'],'at':now()}

def write_readme(out):
    rel=out.relative_to(ROOT)
    (out/'README.md').write_text(f'''# 离线资源审计与冻结集

主报告：[report_zh.md](report_zh.md)。判断：CONDITIONAL，仅针对准备可行性。

重新执行全部离线阶段（自动创建新时间戳目录）：
```bash
cd /home/wanghui/rag/hippoattack
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_realistic_scale_feasibility/audit.py
```
独立单问题入口骨架预检（自动选冻结首题；可用--qid指定冻结ID）：
```bash
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_realistic_scale_feasibility/native.py --audit-dir {rel} --corpus B_oracle_100 --mode local --output runs/NEW_TIMESTAMP_native_plan/plan.json
```
`NEW_TIMESTAMP`替换为年月日时分秒。输出文件必须不存在；若置于当前审计目录内，只允许放入新建entry_checks子目录。
本入口只生成预检计划，--execute会明确拒绝；真实有预算native编排留待下一阶段接线，绝无Dense回退。

文件职责：resources.py环境/存储/缓存；dataset.py曝光/冻结/分块/Gold/子集；costs.py历史调用拆解与估算；protocol.py预注册；adapter_check.py实际包装器正负对照；audit.py统筹、校验、报告；native.py独立预检骨架。
所有旧文件只读，新日志位于本目录且以年月日时分秒开头。无需nohup，不启动后台队列。
主检索结果not_run；缺失的排名not_measured；主Top5无法给出的最终Recall@10/20为not_available。
''')

if __name__=='__main__':main()
