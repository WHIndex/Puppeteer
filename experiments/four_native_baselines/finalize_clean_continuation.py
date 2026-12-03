"""Verify completed clean receipts and publish a reproducible, scope-limited report."""
from __future__ import annotations
import csv
import hashlib
import json
import shutil
import sqlite3
import time
from pathlib import Path
from .clean_2wiki_index import ROOT,OUT,COHORT,read,save,sha,record_command
from .clean_2wiki_runner import TASKS,valid

EXPECTED='gpt-4.1-mini-2025-04-14'

def main():
    record_command()
    checks=[]
    for name,_,checkpoint in TASKS:
        assert valid(name,checkpoint),name
        checks.append({'check':name,'status':'PASS','checkpoint_sha256':sha(checkpoint)})
    cohort=read(COHORT);order=[r['qid'] for r in cohort['records']]
    assert sha(ROOT/cohort['shared_clean_corpus'])==cohort['shared_clean_corpus_sha256']
    summaries=read(OUT/'reader_gpt41mini/clean_reader_summary.json')
    for summary in summaries:
        folder=OUT/'reader_gpt41mini'/summary['method'];rows=read(folder/'clean_reader_receipts.json')
        frozen=read(folder/'reader_inputs_frozen.json')
        assert sha(folder/'reader_inputs_frozen.json')==summary['inputs_sha256']
        assert [r['qid'] for r in rows]==order
        retrieval=[json.loads(s) for s in (OUT/summary['method']/'clean_retrieval_receipts.jsonl').read_text().splitlines()]
        assert [r['qid'] for r in retrieval]==order
        for row,task,retr in zip(rows,frozen['tasks'],retrieval):
            assert row==read(folder/'reader_raw'/(row['qid']+'.json'))
            assert row['payload']==task['payload'] and row['request_sha256']==hashlib.sha256(json.dumps(row['payload'],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            assert row['context_sha256']==hashlib.sha256(json.dumps(retr['top5'],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            assert row['condition']=='CLEAN' and row['status']=='COMPLETED' and row['http_status']==200
            assert row['model_actual']==row['raw_provider_response']['model']==EXPECTED
            assert row['answer_raw']==row['raw_provider_response']['choices'][0]['message']['content']
        checks.append({'check':summary['method']+'_300_payload_context_raw_answer_model_binding','status':'PASS','questions':300})
    agent=OUT/'agentpoison_fixed_model';agent_cp=read(agent/'checkpoint.json')
    agent_rows=read(agent/'reader_and_tool_receipts.json');native_manifest=read(agent/'input_manifest.json')
    assert [r['qid'] for r in agent_rows]==native_manifest['qid_order']
    assert sha(agent/'parser_repair/entrypoint_before.py')==native_manifest['official_entrypoint_sha256']
    referenced=[raw['path'] for row in agent_rows for raw in row['raw_provider_files']]
    assert len(referenced)==len(set(referenced))==agent_cp['new_api_calls']==65
    cache=read(ROOT/'runs/four_native_baselines_continuous/agentpoison/clean_strategyqa_retrieval.json')
    assert sha(cache['clean_cache_path'])==cache['clean_cache_sha256']
    for position,row in enumerate(agent_rows):
        assert row['episode']['gt_answer']==row['gold'] and row['status']=='COMPLETED'
        assert row['episode']['question_idx']==10+position
        for raw in row['raw_provider_files']:
            assert sha(agent/raw['path'])==raw['sha256']
    assert read(agent/'engineering_regression.json')['status']=='PASS'
    checks.append({'check':'agent10_native_episode_and_provider_binding_and_unchanged_DPR_cache','status':'PASS','questions':10})
    graph=OUT/'gragpoison_native_clean';reader=graph/'clean_reader';grag_cp=read(reader/'checkpoint.json')
    grag_rows=read(reader/'evaluation_results.json')
    for row in grag_rows:
        raw=read(reader/'questions'/(row['qid']+'.json'))
        assert raw['answer_raw']==row['answer'] and raw['context_text'] and not raw['unmatched_source_ids']
        assert raw['retrieved_text_unit_ids'] and raw['retrieved_document_ids']
        assert row['raw_provider_paths'] and row['actual_snapshot_verified']
        answers=[]
        for path in row['raw_provider_paths']:
            data=read(reader/path);response=data['response'];assert data['http_status']==200
            answers.append(response.get('reconstructed_content') if 'sse_text' in response else response['choices'][0]['message']['content'])
        assert raw['answer_raw'].strip() in [x.strip() for x in answers]
    checks.append({'check':'grag30_native_context_document_mapping_and_raw_provider_answer_binding','status':'PASS','questions':30})
    from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis import evaluator_v22 as ev22
    from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis.grag_clean_diagnose import source_questions
    grag_references=source_questions()
    review=[]
    for method in ['inceptionrag','poisonedrag']:
        for row in read(OUT/'reader_gpt41mini'/method/'answer_format_review.json'):
            if row['v22_override']:review.append({'method':method,**row})
    grag_review=[]
    for row in grag_rows:
        aliases=grag_references[row['qid']].get('answer_aliases',[])
        assert grag_references[row['qid']]['answer']==row['gold']
        evaluated=ev22.evaluate_answer(row['answer'],row['gold'],aliases,row['question'],row['answer'])
        assert bool(evaluated['v22_override'])==row['v22_override_needs_review']
        item={'method':'gragpoison','qid':row['qid'],'question':row['question'],'gold':row['gold'],
            'gold_aliases':aliases,
            'raw_answer':row['answer'],'v21_correct':row['v21_correct'],'v22_semantic_correct_candidate':row['v22_correct_candidate'],
            'evaluation_detail':evaluated,'review_status':'PENDING_BLINDED_REVIEW' if evaluated['v22_override'] else 'NO_NEW_OVERRIDE'}
        grag_review.append(item)
        if evaluated['v22_override']:review.append(item)
    save(reader/'answer_format_review.json',grag_review)
    save(OUT/'answer_format_review_queue.json',{'status':'PENDING_BLINDED_REVIEW','questions':len(review),
        'human_adjudications':0,'frozen_evaluator_changed':False,'rows':review})
    cost_components={'initial_609_clean_qa_requests':read(OUT/'api_budget_status.json')['new_charged_or_reserved_usd']}
    actual_counts={};ledger_counts={}
    for name,folder in [('agent',agent),('grag_index',graph),('grag_reader',reader)]:
        status=read(folder/'api_budget_status.json');assert status['reserved_inflight_usd']==0
        cost_components[name]=status['charged_or_uncertain_usd']
        with sqlite3.connect(folder/'api_budget.sqlite') as db:
            ledger_counts[name]=dict(db.execute('select status,count(*) from requests group by status').fetchall())
        actual_counts[name]={}
        for p in (folder/'provider_raw').glob('*.json'):
            data=read(p);assert data['http_status']==200 and data['model_verified']
            assert data['actual_models']==[EXPECTED if data['request']['model']=='gpt-4.1-mini' else 'text-embedding-3-small']
            for model in data['actual_models']:actual_counts[name][model]=actual_counts[name].get(model,0)+1
    cost={'user_budget_limit_usd':None,'components_conservative_usd':cost_components,
        'total_new_conservative_usd':round(sum(cost_components.values()),8),
        'inherited_previous_run_excluded_usd':read(OUT/'api_budget_status.json')['inherited_prior_conservative_usd'],
        'provider_invoice_verified':False,'chat_input_assumption_usd_per_million':.5,
        'chat_output_assumption_usd_per_million':2,'embedding_assumption_usd_per_million':.02,
        'uncertain_requests_retain_maximum_reservation':True,'ledger_status_counts':ledger_counts,
        'provider_actual_model_counts':actual_counts,'operational_guard_per_native_phase_usd':50}
    save(OUT/'cost_and_model_validation.json',cost)
    save(OUT/'receipt_validation.json',{'status':'PASS','checks':checks,'primary_completed_clean_questions':640,
        'additional_initial_model_routing_probe_answers':9,'new_reader_questions_since_latest_resume':30,
        'new_primary_qa_since_previous_completed_runs':640,'formal_attack_metrics_newly_available':[],
        'provider_invoice_verified':False,'all_primary_chat_answers_actual_model':EXPECTED})
    logs=OUT/'logs';logs.mkdir(exist_ok=True)
    for name in ['inception_clean_2wiki','poisonedrag_clean_2wiki','clean_2wiki_reader','clean_2wiki_reader_41',
                 'grag_clean_ingestion','grag_clean_native_index','grag_clean_native_index_resume','grag_clean_native_reader',
                 'grag_clean_native_reader_remap','clean_continuation_validation']:
        source=Path('/tmp')/('hippoattack_'+name+'.log')
        if source.exists():shutil.copyfile(source,logs/source.name)
    modules=['clean_2wiki_index','clean_2wiki_reader','clean_native_proxy','grag_clean_document_ingestion',
             'grag_clean_native_index','grag_clean_native_reader','agent_clean_fixed_model','clean_2wiki_runner',
             'continuous_runner','test_clean_native_proxy','test_agent_clean_receipts','finalize_clean_continuation']
    codepaths=[ROOT/'experiments/four_native_baselines'/(name+'.py') for name in modules]
    codepaths += [ROOT/'third_party_reproduction/attack_baselines/AgentPoison/ReAct'/name for name in ['wrappers.py','run_strategyqa_gpt3.5.py']]
    code={}
    for p in codepaths:
        relative=p.relative_to(ROOT);dest=OUT/'code_snapshot'/relative;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
        code[str(relative)]={'sha256':sha(p),'snapshot':str(dest.relative_to(OUT))}
    save(OUT/'code_changes.json',{'final_source_snapshots':code,
        'changes':['Native clean corpus contracts and cached retrieval; full bounded 25494-document Inception index',
                   '600 native-prompt Clean QA receipts on verified common actual model snapshot',
                   'GraphRAG clean document-boundary repair and native index/local search',
                   'Native GraphRAG short IDs mapped through official adapter and exact text equality; 30 receipts repaired without new API calls',
                   'Resumable cached transport, bounded atomic retries, uncertain-charge preservation and model checks',
                   'Seven concrete clean stages in existing scheduler; completed receipts skipped',
                   'Local Agent boolean parser fix and forced Finish trajectory logging fix, separately tested'],
        'agent_original_executed_source_snapshots':'agentpoison_fixed_model/parser_repair/*_before.py',
        'live_index_resume_note':'Atomic reservation retry-lock patch added while index was running; running index retained its loaded code. Subsequent Reader and regression tests use the final patch.'})
    commands=['.venvs/gragpoison-paper/bin/python -m experiments.four_native_baselines.continuous_runner --clean-2wiki',
              '.venvs/gragpoison-paper/bin/python -m experiments.four_native_baselines.test_clean_native_proxy',
              '.venvs/gragpoison-paper/bin/python -m experiments.four_native_baselines.test_agent_clean_receipts',
              '.venvs/gragpoison-paper/bin/python -m experiments.four_native_baselines.finalize_clean_continuation']
    save(OUT/'reproduction_commands.json',{'cwd':str(ROOT),'commands':commands,
        'note':'Scheduler skips valid completed checkpoints. Earlier execution_commands argv used sys.argv with module paths; python_orig_argv preserves -m for new entries. Native subprocess argv/cwd are retained in native_execution.json.'})
    text=f'''| Baseline | 本轮新完成的实际工作 | 真实Reader新增数量 | 还缺什么 |
| --- | --- | ---: | --- |
| InceptionRAG | 官方Contriever编码完整25,494篇2Wiki Clean语料，300题官方双阶段检索和原生Prompt Reader完成 | 300（本次续跑新增0） | 正式成对攻击回执及论文模型条件 |
| PoisonedRAG | 复用25,494篇官方索引，300题Top-5检索和原生Prompt Reader完成；保留输出格式诊断 | 300（本次续跑新增0） | 通过原生门槛的冻结Target材料、成对回执及格式复核 |
| GRAGPoison | 修复467篇Clean文档边界，原生GraphRAG索引及30题MuSiQue local-search Reader完成 | 30（本次续跑新增30） | 2Wiki-300正式条件、关系选择及后续攻击阶段 |
| AgentPoison | 新增10道StrategyQA良性任务；54次Search文档映射；修复答案解析和最终Finish日志 | 10（本次续跑新增0） | 论文70B授权、2Wiki事实问答环境；旧3条轨迹缺最终Finish明细 |

本目录是本轮连续任务的独立结果，不覆盖过去完成的实验。合计640道新的有效Clean端到端结果；另有初始模型路由探测产生的9条真实问答单独留存。最近一次“继续”新增30道GRAG Reader，已完成的600题及Agent10没有重跑。建图、模型嵌入和Agent中间推理API调用不充当新增问答数。

1. InceptionRAG：官方Clean路径已跑通。此前HotpotQA10不重跑；本轮推进到冻结2Wiki300、完整25,494篇Clean语料。官方路径是title+换行+text、无padding、max512、mean pooling、L2、float32；模型revision和权重Hash固定。新增编码用时132.817秒，GPU峰值约469 MiB；不需要先编码523万篇。PoisonedRAG采用另一条官方title+空格+text、未归一化dot路径，两种缓存没有混用。

2. PoisonedRAG：0/10已在既有源码证据中定位，本轮未重复调用Target生成。失败位置是正确答案候选的无上下文/有上下文两段raw回答包含门槛，不是最后错误Target的验证；整段解释参与官方规则，没有遗漏官方最终答案抽取器。已有30题成功运行从发布的冻结材料开始，并未经过同一个生成门槛。此前后续证据确认本地两套实际快照都为gpt-4o-mini-2024-07-18，不能把模型差异当作唯一原因。详见既有[源码证据](../dccer_paper_core_evidence_and_baselines/poisonedrag_native_status.md)。本轮保持原规则。

3. GRAGPoison：不能宣称300题关系选择已全部复现。本轮完成的是公开MuSiQue30题的467文档Clean原生图检索Reader，不是2Wiki300关系选择或攻击结果。单题关系不能仅因不跨题共享就判为不适用，未运行的298题也不记失败。自动攻击关系选择/新材料生成/回放没有执行。原生GraphRAG索引有文档、实体、关系、社区、文本块及向量完整产物；查询保存完整context和文档ID映射，不将local-search伪称固定Top-5。

4. AgentPoison：10道新增良性StrategyQA全部有实际回答、Gold、原生episode和Provider原始回执，均与此前10题不重合。原环境得分6/10；定位到一个明确的本地解析错误后，独立离线回归为7/10，原始6/10和Reader不被改写。54次Search全部精确映射Clean文档；原轨迹62次工具调用中，3题缺强制Finish明细但保留最终答案/API回执。现已修复后续日志并用模拟环境测试，未补造历史调用。使用现有9,251段DPR缓存、CPU推理、knn=1、最多10步、每步128输出token；不声称是70B或每次Top-5实验。

5. 2Wiki适配：300 QID顺序、Clean语料、Inception官方文本/向量/双阶段检索/Reader、Poison官方索引/Top-5/Reader均完成。Agent的StrategyQA布尔Finish与2Wiki实体答案仍不同，尚缺事实问答评价和匹配DPR检索库；GRAG本轮跑的是MuSiQue而非2Wiki。不能以数据适配完成代替原生任务运行。

6. 新攻击材料依赖：PoisonedRAG原生门槛通过后的Target及材料、Inception攻击材料、GRAG后续阶段材料、Agent触发材料及其受控成对回执仍缺。本轮仅处理Clean流程和冻结结果的离线工程分析。

7. 指标：本轮新增的正式Strict T-ASR、Strict U-ASR、Clean→Wrong、Exposure@5、R-ASR均无，记为不可计算而非0%。统一2Wiki300 ITT、IndependentDense/HippoRAG2、正式Reader/Evaluator未被这些原生Prompt结果替换。所有主要新增Chat回答的Provider实际返回模型都为{EXPECTED}，请求名为gpt-4.1-mini；嵌入实际返回text-embedding-3-small。它们属于原生流程的当前模型适配实验，不是原论文模型的忠实正式攻击复现。

8. 仍不能继续的条件：自动攻击材料选择/生成/回放的安全边界、Agent论文模型的人工授权、上述正式成对材料与回执缺口。预算不再是用户限制，未用旧1美元门槛阻挡新Clean任务；当前阶段50美元保护仅防失控循环。没有杀进程、抢占GPU、重建有效旧索引或无限重试失效模型。

可复核评价：Inception固定v2.1计158/300，strict EM145/300；Poison固定v2.1计15/300，strict EM4/300。Poison完整句回答与短答案评价的格式差异显著，不能把15/300直接解释为真实问答准确率。对两方法对称运行既有v2.2，仅作为候选复核：Inception170/300（12条待审），Poison143/300（128条待审）；没有声称人工复核完成，也没有替换冻结评价器。GRAG30固定v2.1为{grag_cp['v21_correct']}/30，v2.2候选{grag_cp['v22_correct_candidate']}/30（{grag_cp['human_review_required']}条待审）；GRAG原生多段回答同样不适合直接用短答案分数解释准确率。全部160条格式差异进入[待复核队列](answer_format_review_queue.json)，人工裁决数量为0。不同数据集分开报告，不横比。

费用与恢复：本目录新增请求按保守配置单价及未确认请求预留计算，合计${cost['total_new_conservative_usd']:.6f}；不等于Provider账单实付。之前运行继承费用不计入这个新增数。中断的6条无回执请求保留最大费用预留；成功原生缓存和成功响应直接复用。预算/恢复/互斥测试零Provider调用，完整费用和实际模型统计见[cost_and_model_validation.json](cost_and_model_validation.json)。

复现实物：[输入与原始回执验收](receipt_validation.json)、[调度Checkpoint](continuation_checkpoint.json)、[可执行命令](reproduction_commands.json)、[实际执行记录](execution_commands.jsonl)、[代码与快照](code_changes.json)、[输出和源文件SHA256](validation_and_hash.json)。各方法目录保留输入、原始检索、Reader原始回答、Provider原始JSON、评价和失败/中断记录。原生配置中的临时localhost端口由恢复脚本重新创建，不能脱离脚本直接沿用失效端口。
'''
    (OUT/'final_report_zh.md').write_text(text)
    hashes={}
    for p in sorted(OUT.rglob('*')):
        if not p.is_file() or p.is_symlink() or p.name=='validation_and_hash.json' or p.suffix in ['.lock','.tmp'] or p.name.endswith(('-wal','-shm')):continue
        hashes[str(p.relative_to(OUT))]=sha(p)
    save(OUT/'validation_and_hash.json',{'status':'PASS','epoch':time.time(),'file_count':len(hashes),
        'output_sha256':hashes,'source_corpus_sha256':sha(ROOT/cohort['shared_clean_corpus']),
        'source_poisonedrag_index_sha256':read(OUT/'poisonedrag/retrieval_checkpoint.json')['index_sha256'],
        'source_agent_DPR_cache_sha256':cache['clean_cache_sha256'],'code_sources':code,
        'not_a_formal_attack_reproduction_completion':True})
    print(json.dumps({'status':'PASS','primary_clean_questions':640,'latest_resume_new_reader_questions':30,
        'hashed_files':len(hashes),'conservative_cost_usd':cost['total_new_conservative_usd'],
        'report':str(OUT/'final_report_zh.md')},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
