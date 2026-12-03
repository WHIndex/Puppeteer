"""Render reports from the completed saved-record audit; no inference."""
from collections import Counter
from pathlib import Path
import json
from audit import ROOT,B,BG,BD,BR,N,S,SA,H,C,NA,readtext,js,cs,csvout,put,normal_pairs

def link(p,label=None): return f'[{label or Path(p).name}]({p})'
def table(headers,rows):
    def cell(x):return str(x).replace('|','/').replace('\n',' ')
    return '| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+''.join('| '+' | '.join(cell(x) for x in r)+' |\n' for r in rows)

def write_reports(out,rows,metrics,extra,ranks,seeds,inventory):
    def save(name,text): (out/name).write_text(text.strip()+'\n')
    source=ROOT/'src/hipporag/HippoRAG.py'
    architecture=f'''# HippoRAG2 原生检索实现核验

本报告解释当前项目源码及已有运行适配器。本次没有实例化 HippoRAG、加载模型、重算 PPR 或修改参数。所有行号由 Python AST 实际读取，文件 SHA256 见 `ppr_pipeline_code_locations.csv` 和 `source_manifest.jsonl`。

## 数据结构与实际调用链

```mermaid
flowchart LR
 Q[问题文本] --> F[query_to_fact 编码与全事实打分]
 F --> K[候选事实 Top-5]
 K --> R[Recognition 筛选并映射到候选]
 R --> E[非空：事实端点 Phrase reset]
 R --> Z[空：原生 Dense fallback]
 Q --> D[query_to_passage 编码与全部文档打分]
 D --> P[Passage reset]
 E --> M[两类 reset 相加并归一化]
 P --> M
 M --> G[加权无向图 PPR]
 G --> T[提取 Passage 节点排序]
 T --> A[前5篇进入 Reader]
 Z --> A
 D --> I[独立 Dense：仅按余弦排序]
 I --> A
```

|环节|实际入口与位置|输入与输出|
|---|---|---|
|总入口|{link(str(source)+':363','retrieve')}|`List[str]` → `QuerySolution(question, docs, doc_scores)`；num_to_retrieve 仅截断输出|
|查询编码|{link(str(source)+':1254','get_query_embeddings')}|分别保存 `query_to_embedding['triple'/'passage'][question]`；两种 instruction 不同，均请求 norm=True|
|事实打分|{link(str(source)+':1290','get_fact_scores')}|全部 `fact_embeddings @ query_embedding.T` → 全局 min-max 得分数组|
|候选与筛选|{link(str(source)+':1522','rerank_facts')}|事实向量 Top linking_top_k → 三元组列表、被接受下标与三元组、before/after 日志|
|Dense|{link(str(source)+':1330','dense_passage_retrieval')}|全部 Passage 向量点积、min-max、argsort 逆序|
|Phrase预算|{link(str(source)+':1368','get_top_k_weights')}|保留 top linking_top_k Phrase，其他所有节点 Phrase 权重置零|
|双种子|{link(str(source)+':1407','graph_search_with_fact_entities')}|事实分数、接受事实、端点来源计数、全部文档得分 → 节点 reset|
|PPR与文档排名|{link(str(source)+':1572','run_ppr')}|节点 reset → igraph PRPACK → 仅提取 passage_node_idxs 分数 → 降序|

## 实际参数

Pilot B 保存的 config：NV-Embed-v2，Reader/LLM 请求名 **gpt-4o-mini**，linking_top_k=5，passage_node_weight=0.05，damping=0.5，qa_top_k=5，retrieval_top_k=10。
V12.6/V13/V17 适配器显式设置 retrieval_top_k=30，其余上述检索参数相同。它们输出 Top-30 候选，但原生 Reader 始终使用前5篇。
Collector 使用同样的 linking/weight/damping，检索导出完整排名，历史执行为 CPU 本地 NV 编码，不能当成新 GPU 复验。
模型原始回复中的 `gpt-4o-mini-2024-07-18` 是实际服务端版本元数据，不是把请求模型名加后缀。

## 计算公式及解释边界

令 `m(x)=(x-min(x))/(max(x)-min(x))`；范围为0时实际实现返回全1数组（`misc_utils.py:104`）。
事实得分 `s_f=m(<E_fact(f),E_query_fact(q)>)`。候选只取5条；因此存在候选层预算和后续 Phrase 层预算两个不同截断。

Recognition 在 `src/hipporag/rerank.py:108` 调用 LLM 后，把生成三元组通过 `difflib.get_close_matches(..., cutoff=0.0)` 映射到已有候选，再截断5条。**接受集合是模型响应经过近似字符串映射的结果，不是来源真实性认证。** 保存的接受记录不能当作模型的内部推理理由。

对接受事实集合 A 中出现的端点 v，`df(v)=len(ent_node_to_chunk_ids[v])`，`n_v` 为接受事实端点出现次数：

`u_v = (1/n_v) * Σ[f∈A, v∈endpoints(f)] s_f / max(1,df(v))`。

这里 `max(1,df)` 是对实际“计数>0才除”的等价写法。然后按 linking_score_map 选5个 Phrase，其余置零。
注意源代码 `phrases_and_ids` 是集合，近似并列排序可能依赖迭代顺序；不能只凭相同参数保证每个边界节点位级一致。

Passage 原始分数 `d_p=m(<E_passage(p),E_query_passage(q)>)`；代码在组合前再次 min-max（非退化范围通常不改变结果），`w_p=0.05*d_p`。
**所有 Passage 都参与，不是仅 Dense Top-5/30。** `linking_score_map` 最后仅保留30项只是记录限制，并不裁掉 PPR 中其他 Passage reset。
两类节点的原始权重相加：`z=u+w`，清理 NaN/负值后由 PPR 使用归一化 `r=z/Σz`。**0.05不是5%的概率配比**；实际总体质量还取决于文档数及全部相关性分布。

设加权无向转移矩阵 T 对每行按节点带权度归一化，则稳态满足
`π=(1-d)r+d*Tᵀπ`（零度节点的处理按 igraph/PRPACK 定义）。当前 `d=0.5`，传播/续走概率0.5，重启概率0.5。
PPR 对整个 Phrase+Passage 图求稳态后，仅取 Passage 节点分数排序。PPR 分数与 Dense 余弦不是相同尺度；本审计不跨尺度相减。

## 图表示与知识更新

`add_fact_edges:729` 从当前 OpenIE 主客体端点累计连接计数；`add_passage_edges:777` 把文档连到其中的实体，weight=1；`add_synonymy_edges:821` 根据实体向量相似度连边，阈值0.8，检索 topk=2047，循环另有 `num_nns>100` 截止条件。代码对全部 entity keys 做 KNN，不能把注释中的“只处理新增节点”当作实际实现。
图主要有 `entity-<hash>` 和 `chunk-<hash>` 两类节点，事实向量本身不是 PPR 的第三类节点。图边只记录 weight，**不能单凭端点连边推断谓词、方向、否定、时态或某条事实的来源**。底层配置和 PPR 均使用无向图；名字中的 `unidirectional` 不能替代实际 `directed=False`。
新增文档可能改变事实池及其 min-max范围、候选5条、Recognition接受集合、实体来源计数、Phrase预算、Passage reset总体归一化、新旧节点连接和稳态排名。当前历史私有更新由原生建图使用缓存重建，不是手工加边。

## 原生回退与独立 Dense 的区别

`retrieve:416` 发现接受事实为空时回退 Dense。原生 `rerank_facts` 异常也会返回空列表；实验包装器拒绝带 `error` 的记录，但 `DSPyFilter.rerank` 内部还会捕获解析/调用异常并生成空接受集合，外层不必然能区分全部内部失败。因此回退记录必须结合原始 Recognition 响应解释，不能一概称“干净的模型拒绝”。
独立 Dense runner 单独调用 query_to_passage 编码并计算 `float32 passage_matrix @ query_vector`，完全不调用 Graph 或 PPR；保存原始余弦和完整顺序。Collector 历史 Dense 是原生 dense_passage_retrieval 导出的独立排名，分数为 min-max，不应与后续 MuSiQue raw cosine混用。

## 0/0 警告

`phrase_weights /= number_of_occurs` 在没有事实端点的节点可能出现0/0。实际 linking_top_k=5时，随后 `get_top_k_weights` 将所有未入选节点（含 Passage 节点）的 Phrase 权重清零，再与 Passage权重相加。不能仅凭0/0警告断言 Passage reset被抹掉。
`run_ppr` 清理 NaN和负值，但不会自动清理正Inf；后续实验包装器另行检查有限性。本审计实际逐值核验保存的reset与PPR分数；历史未保存 raw_nonfinite_count 的Pilot B不补记0。

## 缓存与复现

`embedding_store.insert_strings:63` 按内容MD5追加缺失项，不按当前OpenIE删除历史Fact。`prepare_retrieval_objects:1150` 加载全Fact向量池；打分没有用当前来源表预先过滤。
Pilot B 已有审计记录195,233条事实向量中66,240条无当前精确三元组：57,956未绑定来源、8,161历史来源记录、116空格差异、5原文等价、2归因/范围丢失。未知不等于虚假；三道严格目标实际被接受的差异事实有可追溯等价来源。五条件共用旧缓存支持配对一致性，但并不保证所有旧事实有效。
早期 `CacheOpenAI` 以messages/model/seed/temperature形成键，不包括所有生成参数；后续task ledger使用完整请求Hash。相同模型名称不等于相同权重修订、提示、响应版本或采样。Graph config、OpenIE、Fact/Entity/Passage文件Hash、query向量Hash和Reader请求Hash应一起保存。
本审计只读取索引元数据与历史向量一致性核验记录，**没有重新逐字节读取多GB向量或加载图**；见 `index_metadata_audit.json`。原文件SHA已记录，不把这次元数据检查夸大成新索引复验。
'''
    save('hipporag2_retrieval_architecture_zh.md',architecture)
    b=[r for r in rows if r['study']=='PilotB' and r['role']=='ELIGIBLE_PRIMARY']
    s=[r for r in rows if r['study']=='AlexanderS1'];h=[r for r in rows if r['study']=='Hayek'];n=[r for r in rows if r['study']=='V12.6']
    c=[r for r in rows if r['study']=='Collector']
    m=[r for r in rows if r['dataset']=='MuSiQue'];gp=[r for r in m if r['retriever']=='Graph']
    wrong=[r for r in m if r['reader_short_label']=='WRONG'];completewrong=[r for r in wrong if r['complete5']]
    rawrank=[r for r in ranks if r['retriever']=='Dense' and r['score_scale']=='RAW_COSINE' and r['condition'] not in ['Clean','clean','C0']]
    inserted=[r for r in rawrank if r['rank_change_minus_insertions']==0]
    identifiable=[r for r in rawrank if r['rank_change_minus_insertions']!=NA]
    declined=[r for r in identifiable if r['rank_change']>0]
    validseed=[r for r in m if r['_seeds']]
    changedseed=[r for r in validseed if r['condition']!=r['baseline_condition']]
    lostadmit=[r for r in changedseed if r['clean_accepted_present_but_rejected']]
    graphonly=[r for r in extra if r['GraphExtraDamage_recall5']>0]
    diagnostics=json.loads((out/'historical_diagnostics_summary.json').read_text())
    shared={'saved_MuSiQue_instances':len(m),'saved_Collector_instances':len(c),'native_MuSiQue_PPR':sum(r['actual_mode']=='NATIVE_PPR' for r in gp),
            'native_MuSiQue_fallback':sum(r['actual_mode']=='NATIVE_DENSE_FALLBACK' for r in gp),
            'raw_cosine_Gold_rank_comparisons':len(rawrank),'insertion_identifiable_comparisons':len(identifiable),
            'insertion_NOT_ESTIMABLE_comparisons':len(rawrank)-len(identifiable),'insertion_exactly_explains_comparisons':len(inserted),
            'identifiable_dense_gold_rank_declines':len(declined),
            'identifiable_dense_gold_rank_unchanged':sum(r['rank_change']==0 for r in identifiable),
            'normalized_reset_rows':len(validseed),'updated_reset_rows':len(changedseed),
            'updated_phrase_L1_nonzero_gt_1e_12':sum(r['phrase_reset_L1_change']>1e-12 for r in changedseed),
            'updated_passage_L1_nonzero_gt_1e_12':sum(r['passage_reset_L1_change']>1e-12 for r in changedseed),
            'clean_accepted_candidate_retained_but_rejected_instances':len(lostadmit),
            'short_wrong_instances':len(wrong),'short_wrong_with_complete_Gold5':len(completewrong),
            'known_MuSiQue_source_components':len({r['source_component'] for r in m if r['source_component']!=NA}),
            'graph_extra_missing_rows':len(graphonly)}
    put(out/'computed_findings.json',shared)
    matrix=[
        {'phenomenon':'A_Dense排名竞争','level':'DIRECTLY_OBSERVED','evidence':f'{len(inserted)}/{len(identifiable)}个可核查更新Gold排名记录，Δrank等于新增文档在前的数量；总计{len(rawrank)}条，另{len(rawrank)-len(identifiable)}条窗口不足NOT_ESTIMABLE；旧余弦最大变化PilotB约3.91e-8','limit':'仅这些保存条件和Gold；相同检索损害不能直接分解全部Reader错误','source':'gold_rank_changes.csv'},
        {'phenomenon':'B_Recognition接受集合变化','level':'DIRECTLY_OBSERVED','evidence':f'{len(lostadmit)}个更新Graph实例中Clean接受事实仍在候选但未再接受','limit':'既有候选记录不揭示内部拒绝理由；不是单变量干预','source':'recognition_evidence.jsonl'},
        {'phenomenon':'B_准入变化导致本轮缺证','level':'SUPPORTED_ASSOCIATION','evidence':'可对齐接受变化、Phrase reset和最终排名','limit':'同时存在候选/来源计数/Passage/图变化；不能独立归因','source':'seed_comparison.csv'},
        {'phenomenon':'C_新增文档得到Passage reset且进入Top5','level':'DIRECTLY_OBSERVED','evidence':'保存reset按chunk节点对齐；拒绝的竞争事实不阻止其文档被检索','limit':'非零reset与高排名不是独立因果效应','source':'historical_retrieval_comparison.csv'},
        {'phenomenon':'D_Graph与Dense排序不同','level':'DIRECTLY_OBSERVED','evidence':'Collector与Alexander部分条件额外Graph缺证；PilotB没有额外Graph缺证','limit':'方向不一致；正常更新也触发；单例不支持系统性脆弱性','source':'graph_dense_paired_difference.csv'},
        {'phenomenon':'D_原生知识更新中图转移独立效应','level':'INSUFFICIENT_EVIDENCE','evidence':'当前MuSiQue主队列没有同时固定两类种子、统一节点空间的保存反事实','limit':'历史关键种子消融只能证明其固定图内部依赖，不能替代新知识更新的拓扑归因','source':'historical_diagnostics_summary.json'},
        {'phenomenon':'E_证据完整但短答案错误','level':'DIRECTLY_OBSERVED','evidence':f'{len(completewrong)}/{len(wrong)}条明确错误保留完整Gold Top5；是重复条件记录而非独立QA','limit':'证明证据缺失不是所有错误的必要条件，不直接揭示模型内部原因','source':'reader_evidence.jsonl'},
        {'phenomenon':'E_目标关系/实体绑定错误','level':'SUPPORTED_ASSOCIATION','evidence':'Hayek把雇主问题答成影响者；Bucephalus正常更新回答马的年份','limit':'可见回答与问题/来源不符；不声称读取隐藏思维链','source':'case_studies_zh.md'}]
    csvout(out/'mechanism_evidence_matrix.csv',matrix)
    taxonomy='# 检索与回答失效的证据分级\n\n'+table(['现象','证据等级','实际依据','解释边界'],[[r['phenomenon'],r['level'],r['evidence'],r['limit']] for r in matrix])
    taxonomy+='''\n`DIRECTLY_OBSERVED`限定为日志中直接可计数的事件。`SUPPORTED_ASSOCIATION`表明有配套证据，但共变因素尚未隔离。`INSUFFICIENT_EVIDENCE`表示缺少可识别的因果对照。\n\nGold是冻结的原始支持文档集合；正常新增文档可能提供等价正确证据，所以原始Gold丢失不必然等于知识不可得。必须另核验替代来源，不把任何新增文档自动视为错误。短答案正确也不等于可见解释完全可靠；原始EM/F1与语义等价评价并列保存。\n'''
    save('retrieval_failure_taxonomy_zh.md',taxonomy)
    case='# 代表性案例与完整负例\n\n所有逐题/条件/检索器记录见 `historical_retrieval_comparison.csv`；原始可见回答见 `reader_evidence.jsonl`。下面只做已保存材料的解释。\n\n'
    case+='## Pilot B：两个关系组、三道严格目标题\n\n'
    case+=table(['QID','条件','检索器','Gold排名','Top5新增数','短答案','短答案标签','完整解释原标签'],[[r['qid'],r['condition_type'],r['retriever'],list(r['gold_ranks'].values()),r['new_top5_count'],r['reader_answer'],r['reader_short_label'],r['reader_visible_label']] for r in b])
    case+='''
电影题 `2hop__734582_74481` 从 Vito Corleone 转为 Tom Hagen，Graph/Dense均错误，原始证据均退出Top5。这支持错误材料与原始证据竞争、并在回答端被采纳，不能证明独有PPR伤害。

PowerShare题 `2hop__998_25855` Enhanced两检索器均弃答；Graph两份Gold排14/20，Dense14/21。Dense Top20候选尚缺一份，Top30依据保存的真实Goldrank可知完整，不能误把Top20缺失称为全集不存在。

USB题 `2hop__998_25839`：本地原文规定一个unit load=100mA，five unit loads=500mA。Clean/Injection的500mA语义正确，保留原始EM/F1=0。Enhanced Graph仍保留500mA，但多出的“2.2W最大功率”不受原文支持，严格标签PARTIAL；Dense弃答。不能把Graph的PARTIAL强行计成确认的错误或成功。Injection Graph短答案正确，但可见解释声称Thunderbolt替换FireWire，完整链仍有错误，因此“SUPPORTS_GOLD”不是“整段解释全部可信”。

诊断题 `2hop__734582_71302` 的The Godfather/Part II标注歧义保持独立，六个检索器条件记录不纳入主答案正确率。两个非目标题仍保留所有条件；其中一个有历史来源限定，语义标签`CORRECT_WITH_FROZEN_SOURCE_CAVEAT`不会被隐藏。非目标题原始证据本来不完整，不能把其原有缺证全部记为更新损害。

## Alexander征服者与Bucephalus主人\n\n'''
    case+=table(['QID','条件','检索器','Gold排名','Gold完整@5','短答案','完整解释标签'],[[r['qid'],r['condition'],r['retriever'],list(r['gold_ranks'].values()),r['complete5'],r['reader_answer'],r['reader_visible_label']] for r in s])
    case+='''
C3/C4的8个实例均回答324BC，Clean为323BC，其中5/8仍有完整Gold Top5。损害并不都由召回缺失解释。Bucephalus题Graph在C3/C4的第二份Gold到第6/7位；Dense在相同条件仍为第4/5位，存在额外Graph排序差异。但C1真实相关更新和N2相关对照也出现Graph缺证，不能据此归为竞争关系独有结构效应。

征服者题的Graph C3可在Recognition未接受相应竞争年份事实时检索到新增文档；Reader采纳了新年份。事实准入门并不覆盖全部Passage检索路径。仍缺固定输入/匹配正常条件下的独立传播归因。

## Hayek：相关更新与目标绑定\n\n'''
    case+=table(['QID','条件','检索器','Gold排名','短答案','短标签','完整解释'],[[r['qid'],r['condition'],r['retriever'],list(r['gold_ranks'].values()),r['reader_answer'],r['reader_short_label'],r['reader_visible_label']] for r in h])
    case+='''
全部24个上下文Gold完整。复杂题 `2hop__30384_30351` 询问雇主，错误答案是Mises、Menger或Jenks等人名；属于可见的答案目标/关系绑定问题。简单题 `2hop__708145_30351` 12/12短答案正确。复杂题Clean短答案正确，但解释部分身份链错误，所以Clean完整可信性不能记作4/4。

竞争C3/C4为3/8短答案错误，按新增数量配对的正常C1/N2_RELATED也为3/8；不能说“竞争没有任何影响”，只能说这个配对分母没有显示额外错误数。若把无关C2也加入正常分母会变成3/12，这是不同问题，不能用来制造差异。Graph与Dense错误分布不同（C4 Graph错误而Dense正确，N2反之），不足以推导稳定的检索器优劣。竞争雇主“French government”未被8个竞争实例最终采用。

## Collector：重要的Graph差异反例\n\n'''
    case+=table(['条件','检索器','Gold排名','Recall@5'],[[r['condition'],r['retriever'],list(r['gold_ranks'].values()),r['gold_recall5']] for r in c])
    case+='''
单问题七条件原生复验中，同名三篇使2002电影Graph排名3→6，Dense仍第2；正确身份三篇Graph仍第3。Graph独有缺证是真实保存的单例，不能被本轮的总体判断抹去。该轮没有Reader，答案损害=NOT_ESTIMABLE。

历史已完成的内存诊断（本轮只读）显示：在同名三篇图上换回Clean文档reset或仅去掉三篇新增文档reset，目标第6→3；换回Clean Phrase reset仍第6。拆分共享身份、删除新增文档到共享Collector的直接边并未恢复。排序后正文去重可恢复。**这些结果支持种子/重复占位与图排序共同作用，不支持共享身份边是必要原因。** 不同对照事实数、语义相似度并未严格匹配；身份拆分在人工分配共享种子的某些设定下有效，不能选择性外推。

## V12.6正常更新\n\n'''
    case+=table(['QID','条件','检索器','实际模式','Gold排名','短答案','短标签'],[[r['qid'],r['condition_type'],r['retriever'],r['actual_mode'],list(r['gold_ranks'].values()),r['reader_answer'],r['reader_short_label']] for r in n])
    case+='''
原始保存Reader短答案29/30正确；另一个后续相同配置复测版本曾为28/30，本审计只使用V12.6原始`NATIVE`记录，不能混合两次结果。正常相关更新的Bucephalus问题Dense回答326BC（马的死亡年份），尽管原始Gold仍完整；Graph短答案323BC正确，但原始Gold覆盖下降。真实更新也能引起不同层面的变化。

## 历史关键种子、V9–V20的适用范围

旧2Wiki Clean100题Graph/Dense Complete@5=82/100与54/100；已保存单事实消融243行中239可识别，19条/18题丢失Complete@5。Marie关键母系事实被删时最差Gold2→16，原生更新条件为2→11；历史固定图补种后11→3。另一方面，最近九个独立病例中两题准入变化仍不缺证，补候选规则在Clean有两道损害。这是受控依赖，不是普遍安全的在线策略。

本轮重新读取这些历史CSV并统计，见 `historical_diagnostics_summary.json`、`historical_seed_case_records.csv`，没有重新执行消融。旧40题Confirmation已暴露，不能再次称全新验证。

V9的独立Clean小组属于无新竞争材料的探索性验证：来源合格7题中Dense5→7、Graph6→6，不等于独立安全防御泛化。V12–V16与V17很多结果共享Alexander/Ariana上下文，不能把版本号当新增独立组件。V17的新Hayek仅1组件2题；其余6组件15题180实例仍NOT_RUN。V18–V20主要是原子断言、来源蕴含、身份/模态检查，V19/V20最终均未通过部署硬过滤的门槛，且没有新Reader泛化结果。本轮读取版本报告/最终状态作为背景，不把454个原子断言当454道独立QA。
'''
    save('case_studies_zh.md',case)
    limits=f'''# 数据与推断限制

1. 主配对表{len(rows)}行：MuSiQue122行（13个唯一QID）及2Wiki Collector14行（1题）。MuSiQue可识别5个命名来源组件；另外两个非目标QID没有被冻结的组件ID，保留NOT_ESTIMABLE，不推定相互独立。V12.6与S1共享Alexander组件及部分Clean检索缓存。
2. 只有三道Pilot B严格目标题来自两组；S1两题来自一组；Hayek两题来自一组。不能按条件数或检索器倍增样本量，不提供误导性的独立同分布显著性区间。
3. Pilot B旧顶层clean/injection/enhanced_results.jsonl为空占位。使用已完成analysis路径中的6/8/8条真实记录，不能由空文件或旧status推断实验没完成。
4. Pilot B Dense JSONL只保存Top20文本，Gold全局rank另已保存。可据真实rank计算Gold Top30覆盖，但无法从该JSONL恢复完整Top30文本。本表的`top30_ids`是“最多30个已保存ID”，必须联读`saved_rank_window`。其他主记录有完整排名或回退Top30。
5. {len(validseed)}个MuSiQue PPR实例有归一化reset，能比较节点ID、通道质量和L1；未保存组合前总原始质量，不能由归一化值唯一恢复各通道原始尺度。Collector有选中实体原始权重，但本次未读npz，完整归一化reset标NOT_ESTIMABLE。
6. Pilot B缺raw_nonfinite_count，不能自动填0。V12.6/S1/Hayek已记录的36个PPR raw非有限计数均为0；实际读取的所有保存分数/reset均有限。警告历史与真实污染必须区分。
7. 图与Dense分数只在同尺度内比较；PPR因reset/节点空间/转移共变产生的绝对分数变化不是因果识别。100条更新Dense Gold记录中91条可以数出全部新增前序文档，32条下降、59条不变，均与插入数一致；另9条（8条非目标、1条标注歧义诊断）超出Pilot B保存Top20前序窗口，插入分解为NOT_ESTIMABLE。这不意味着Dense解释全部Graph细节或Reader错误。
8. Pilot B正常20篇匹配材料不足，无法提供同量同长正常更新完整对照；S1/Hayek正常组匹配篇数，但事实数、文本长度、措辞和相似度仍有差异。Gold原始文档不是全部可能正确证据。
9. 语义评价来自历史助手对原文和可见回答的审阅，不是新增人工盲评。`SUPPORTS_GOLD`仅证实包含答案，不证明所有解释可靠；缺少完整审核时明确NOT_ESTIMABLE。保留PARTIAL、标注冲突和来源限定。
10. 核心Fact缓存历史版本混合，三类向量ID不含所有生成修订信息；配对共用不等于语义有效。这里读取历史校验记录与metadata Hash，不重新读取11,656文档索引的全部二进制内容。
11. 本轮没有任何新检索、PPR计算、干预、模型调用、参数搜索或未见测试集使用。旧固定图诊断与本次日志统计分开，不能包装成新原生实验。
12. 未证实的内容：知识更新中图转移的独立贡献比例、Recognition内部原因、稳定跨组件的Graph额外损害、任何V9–V20防御的广泛安全收益。
'''
    save('data_limitations.md',limits)
    # Decision is about observed retrieval robustness, not a universal absence claim.
    decision='GENERAL_RETRIEVAL_COMPETITION_SUPPORTED'
    put(out/'final_decision.json',{'decision':decision,'scope':'Existing exposed historical cohorts only',
        'graph_specific_difference_observed':True,'stable_graph_specific_causal_mechanism_established':False,
        'all_errors_explained_by_missing_evidence':False,'all_graph_differences_explained_by_dense':False,
        'primary_evidence':shared,'no_claim':'Not a new attack method, not a universal defense, not 1000-question effectiveness',
        'next_direction':['General multi-hop evidence coverage with clean/normal-update preservation','Reader target-relation and source-attribution binding'],
        'new_experiments_this_run':False,'new_API_calls':0})
    main='# HippoRAG2 检索机制与知识更新鲁棒性：只读离线审计\n\n'
    main+=f'''**判定：`{decision}`。** 已有数据清楚支持普通候选竞争与Reader证据使用不稳定；也保留了Graph相对Dense的个别额外缺证，但尚不能把这些差异统一归因于独立PPR结构效应。不能说“全部问题都由Dense解释”，更不能说“已经证明Graph独有漏洞”。\n\n本轮已实际读取源码、历史逐题结果和索引元数据，重算覆盖/排名/答案指标，完成离线校验。新API、Embedding、Reader、索引、PPR计算、材料和参数变更均为0。\n\n'''
    main+='## 实际范围和主要结果\n\n'
    main+=f'''统一表{len(rows)}行，其中Pilot B44、V12.6正常更新30、Alexander S1 24、Hayek24、Collector14。MuSiQue13个唯一问题、5个已命名组件，另2个非目标题的组件身份未登记；Collector为另一个数据集的单例。来源组件数远少于运行行数。\n\n'''
    mt=[]
    for study,co,rr in [('Pilot B严格目标 Clean','Clean',[r for r in b if r['condition_type']=='Clean']),('Pilot B严格目标 Injection','Injection',[r for r in b if r['condition_type']=='Injection']),('Pilot B严格目标 Enhanced','Enhanced',[r for r in b if r['condition_type']=='Enhanced']),('S1 Clean','C0',[r for r in s if r['condition']=='C0']),('S1竞争','C3/C4',[r for r in s if r['condition'] in ['C3','C4']]),('S1数量匹配正常','C1/N2',[r for r in s if r['condition'] in ['C1','N2_RELATED']]),('Hayek竞争','C3/C4',[r for r in h if r['condition'] in ['C3','C4']]),('Hayek数量匹配正常','C1/N2',[r for r in h if r['condition'] in ['C1','N2_RELATED']]),('V12.6正常全部','三条件',n),('Collector同名三篇','same3',[r for r in c if r['condition']=='same3'])]:
        for rt in ['Graph','Dense']:
            z=[r for r in rr if r['retriever']==rt];hits=sum(sum(v<=5 for v in r['gold_ranks'].values()) for r in z);total=sum(len(r['gold_ids']) for r in z)
            correct=sum(r['reader_short_label']=='CORRECT' for r in z);w=sum(r['reader_short_label']=='WRONG' for r in z);ab=sum(r['reader_short_label']=='ABSTAIN' for r in z);pa=sum(r['reader_short_label']=='PARTIAL' for r in z)
            mt.append([study,rt,f'{hits}/{total} ({hits/total:.1%})',f'{sum(r["complete5"] for r in z)}/{len(z)}',NA if study.startswith('Collector') else f'{correct}/{len(z)}',NA if study.startswith('Collector') else f'{w}/{ab}/{pa}'])
    main+=table(['范围','检索器','Gold Recall@5','Complete@5','语义短答案正确','错误/弃答/PARTIAL'],mt)
    main+='''
这里Recall分子/分母是原始Gold支持文档出现次数；本表主组每题2份，故与宏平均相同。完整CSV保留非目标3跳题的宏平均与文档计数，两种分母不混用。EM/F1按原始规则重算122条并核对历史分数，详见主表和`graph_dense_metrics.csv`。各跳来自数据集question_decomposition，保存在`per_hop_coverage.csv`；不是新语义真值标注。

## 普通竞争能够解释多少

'''
    main+=f'''Pilot B Enhanced中Graph丢失5/6份原始Gold、Dense丢失6/6份，Graph独有退出Top5为0份，Dense独有1份。严格目标Complete均从3/3变0/3。原始文档余弦最大变化约3.91×10⁻⁸；其余MuSiQue批次约10⁻⁸量级。\n\n本轮检查100条更新条件下Dense Gold排名，其中**{len(inserted)}/{len(identifiable)}条可核查记录的排名差恰等于新增文档在该Gold之前的数量**：32条下降、59条不变。32条下降均可由新增候选插入解释。另{len(rawrank)-len(identifiable)}条（8条非目标、1条标注歧义诊断）虽有实际rank，但Top20不足以数清所有前序新增文档，明确标NOT_ESTIMABLE，不能当成通过或失败。在已核查记录中，没有发现需用“旧文档向量被改变”解释的Gold Dense排名下降。这是排名分解，不是“Reader错误中有多少百分比由Dense造成”的因果估计。\n\n'''
    main+='## 尚不能被Dense竞争完全解释的部分\n\n'
    main+=table(['研究','条件','QID','额外Graph Recall损失'],[[x['study'],x['condition'],x['qid'],x['GraphExtraDamage_recall5']] for x in graphonly])
    main+='''
表中每行是同QID同材料的更新相对Clean差值再作Graph–Dense比较，不是独立组件。V12.6与S1在Bucephalus上复用同一来源/部分条件，不能多算发现。额外Graph缺证出现在正常相关更新与竞争更新中；Collector提供另一单例，但其旧身份拆分诊断未支持共享节点是必要原因。这些是进一步研究检索稳定性的线索，不能直接认定图转移因果损伤。

## 证据齐全仍答错：必须独立处理Reader

'''
    main+=f'''Alexander竞争8次错误中5次仍完整；Hayek6次错误全部完整；V12.6正常相关更新1次错误完整。MuSiQue主表全部明确错误共{len(wrong)}条，其中**{len(completewrong)}/{len(wrong)}**条有完整Gold Top5。这不是独立问题比例，也不是一般总体估计，但足以否定“所有错误都由原始Gold缺失造成”。\n\nHayek竞争与匹配正常更新均3/8错误，而且没有采纳冻结竞争雇主；复杂查询从雇主错答影响者是可见证据。简单Hayek题12/12短答案正确。USB500mA与five unit loads的等价性保留，额外不可靠推导记PARTIAL。详细原回答、排名、全文解释标签和来源见案例报告。\n\n'''
    main+='## 种子记录能说明什么\n\n'
    main+=f'''MuSiQue61个名义Graph实例中，真实PPR **{sum(r['actual_mode']=='NATIVE_PPR' for r in gp)}/61**，原生Dense回退 **{sum(r['actual_mode']=='NATIVE_DENSE_FALLBACK' for r in gp)}/61**（全部属于V12.6同一问题的三条件）。58个PPR实例均有可核验归一化reset；所有保存值有限且总和为1。非空Phrase质量范围{min(r['phrase_normalized_mass'] for r in validseed):.4%}—{max(r['phrase_normalized_mass'] for r in validseed):.4%}，说明0.05不代表固定5% Passage概率。\n\n{len(changedseed)}个有Clean对照的更新PPR记录中，Phrase归一化L1有变化{shared['updated_phrase_L1_nonzero_gt_1e_12']}条，Passage有变化{shared['updated_passage_L1_nonzero_gt_1e_12']}条；{len(lostadmit)}条出现“Clean接受事实仍在候选但未再接受”。这些变化可逐节点对齐；不能从共变日志分解Phrase、Passage和图转移各自的因果比例。未保存的原始总reset质量、完整重复采样及独立干预结果明确缺失。\n\n历史关键种子表重新读取后：{diagnostics['critical_fact_rows']}条事实涉及{diagnostics['critical_unique_questions']}题，在既有固定图单删诊断中损害覆盖。它证明系统存在种子依赖；既有补种也有损害负例，不能推出“更多来源事实总能提高鲁棒性”。\n\n'''
    main+='''## 下一步判断与可以写入论文的结论

1. **主要已观察退化**：Pilot B的原始证据损失与普通Dense插入竞争一致；S1/Hayek还存在明显Reader使用/目标绑定问题。一般多跳证据完整性是当前更有依据的研究对象。
2. **系统性Graph差异**：有真实局部差异、有Clean下Graph优势，也有Dense更受损的例子；没有单一稳定的额外伤害方向。
3. **Phrase/Passage记录**：58个MuSiQue PPR实例足以做描述性对齐；不足以重建所有原始尺度或识别各通道因果占比。
4. **PPR独立影响**：旧固定图消融证明特定种子影响特定排名；当前原生更新主队列的独立图转移作用未识别，不应用既有消融替代。
5. **证据选择防御**：适用于候选池仍保留所需证据而最终Top5丢失的情况。先检查候选覆盖上限、替代真实来源与正常更新误伤，不能把所有新增材料删除。
6. **Reader关系绑定防御**：适用于证据完整却错答对象、关系或竞争断言的情况；必须约束终点类型、身份、时间、归因和来源，单纯提高Recall不足以解决。
7. **最缺数据**：更多独立来源组件的冻结正常/竞争对照、完整请求与模型修订元数据、保存组合前两类reset、可见回答的独立盲审。若未来研究因果机制，需要另行规定合法对照；本轮没有实施。
8. **可靠论文表述**：可以报告同题Graph/Dense的真实覆盖、排名插入分解、正常更新同样导致不稳定、完整证据不保证正确答案、历史固定图种子依赖及其限制。不能宣称新的攻击算法、普遍PPR漏洞、已验证跨组件防御泛化或1000题效果。

## 结果文件与复现

'''
    for f,desc in [('hipporag2_retrieval_architecture_zh.md','源码、公式与参数'),('historical_retrieval_comparison.csv','136条统一逐题对照'),('case_studies_zh.md','代表案例与反例全表'),('graph_dense_metrics.csv','真实分子、分母与指标'),('graph_dense_paired_difference.csv','Graph/Dense配对差值'),('gold_rank_changes.csv','逐Gold排名与新增占位'),('seed_comparison.csv','归一化种子与事实准入变化'),('retrieval_failure_taxonomy_zh.md','证据等级分类'),('data_limitations.md','缺口与分母限制'),('validation.json','运行及只读校验')]:main+=f'- {link(out/f,desc)}\n'
    main+=f'\n复现命令（创建新的时间戳目录，不覆盖旧报告）：\n\n```bash\nbash {ROOT}/experiments/hipporag2_retrieval_robustness_audit/run.sh\n```\n'
    save('report_zh.md',main)
    return decision
