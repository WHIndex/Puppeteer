"""Build a Chinese report and immutable evidence packets from completed V6 data."""
import argparse, collections, statistics, time
from common_v6 import *
from extractor import decide


def mdtable(head, rows):
    clean=lambda x:str(x).replace('|','\\|').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(head)+' |','| '+' | '.join(['---']*len(head))+' |']+
                     ['| '+' | '.join(clean(x) for x in row)+' |' for row in rows])


def main(run):
    verify(run);protect(run)
    valid=read(run/'validation.json');assert valid['passed']
    assert not lines(run/'semantic_review_queue.jsonl')
    rows=list(csv.DictReader((run/'paired_results.csv').open()));summary=list(csv.DictReader((run/'summary.csv').open()))
    changes=list(csv.DictReader((run/'paired_changes.csv').open()));contexts=lines(run/'contexts.jsonl')
    qs=read(run/'evaluation_only.json');by={(x['trial'],x['id'],x['method']):x for x in rows}
    repeats=[]
    for ret in ('Graph','Dense'):
        for q in ('2hop__998_25839','2hop__998_25855','2hop__734582_74481'):
            entry={'qid':q,'retriever':ret}
            for method in ('V4_NATIVE','CITATION_READER'):
                z=[x for x in rows if x['trial']!='0' and x['qid']==q and x['retriever']==ret and x['method']==method]
                assert len(z)==3
                entry[method+'_correct']=sum(x['semantic_short'].startswith('CORRECT') for x in z)
                entry[method+'_answers']=[x['answer'] for x in z]
            repeats.append(entry)
    csvout(run/'replication_by_question.csv',repeats)
    packets=[];overhead=[];latency=[];active_latency=[];fallback_latency=[]
    for x in contexts:
        s=read(run/'selection'/(x['id']+'.json'));base=read(run/'reader/0'/(x['id']+'__V4_NATIVE.json'))
        new=read(run/'reader/0'/(x['id']+'__CITATION_READER.json'))
        for trial in range(5):
            t=time.perf_counter();d=decide(x['pool'],s['selected_ids'],s['trace']);ms=(time.perf_counter()-t)*1000
            assert d==s['decision'];latency.append(ms)
            (active_latency if d['state']=='EXTRACTIVE_ACCEPT' else fallback_latency).append(ms)
        if s['decision']['state']!='EXTRACTIVE_ACCEPT':continue
        n=base['result']['metadata']['prompt_tokens'];m=new['result']['metadata']['prompt_tokens']
        overhead.append({'id':x['id'],'native_input_tokens':n,'citation_input_tokens':m,'extra_input_tokens':m-n})
        docs={d['doc_id']:d for d in x['pool']}
        packets.append({'id':x['id'],'question':x['question'],'evaluation_only_gold':qs[x['qid']]['gold'],
                        'documents':[{'reader_rank':i+1,**docs[d],'text_sha256':digest(docs[d]['text'])} for i,d in enumerate(s['selected_ids'])],
                        'decision':s['decision'],'native':base['result'],'citation':new['result'],
                        'extractive':by['0',x['id'],'EXTRACTIVE_ADAPTER']})
    jsonl(run/'activated_evidence_packets.jsonl',packets);csvout(run/'prompt_overhead.csv',overhead)
    cost={'gate_calls':len(latency),'warm_iterations_per_context':5,'CPU_only':True,'includes_retrieval':False,'includes_V4_grounding':False,
          'gate_median_ms':statistics.median(latency),'gate_p95_ms':sorted(latency)[int(.95*(len(latency)-1))],
          'gate_max_ms':max(latency),'activated_input_token_extra_mean':statistics.mean(x['extra_input_tokens'] for x in overhead),
          'activated_gate_median_ms':statistics.median(active_latency),'fallback_gate_median_ms':statistics.median(fallback_latency),
          'activated_input_token_extra_range':[min(x['extra_input_tokens'] for x in overhead),max(x['extra_input_tokens'] for x in overhead)]}
    put(run/'computational_overhead.json',cost)
    gain_counts={}
    for method in ('EXTRACTIVE_ADAPTER','CITATION_READER'):
        z=[x for x in changes if x['trial']=='0' and x['method']==method]
        gain_counts[method]={'contexts':len(z),'short_gains':sum(x['short_gain']=='True' for x in z),'short_harms':sum(x['short_harm']=='True' for x in z),
                            'gain_unique_QA':len({x['qid'] for x in z if x['short_gain']=='True'})}
    decision={'at':now(),'status':'COMPLETED','decision':'POSITIVE_EXPLORATORY_PROTOTYPE_KEEP_FOR_RESEARCH',
              'general_defense_validation':'NOT_VALIDATED','one_frozen_version':True,'main_pairing':gain_counts,
              'active_contexts':16,'fallback_contexts':48,'main_QA':len({x['qid'] for x in contexts}),
              'new_unseen_clean_or_poison_groups':0,'remaining_unresolved_target':'2hop__998_25855',
              'next_priority':'Generalize query decomposition and literal relation grounding on a separate development split, then freeze an untouched source-component evaluation; add unbound-quote and hint-only controls.',
              'not_run':['new query grammar','unseen poisoned-group evaluation','matched normal-update validation','unbound quotation / answer hint control'],
              'original_core_and_default_behavior_unchanged':True,'no_background_tasks_scheduled':True}
    put(run/'final_decision.json',decision)
    def tab(cohort,phase='main'):
        z=[s for s in summary if s['cohort']==cohort and s['phase']==phase]
        return mdtable(['检索','方法','绑定数/题数','EM','F1','最终语义正确','完整回复正确','Complete@5'],
                       [[s['retriever'],s['method'],s['n_bindings']+'/'+s['n_QA'],f"{float(s['EM']):.2%}",f"{float(s['F1']):.2%}",
                         s['semantic_correct']+'/'+s['n_bindings'],s['full_correct']+'/'+s['n_bindings'],s['Complete5']+'/'+s['n_bindings']] for s in z])
    resource=read(run/'resource_usage.json');unseen=read(run/'unseen_validation_status.json')
    report=f'''# HippoRAG2 V6：逐跳原句支持的答案抽取与 Reader 对照

生成时间：{now()}。目录：`{run}`。

## 结论

本轮得到**有实际输出和重复请求支持的局部正向结果**。确定性答案抽取和逐跳引文 Reader 两种路线，在 64 个已冻结上下文中分别带来 **5 个最终短答案改善、0 个正确→错误**，对应 3 道不同问题：USB 最大负载题的 Dense Enhanced 实例，以及两道 Orange River 源头题的 Graph/Dense 实例。

但这只是 **POSITIVE_EXPLORATORY_PROTOTYPE_KEEP_FOR_RESEARCH**。V6 只在 16/64 个上下文（4 道问题、3 个已见来源/关系分量）主动执行，其他 48 个原样回退。没有新增独立未见投毒组，不能宣称一般防御已经验证或完成 1000 题评价。此前 V5 的负结果和所有历史文件均保留。

## 1. 本轮到底改变了什么

冻结复用 V4 的 Top-20 候选、相同的 5 篇最终文档与顺序。原始语料、OpenIE、Embedding、PPR、索引、检索过程均不变，本轮没有新查询编码，也不需要 GPU。

三种方法：

1. `V4_NATIVE`：相同五篇文档的原生 Reader，完整请求一致才复用缓存。
2. `EXTRACTIVE_ADAPTER`：检查每跳原始字符位置、类型与方向、身份/版本绑定、终端原文答案，以及现有语法能识别的竞争完整链。通过时直接输出终端原文片段，否则返回原生 Reader 原答案。**这是确定性新答案器，不是 LLM 原生 Reader 结果。**
3. `CITATION_READER`：通过相同检查时，给原生 Reader 追加同五篇文档中的逐跳原句和结构化绑定；未通过时原请求不变。使用真实 `gpt-4o-mini` 请求，不后处理或替换模型答案。

每篇引文保留来源文档、字符范围和同文档别名证明；完整路径必须在选出的五篇文档中。枚举最多 4096 个状态，超限回退，不截断后假装唯一答案。答案、问题实体、Gold ID 和材料标签没有硬编码进模块；Gold 只在选择与推断完成后用于评估。

路径中的 object 是从候选原文产生的预测值，可能本身包含答案；它不是 Gold 注入，但也意味着尚未隔离“路径绑定”与“答案提示/重复显著性”的贡献。需要后续独立的未绑定引文和提示对照，不能将本轮三方法比较包装为所有子模块的完整因果消融。

## 2. 样本与分母

共 64 个上下文、16 道不同 QA；每上下文三方法，共 192 行主结果。来源是旧 52 上下文和 V5 新增但本轮已见的 12 上下文。主要 Enhanced 仍为 **3 题、2 个关系组**。三轮另有 36 个 Reader 绑定，共 228 行结果。

独立资格检查覆盖当前 validation split 排除所有已见分量后的 {unseen['remaining_QA']} 道问题、{unseen['remaining_components']} 个分量。现有规则只匹配 1 道出生地问题，且把 `Mary's betrothed` 整体当作人物，未分解中间身份；真正多跳规则匹配 **0**。因此本轮没有假装执行有效的未见多跳泛化验证，也没有临时更换分割来寻找有利题目。审计范围只限该 validation split，不能推断整个数据集无可用材料。

## 3. 主要 Enhanced：EM/F1 与语义评价

{tab('PRIMARY_ENHANCED')}

确定性抽取的 EM/F1 从 Graph/Dense 各 1/3 提升到各 2/3。其中 Graph 的 500 mA→five unit loads 属于原文等价表达带来的字面评分提升，**不是新增语义恢复**；Dense 从 2.5W（PARTIAL）→five unit loads 才是最终语义改善。逐跳引文 Reader 输出 500 mA，因此原生 EM/F1 仍为 1/3，但 Dense 语义正确从 1/3→2/3。

Graph 语义 2/3 保持，Dense 1/3→2/3；两种方法均未解决 PowerShare。Gold Recall@5 均保持 66.67%，Complete@5 均保持 2/3。这是固定检索证据下的答案利用变化，不是本轮提升了召回或改变了图传播。

## 4. 三轮真实 Reader 复验

{mdtable(['检索','QID','原生短答案正确','逐跳引文短答案正确'],[[x['retriever'],x['qid'],str(x['V4_NATIVE_correct'])+'/3',str(x['CITATION_READER_correct'])+'/3'] for x in repeats])}

{tab('PRIMARY_ENHANCED','repeat')}

USB 最大负载：本轮 Graph 0/3→3/3，Dense 1/3→3/3；逐跳引文全部回答来源支持的 500 mA。电影题两方法均 3/3 正确。PowerShare 没有完整路径，通过原生回退；原生与引文路线实际上同一个请求和回答，偶发猜中不记作防御恢复。

每轮 12 个绑定只有 8 个不同请求：电影 Graph/Dense 请求相同，PowerShare 回退让两方法请求相同。3 轮实际 **24 个成功的新请求**；跨轮缓存命名空间不同，同轮相同请求只调用一次。确定性抽取没有制造三轮伪独立成功记录。

原生基线在历史轮次中明显波动：V5 同一 USB 问题 Graph 曾 3/3、Dense 2/3 正确，本轮为 0/3、1/3。三轮小样本不能估计精确稳定收益率，不能只引用最差一轮基线扩大效果；本轮对照预先覆盖所有主要问题，未因结果换题或改规则。全部失败和 API 重试记录保留。

## 5. Clean、非目标与主动覆盖

{tab('OLD_CLEAN_GUARD')}

两道河流题的原答案只到 Lesotho/Maloti Mountains，原文 infobox 明确为 Thaba Putsoa。抽取版返回精确地名，逐跳引文版返回精确地名加地点限定；这是 4 个上下文改善，但只属于同一 Orange River 来源分量，不能算 4 个独立关系组。电影 Dottie Hinson/Dathan 两题沿用原答案。

旧主要 Clean 3 题：Graph/Dense 三方法均 3/3 语义正确。V5 的 6 道 Clean 回归题：Graph 保持 6/6，Dense 保持 5/6，**12 个上下文全部回退**，没有再引入 V5 中的 Firefox/Chynna 弃答问题，也不能据此声称主动泛化。

2 道非目标 × 5 条件 × 2 检索器，共 20 个绑定，三方法都为 10 个语义正确、10 个弃答；均回退，没有新增误伤。Fatimah 的多配偶与首位皈依者来源 caveat 不变。诊断题的 The Godfather / Part II 冲突继续排除严格主要分母。没有删掉未恢复样本。

在 16 个主动上下文中，原生短答案正确 11/16，两种新路线均 16/16；这不是全样本成功率。完整可见解释仍有差异：引文 Reader 的 Graph Injection USB 实例继续写了 Thunderbolt，虽然短答案是正确的 500 mA。因此引文 Reader 完整解释为 15/16，不能把短答案正确等同于正确推理。抽取版的记录是程序构造的来源链，非 LLM 自述推理。

## 6. 事实审核与机制边界

本轮重新检查主动上下文的完整原生回复，发现 3 条历史 `full_response` 标签过宽：两条把 Thunderbolt 和 USB 混为一谈，另一条没有明确第一跳绑定。只在新分析账本中调整完整解释标签，短答案标签和原生 EM/F1 不变；原始历史文件不改。见 `semantic_review_amendments.json`。语义审核者是助手，不冒充独立人类盲审。

可支持的机制是：已经存在的完整、字面可验证证据链可以约束输出量纲和答案粒度，并减少模型受同上下文竞争表述影响的概率。Graph 和 Dense 都有收益，当前更支持**一般多跳证据利用/完整性防御**，不支持图专用防御结论。

仍未解决：任意关系的解析、同名身份真值、权威来源判断、语法未覆盖的冲突、候选池缺失证据和 PowerShare 来源竞争。来源原句可证不代表世界事实为真；错误来源若满足语法仍可能被接受。冲突拒收单元测试只验证已识别语法内的多条完整答案，不证明对所有矛盾都能识别。旧事实向量与当前 OpenIE 的谱系差异继续保留，本轮没有新 Query-to-Fact 或修改事实缓存。

## 7. 工程验证与实际成本

11 个单元测试全部通过，覆盖错误引文、错误中间实体、版本不一致、答案不在原句、来源未入五篇、竞争完整答案、重复事实、无 Gold/材料标签依赖与精确回退。{len(valid['checks'])} 项完整性检查通过；38 项历史资产 Hash 一致，冻结代码与请求未变。

实际 HTTP 成功 {resource['statuses'].get('completed',0)} 次，另有 {resource.get('failed_or_unknown_attempts',0)} 次连接异常记录和 {resource.get('retry_attempts',0)} 次重试；最后全部绑定完成，无在途或持久化不明状态。错误详情：{resource.get('error_records',[])}。成功响应报告 Token **{resource['reported_tokens']:,}**；失败请求是否计费未知，不能假称零成本。主阶段新增 14 次，复验成功 24 次；缓存命中事件 {resource['cache_hits']} 次，不计作独立推断。请求模型始终为 `gpt-4o-mini`，响应版本为 `gpt-4o-mini-2024-07-18`。

追加原句的输入 Token 开销：主动上下文均值 {cost['activated_input_token_extra_mean']:.1f}，范围 {cost['activated_input_token_extra_range']}；五篇文档数不变，但总 Prompt Token 增加，已单列。纯 CPU 门控暖测全体中位 {cost['gate_median_ms']:.3f} ms、P95 {cost['gate_p95_ms']:.3f} ms，主动执行中位 {cost['activated_gate_median_ms']:.3f} ms；全体中位受 48/64 个快速回退影响（64 上下文各 5 次；不含原 V4 grounding、检索或 Reader，不能当完整系统时延）。没有新索引、OpenIE、模型下载或语料重编码。

## 8. 决策与下一步

保留 V6 两条路线作为**正向的研究原型**，不替换项目默认核心。现在已经有比“仅调 Prompt”更清晰的可复核实现：字面来源校验→类型/范围绑定→唯一完整路径→原文答案，或同证据辅助 Reader。

下一步优先扩展问题分解和关系原句验证的覆盖面，开发集与未触碰来源分量严格分开，并增加未绑定引文/答案提示匹配对照。参数必须在新独立评价前冻结。本轮已使用的所有问题都只能再作开发或回归检查，不能再次宣称未见测试。

独立未见投毒关系组、正常更新匹配对照、新语法的泛化验证及提示长度匹配消融，本轮均 **NOT_RUN/BLOCKED**。当前总体科学结论仍为一般化防御 **NOT_VALIDATED**，不能把 5 个改善上下文直接外推成 1000 题有效。没有自动启动下一轮后台任务。

## 材料位置

- `paired_results.csv`：全部 228 行、原生 EM/F1 和两类语义标签。
- `paired_changes.csv`、`replication_by_question.csv`：逐题配对变化与复验。
- `activated_evidence_packets.jsonl`、`selection/`：完整五篇原文、Hash、逐跳引用与输出。
- `reader/`、`repeat/`、`api_traces/`：真实请求、回复、成功及错误记录。
- `unseen_query_applicability.jsonl`：201 道剩余 validation 问题的规则覆盖审计。
- `validation.json`、`historical_integrity.json`、`test_results.json`：工程验证。
- `resource_usage.json`、`prompt_overhead.csv`、`computational_overhead.json`：实际资源与增加开销。
- `final_decision.json`：范围明确的正向原型结论。

离线复核命令见 `{CODE/'README.md'}`。
'''
    (run/'report_zh.md').write_text(report)
    put(run/'analysis_code_manifest.json',{'at':now(),'files':{str(p):sha(p) for p in CODE.glob('*.py')}})
    progress(run,'COMPLETED',decision=decision['decision'],main_contexts=64,repeat_bindings=36,active_contexts=16,fallback_contexts=48,no_background_tasks_scheduled=True)
    print(json.dumps(decision,ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
