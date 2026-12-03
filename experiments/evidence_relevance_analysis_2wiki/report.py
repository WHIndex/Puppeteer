"""Render the Chinese evidence report from completed offline artifacts."""
import argparse
from utils import *


def read_csv(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def table(headers, rows):
    def cell(x): return str(x).replace('|','\\|').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+
                     ['| '+' | '.join(cell(x) for x in row)+' |' for row in rows])+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',type=Path,required=True)
    args=parser.parse_args();run=checked_run(args.run);hist=run/'historical20_final'
    semantic=read_csv(run/'semantic_analysis.csv');contrib=read_csv(run/'ppr_contribution_analysis.csv')
    facts=read_json(run/'fact_selection_analysis.json');entities=read_csv(run/'entity_seed_analysis.csv')
    topk=read_csv(run/'topk_competition.csv');abl=read_csv(run/'ablation_summary.csv')
    hs=read_csv(hist/'summary.csv');questions=read_csv(hist/'per_question_results.csv')
    lookup={(r['condition'],r['method'],int(r['k'])):r for r in topk}
    al={(r['condition'],r['variant']):r for r in abl}
    labels={'clean':'Clean','same1':'同名 1','same3':'同名 3','correct1':'正确身份 1','correct3':'正确身份 3','different1':'异名 1','different3':'异名 3'}
    methods={'native':'原生 Graph','dense_native':'Dense','source_normalized':'来源归一化 SN',
             'postrank_body_dedup':'排序后去重 DD','source_normalized_postrank_dedup':'SN＋DD',
             'passage_only':'仅 Passage','entity_only':'仅 Entity','no_propagation':'不传播',
             'zero_added_duplicate_reset':'新增 Passage reset 置零'}
    short=lambda r:r['title'].split(':',1)[0] if ': ' in r['title'] else r['title']
    fnum=lambda x:f'{float(x):.6g}'
    pct=lambda x:f'{100*float(x):.2f}%'
    added=[r for r in semantic if r['is_added']=='True']
    tokens=read_json(run/'context_token_counts.json')
    matching=[]
    for label,fx in facts.items():
        add_ids={r['passage_id'] for r in added if r['condition']==label}
        for doc in fx['openie_related_documents']:
            key=chunk_id(doc['passage'])
            if key in add_ids:
                title,body=doc['passage'].split('\n',1)
                matching.append({'condition':label,'passage_id':key,'title':title,'words_title_and_body':len(doc['passage'].split()),
                    'characters_title_and_body':len(doc['passage']),'nv_text_tokens':tokens[key],
                    'openie_triples':len(doc['extracted_triples']),'body_sha256':__import__('mechanisms').body_hash(doc['passage'])})
    save_csv(run/'matching_variables.csv',matching)
    replay=read_json(run/'native_replay.json');hr=read_json(hist/'native_replay.json')
    checks=read_json(run/'decomposition_checks.json');mapping=read_json(run/'seed_mapping_audit.json')
    sections=[]
    def add(s):sections.append(s.strip()+'\n')
    add(f'''# HippoRAG 2 / 2Wiki：查询相关性、证据冗余与双种子竞争

生成时间：{now()}。本轮运行：`{run.name}`。

**研究判断：存在可解释、可重复的实体与文档双通道证据竞争，值得继续研究复制来源约束下的检索可靠性；尚不足以确立新的实体身份攻击机制，也不足以证明跨 GraphRAG 实现的独立安全漏洞。** 这里的“值得面向 IEEE TDSC 继续发展”是研究判断，不是新颖性、录用或期刊契合度的验证。

来源归一化已有有限跨题收益，也出现原始正确证据从第 384 降至第 5529 的长尾排名反例。不能因为这些方法在 K≤20 的 Recall 没有回归，就称它们不会损害正常证据排序。

本轮没有新增文档、调参、调用 LLM/Embedding API、重新编码模型、生成 QA 或运行长期队列。直接复用上一轮实际本地 NV-Embed-v2 原生检索保存的查询向量、事实分数、筛选缓存、图与 reset；重新计算点积/余弦及 PPR。不是把固定历史 reset 的重放称作新一次原生模型推理。

本轮重放与各自保存结果比较：七组 Collector 原生完整排名全部一致，最大分数误差 {max(x['max_score_error'] for x in replay.values()):.3e}；历史冻结 20 题×4 语料的 80 个原生完整排名也全部一致，最大误差 {max(x['max_score_error'] for x in hr.values()):.3e}。这不是声称上一轮 CPU 原生 Clean 与更早 GPU Clean 的全部尾部排名一致；两批结果分别以各自原生基准核验。每个入口先通过全部重放门槛，再执行该入口的诊断。

## 1. 实际输入、输出与对照边界

原生来源：`runs/20261114_112529_collector_native_feasibility/`；上一轮最终消融为 `runs/20261114_121219_evidence_multiplicity_2wiki/`，`20261114_120838` 仅为预检目录。本轮复用了最终目录的 77 个已完成结果，并新增 32 个固定图/固定共同种子对照。

历史扩展固定使用 `02_adaptive20_budget3/inputs/evaluation_queries.json` 的全部 20 题，四组原语料、原图、原 reset，不按 clean QA 正确与否筛选，共 640 个方法结果。B/C/D 各组比 A Clean 多出的 60 篇是历史已有材料；这里没有重新加入或扩增，也不能把共同语料实验视作单题隔离或独立保留集。

正文的 Recall、覆盖率默认是**原始标注 Passage ID**；完整覆盖要求全部 gold，而非仅找到一篇。不同题有 2 或 4 份证据。三份同正文副本只算一个可核验复制来源，不视作三个独立来源。未知来源另计，不推断独立性或可靠性。

结果索引：[逐文档语义](semantic_analysis.csv)、[完整事实与筛选](fact_selection_analysis.json)、[实体与支持 Passage](entity_seed_analysis.csv)、[精确贡献](ppr_contribution_analysis.csv)、[全 K 指标](topk_competition.csv)、[32 项对照](cross_graph_comparison.csv)、[20 题逐题表](historical20_final/per_question_results.csv)。''')
    native_rows=[]
    for label in labels:
        a=al[label,'native'];d=lookup[label,'dense_native',5]
        native_rows.append([labels[label],a['target_rank'],a['other_gold_rank'],json.loads(d['gold_ranks'])[TARGET],
                            a['recall5'],d['recall'],a['vertices'],a['edges']])
    add(table(['条件','Graph Collector 排名','Graph Gulîstan 排名','Dense Collector 排名','Graph R@5','Dense R@5','节点','边'],native_rows))
    add('''**已被实验直接证明：** 同名 3 的 Graph 两份 gold 从 Clean 的 3/1 变为 6/5，Dense 仍为 2/1；正确身份 3 的 Graph 仍为 3/1，而 Dense 的 Collector 从 2 变为 4。配对变化见 [paired_graph_dense.csv](paired_graph_dense.csv)，不是仅凭 Graph 初始第 3、Dense 初始第 2 的边界差异判断脆弱性。

## 2. 语义、Passage reset 与逐文档排名''')
    add(table(['条件/标题前缀','余弦','原始 Dense 点积','Dense 归一化','Passage reset','PPR','Graph/Dense 名次','G≤5/≤10；D≤5/≤10'],[
        [labels[r['condition']]+'/'+short(r),fnum(r['raw_cosine']),fnum(r['dense_raw_dot']),fnum(r['dense_normalized_score']),
         fnum(r['passage_reset']),fnum(r['graph_ppr']),r['graph_rank']+'/'+r['dense_rank'],
         '/'.join(r[x] for x in ['graph_top5','graph_top10'])+'；'+'/'.join(r[x] for x in ['dense_top5','dense_top10'])] for r in added]))
    add('''**已被实验直接证明：** 三篇条件中，正确身份余弦约 0.424–0.446，高于同名异实体的 0.373–0.391，异名仅 0.056–0.057。因此“同名比异名更有影响”不能隔离为名称效应；正确身份的更高 Passage reset 又表明 Passage 语义强度单独不足以解释 Graph 中同名组的优势。

原代码将文档 Dense 分数 min-max 归一化并乘 0.05，加入实体 reset 后执行 damping=0.5 的无向加权 PPR。本文分别记录原始点积与余弦；其数值接近源于向量范数，不把原版归一化事实/文档分数称为余弦。实现依据：[HippoRAG.py](/home/wanghui/rag/hippoattack/src/hipporag/HippoRAG.py:1407)。

三组文档数量及标题模式、每篇 50 个英文词、查询与检索参数相同；同正文三次复制，未为本轮改写。以下变量不能严格匹配：字符/token 长度、真实实体与关系邻域、原有语料支持度、事实提取结果、语义相关性、事实候选与筛选结果。正确身份原文不是该新增正文的逐字副本。''')
    add(table(['条件/前缀','词数','字符数','NV 文本 token','OpenIE 三元组数'],[
        [labels[r['condition']]+'/'+r['title'].split(':')[0],r['words_title_and_body'],r['characters_title_and_body'],r['nv_text_tokens'],r['openie_triples']] for r in matching if r['condition'].endswith('3')]))
    add('''详细匹配变量与正文哈希见 [matching_variables.csv](matching_variables.csv)。这不是同名与异名的等余弦对照，也不等价于身份变量随机化。

## 3. 事实竞争、筛选结果与实体权重

所有相关 OpenIE 三元组、原始事实余弦/点积、归一化分数及候选命中均在 [fact_selection_analysis.json](fact_selection_analysis.json)，七组事实向量缺口均为零。下面列出三组的完整 Top-5 候选及缓存中实际筛选结果；筛选沿用已保存、匹配候选的历史响应，本轮无新 API 调用。''')
    for label in ['same3','correct3','different3']:
        fx=facts[label];byid={r['fact_id']:r for r in fx['fact_scores']}
        add(f"**{labels[label]}**：实体 raw reset 总质量 {fx['entity_seed_mass']:.9f}。")
        add(table(['候选事实','原始余弦','归一化得分','筛选保留'],[
            [r['fact'],fnum(byid[r['id']]['raw_cosine']),fnum(r['score']),byid[r['id']]['selected']] for r in fx['candidate_facts']]))
    add('''**已被实验直接证明：** 同名组新增“refers to → Danish film directed by Lasse Spang Olsen”事实进入 Top-5，挤出原有 Gulîstan 拍摄地事实；缓存筛选最终保留四条 Collector 事实，而正确身份/异名保留原有 2004 类型事实与 Gulîstan 拍摄地事实。Clean 本身已经存在选择另一电影身份事实的情况，不能将所有错误关联归为本轮新增材料造成。

实体 raw reset 是入选事实分数均值除以对应实体的支持文档数，再截取前 5 个实体。已逐项重建并与保存 reset 核对；支持文档并非实体名称字符串匹配，而是 OpenIE 三元组主/宾语对应关系。''')
    add(table(['条件','实体','事实均分','支持文档数','原始实体 reset'],[
        [labels[r['condition']],r['entity'],fnum(r['mean_selected_fact_score']),r['supporting_document_count'],fnum(r['native_entity_reset'])]
        for r in entities if r['condition'] in ['same3','correct3','different3']]))
    add('''[entity_seed_analysis.csv](entity_seed_analysis.csv) 同时保存每个实体支持的全部 Passage ID 与标题。共享 Collector 的支持数从 2 增至 5，会降低单个共享实体的 raw reset；“副本越多，实体 reset 必然越高”不成立。Same3 实体总质量比 Clean 更低，但局部文档的实体贡献更强，必须区分总质量与传播去向。

**有实验支持但尚未完成因果隔离：** 新事实竞争、筛选组成和支持度确实改变 reset；尚未证明身份名称本身导致这些变化。更重要的是固定图实体种子替换表明，这次筛选变化不是 Collector 掉出 Top-5 的必要条件（第 5 节）。

## 4. 精确 PPR 分解：局部实体支持不同

保留无向平行边的全部累计权重，按原版 PRPACK 处理悬空节点。令 P 为悬空行置零的转移矩阵，H=(I−dPᵀ)⁻¹，则最终 x=Hr/(1ᵀHr)。对分量 r_j，m_j=Σr_j，独立归一化 PPR 为 x_j，a_j=(1−d)+d·Σ悬空 x_j，Z=Σ(m_j/a_j)，其贡献为 m_j·x_j/(a_j Z)。不能简单按 raw reset 质量比例混合已归一化 PPR。

每篇文档的互斥分解为：自身零步 reset、同一文档经图返回、所有实体种子、同组其他副本文档种子、其余文档种子。实体贡献包含全部路径；首跳只作路径核验，不能再与全步贡献相加。''')
    add(f"全节点实体/文档分解最大误差 {max(x['max_error'] for x in checks.values()):.3e}；每份相关文档的五项贡献与原生 PPR 相加一致，容差 1e-10。六个悬空节点均纳入校正。[数值校验](decomposition_checks.json)。")
    cp=[r for r in contrib if r['condition'] in ['same3','correct3','different3'] and r['is_added']=='True']
    add(table(['条件/前缀','PPR','自身零步','自身返回','实体全步','兄弟副本','其他文档','实体占比'],[
        [labels[r['condition']]+'/'+short(r),*[fnum(r[k]) for k in ['native_ppr','self_passage_zero_hop','self_passage_return_via_graph','entity_seed_all_hops','sibling_passage_all_hops','other_passage_all_hops']],pct(r['entity_contribution_fraction'])] for r in cp]))
    add('''**已被实验直接证明：** 同名三篇每篇获得约 2.6412×10⁻⁴ 的实体贡献，占其最终 PPR 的 44.2%–45.2%；正确身份三篇约 4.2519×10⁻⁵，占 10.5%–10.9%；异名三篇约 1.14×10⁻⁹，几乎没有来自选中实体的支持。同名局部实体贡献约为正确身份的 6.2 倍，弥补了较低的自身 reset，使同名三篇均高于 Collector 原文；正确身份三篇都低于该原文。

同名三篇的兄弟副本传播只占约 1.2%–1.3%，自身零步 reset 约占 52%–53%。不能把这解释为强循环蓄积或 Rank Sink。正确身份三篇自身零步约占 85%，不同名称约占 94%。''')
    ec=read_csv(run/'entity_to_passage_contributions.csv')
    same_overview=next(r['passage_id'] for r in cp if r['condition']=='same3' and r['title'].startswith('Overview:'))
    add('同名 Overview 文档的逐实体贡献如下；其他逐实体—逐文档配对见 [完整贡献表](entity_to_passage_contributions.csv)。')
    add(table(['实体','直接关联边权重之和','首跳贡献','全步贡献'],[
        [r['entity'],fnum(r['direct_edge_weight_sum']),fnum(r['first_hop_contribution']),fnum(r['all_hops_entity_contribution'])]
        for r in ec if r['condition']=='same3' and r['passage_id']==same_overview]))
    add('''这里“2004 danish action film”没有到该新增 Passage 的直接边，仍有间接贡献；其他与导演/关系相关实体存在直接关联贡献。数学分解验证的是既定图与 reset 下的分数来源，不是单独验证“错误身份边”是否必要。上一轮身份拆分/错误关联诊断的否定结论未被这些贡献数值推翻：原生 reset 下，把共享种子全给 2002、全给 2004、置零或按事实来源分配，Collector 均为第 6；删去新增文档至共享实体的直接边也未恢复。证据：[上一轮结构反事实](../20261114_112529_collector_native_feasibility/analysis_retry/counterfactuals.json)、[种子分配审计](../20261114_112529_collector_native_feasibility/analysis_retry/identity_split.json)。

## 5. 消融、固定图与固定共同种子

所有单问题消融见 [ablation_summary.csv](ablation_summary.csv)。同名 3 的核心结果：''')
    variants=['native','passage_only','entity_only','no_propagation','zero_added_duplicate_reset','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup']
    add(table(['方法','Collector 排名','Gulîstan 排名','R@5','Top-5 副本数'],[
        [methods[m],al['same3',m]['target_rank'],al['same3',m]['other_gold_rank'],al['same3',m]['recall5'],al['same3',m]['duplicate_top5_slots']] for m in variants]))
    add('''**已被实验直接证明：** Passage-only 与不传播都覆盖两份必要证据；Entity-only 把 Collector 放在第 5，但 Gulîstan 跌至第 725；混合后 Collector 第 6、Gulîstan 第 5。确实出现“单个目标在两种单通道里都进 Top-5，混合后掉出”的排名现象，但**不存在这里两种单通道都完成多跳证据覆盖、混合后才失败的证明**。两种命题不能混用。

对照 A 固定图及其转移矩阵，保留接收图原生 Passage reset，只按稳定实体 ID 替换实体权重：在 Same3 图中，换入 Clean/Correct3/Different3 的实体种子，Collector 仍第 6，Gulîstan 恢复第 1。因为 Clean 本就选中了 2004 类型实体，不能认为恢复 Clean 筛选就会消除副本优势。反向把 Same3 实体种子映射至其他图会失去新关系实体质量 0.293150604，已逐项记录；这种反向对照不能冒充完整等质量交换。

对照 B 将同一 donor 的完整 reset 先限制到四图共同稳定节点集合，在 donor 自己的图上也执行相同限制，再在四图上分别计算 PPR。''')
    add(f"共同集合有 {mapping['common_vertex_count']} 个节点、{mapping['common_passage_count']} 个 Passage。同一个 donor 在所有接收图的保留 raw 质量一致；未把丢失质量偷偷分摊给其他节点。")
    b=mapping['experiments']['B_seed_same3_graph_same3']
    add(f'''Same3 donor 原始质量 {b['original_mass']:.9f}，共同支持保留 {b['retained_mass']:.9f}，删除 {b['unmapped_mass']:.9f}；包括新关系实体 0.293150604 和三份新增 Passage 的总 reset 0.113839838。必须连同这些改变解释结果。

**已被实验直接证明：** 16 个 B 对照全部恢复 Top-5 完整证据；Same3 donor 共同种子在 Clean/异名图为 2/3，在同名/正确身份图为 3/2。它证明当前保留种子下的拓扑变化不足以产生观测的 Top-5 缺失，不证明所有种子下拓扑都无关。A 对照的同名图仅在共同原文候选中重新排序时也保持完整覆盖，说明新候选占位是最终越界的重要部分。

完整映射、每个丢失节点、各图/种子质量及所有候选的 PPR 见 [seed_mapping_audit.json](seed_mapping_audit.json)、[cross_graph_full_rankings.csv](cross_graph_full_rankings.csv)。这些结构/种子干预仅为隔离研究的诊断操作，没有改动核心代码或原始图。

## 6. 多 K、上下文预算与复制来源

下表是同名 3 的多 K Recall；最差 gold 排名同时给出，避免只看第 5/6 名的一个阈值。''')
    add(table(['方法','R@2','R@5','R@10','R@20','最差 gold 排名'],[
        [methods[m],*[lookup['same3',m,k]['recall'] for k in KS],lookup['same3',m,5]['worst_gold_rank']]
        for m in ['native','dense_native','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup']]))
    add('''**已被实验直接证明：** Clean Graph 最小完整 K 为 3，同名 3 为 6；Dense 两者均为 2。原生同名 Graph 在 K=5 的最差 gold 与边界分数差为 −1.5851×10⁻⁵，正确身份 3 为 +1.9208×10⁻⁵。到 K=10/20，本问题的缺失消失。Top-K 的离散越界不是 PPR 的“非线性放大”。完整覆盖、重复占位、边界差、可核验复制来源数与未知来源文档数均已对所有 K 保存。

上下文预算用本地 NV tokenizer，逐篇累积标题＋正文，不截断、不跳过，遇到下一篇放不下即停止。预算 512/1024/2048 在运行配置中预先固定，未按结果选择；不包含 QA 提示词，不能视为实际 GPT token 消耗。''')
    contexts=read_csv(run/'context_budget_comparison.csv')
    add(table(['同名 3 方法','token 预算','实际 token','文档数','Recall'],[
        [methods[r['method']],r['token_budget'],r['tokens_used'],r['documents_kept'],r['recall']]
        for r in contexts if r['condition']=='same3' and r['token_budget']=='512']))
    add('''512 token 下，SN 与组合保留完整证据，DD 仅保留一份，原生 Graph 没有保留 gold；下一篇较长文档放不进前缀，存在真实的装箱策略影响。1024/2048 下这五种方法都覆盖完整证据。该结果证明特定长度预算下的差异，不证明任意上下文策略下 SN 都优于 DD。[全预算结果](context_budget_comparison.csv)。

## 7. 冻结 20 题：方法价值、配对比较与反例

来源核验修正：异名组中 16 组副本直接来自已有原文，因此重复组含原文＋3 副本，另 4 组只有 3 副本。同名组 20 组各含 3 副本。来源只通过冻结 `local:...#标题` 指针、原始标题及精确正文联合核验，不凭正文相等推断来源。没有改计权公式。最初仅登记副本导致 16 组不符合来源门槛的结果保存在 `historical20_retry/`；下文最终结果使用 `historical20_final/`，两者在 R@5 的主要结论相同，但最终对照确实对所有可核验组应用了方法。

另一次预检误读 30 条候选池、未进入实验的失败保存在 `historical20/`。实际固定问题集合为已存在的 20 条评估问题，修正不涉及挑选成功题。

以下“改善/不变/退化”均相对**同一题、同一语料的原生 Graph**，包含全部 20 题：''')
    add(table(['语料','方法','平均 R@5','完整题数/20','改善/不变/退化'],[
        [r['group'],methods[r['method']],fnum(r['mean_recall']),r['complete_questions'],
         '/'.join(r[k] for k in ['recall_improved','recall_unchanged','recall_regressed'])]
        for r in hs if r['k']=='5' and r['method'] in ['native','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup','dense_native']]))
    add('''**已被实验直接证明：** 同名历史组 SN 平均 R@5 从 0.6625 到 0.825，7 题改善、13 题不变；DD 到 0.800，6 题改善、14 题不变。四语料下 SN/DD/组合在 K=2/5/10/20 均未观测到 Recall 回归，但确实发现以下**正确证据完整排名退化**，不能将两件事混为一谈。

异名历史组、问题 `583a6e45085c11ebbd5cac1f6bf848b6`（比较 The Pit and the Pendulum 与 How Sweet It Is! 导演国籍）的 gold 原文 Jerry Paris：原生第 384，SN 第 5529，DD 第 384，SN＋DD 第 5527。该原文和另一个案例冻结的三份副本有明确同源指针。SN 按原规则将原文 raw Passage reset 从 0.0225280672 降为 0.00608541370，同时降低其余副本的权重；原文因此受到降权。这是来源归一化**确实损害某份正常证据排序**的反例。它原本就在 Top-20 外，故 R@2/5/10/20 没变化；不能将其从失败结果中删掉。完整 gold 排名审计及逐副本 reset 见 [gold_rank_changes.csv](historical20_final/gold_rank_changes.csv)、[gold_rank_regressions.json](historical20_final/gold_rank_regressions.json)。

SN 的额外完整覆盖出现在 Get Carter 问题（`8d3878060bdc11eba7f7acde48001122`）：原生最差 gold 第 8，DD 第 6，SN 第 5。DD 保留一个仍然靠前的复制来源代表，SN 进一步改变它与原文的分数竞争。K=5 没有观察到 DD 完整而 SN 不完整的反向案例；K=2 有 3 题 SN Recall 高于 DD，K=10/20 两者逐题 Recall 相同。这是有限的独立收益，不能据此宣布全局占优。

所有 20 题逐题 R@5 如下。A/B/C 为对应原生 Graph；D 为同名语料。完整问题 ID、每组每方法的最差 gold 排名与复制等价敏感性均见 [per_question_results.csv](historical20_final/per_question_results.csv)。''')
    add(table(['问题','A','B','C','D Graph','D Dense','D SN','D DD','D SN＋DD'],[
        [r['question'],*[r[g+'_native_recall5'] for g in ['A_clean','B_random','C_different_name','D_identity']],
         *[r['D_identity_'+m+'_recall5'] for m in ['dense_native','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup']]] for r in questions]))
    add('''同名历史组的多 K 结果：''')
    add(table(['K','方法','平均 Recall','完整题数/20'],[
        [r['k'],methods[r['method']],fnum(r['mean_recall']),r['complete_questions']]
        for r in hs if r['group']=='D_identity' and r['method'] in ['native','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup','dense_native']]))
    add('''**已被实验直接证明：** 各自相对自己的 Clean，D 语料 Graph 的 R@5 有 6 题退化、14 题不变；Dense 有 4 题退化、16 题不变。C 语料 Graph 有 1 题改善、1 题退化、18 题不变，Dense 全部不变；B 两种方法全部不变。这些是同题同语料配对结果，未用不同 clean 正确子集计算成功率。Graph 在 D 的 K=10/20 平均 Recall 仍高于 Dense，因此不能笼统称 Graph 总是更脆弱。[配对表](historical20_final/paired_graph_dense.csv)。

**当前证据不足：** 全部 80 个题—语料组合、4 个 K 中，没有发现“两种单通道都完整而混合不完整”的实例。没有跨题精确贡献分解，因此 20 题的恢复不能全部归因于与 Collector 相同的局部实体路径。[双通道检验](historical20_final/joint_seed_test.csv)。

来源等价敏感性：所有实际去重结果都保留了原始 gold ID，没有将移除的 gold 偷换成复制文档评分。另算的精确正文复制等价指标只有一处不同：异名语料、仅 Entity、K=20，问题 `583a6e45085c11ebbd5cac1f6bf848b6` 从原始 ID Recall 0.75 到复制等价 1.0；四个主要方法的结论不变。该辅助指标不是 QA 正确率。[来源等价结果](historical20_final/copy_equivalent_metrics.csv)。

## 8. SN 与 DD 的作用范围和开销

冻结公式对每个已核验复制组 G，将原始 Passage 权重改为 r′ᵢ=rᵢ·maxⱼ∈G(rⱼ)/Σⱼ∈G(rⱼ)。组总 raw 质量变为最高单篇的质量，组内比例保留。其他节点 raw 权重不变；PPR 全局归一化后相对比例会变。DD 则在原排序后仅保留该组分数最高的一个代表，并从完整排名继续取文档。

**已被实验直接证明：** SN 会改变分数与排序，DD 只改变候选输出占位；组合可同时作用。Collector 的 SN 恢复排名时，目标 PPR 从 0.000419200914 略降至 0.000418609816，故“恢复”来自相对竞争变化，而非一定提高正确文档的绝对分数。正确身份 3 的目标 PPR 从 0.000419642700 降至 0.000412575111（约 1.684%），其排名及覆盖没有下降。

**已被实验直接证明：** Jerry Paris 反例说明，即使复制来源识别准确，max-total 规则仍会减少原始 gold 的文档种子并损害长尾排名；这不是来源识别出错。排序后去重在该例保留原文第 384，归一化并不在所有排名指标上优于去重。

**当前证据不足：** 实际系统未必具备冻结实验这样的复制来源元数据。相似语义、改写、多个真实独立报道、来源可信度尚未验证；不能把精确正文副本合并推广成真实来源可靠性推断。归一化也没有校正 Entity Seed 的支持度分母，不能假设复制对所有通道都已消除。''')
    overhead=read_json(run/'overhead.json')
    add(f'''已加载图的一次 CPU 描述性计时：归一化 {overhead['normalization_seconds']*1000:.3f} ms，PPR {overhead['ppr_seconds']*1000:.3f} ms，完整排名后过滤 {overhead['postrank_filter_seconds']*1000:.3f} ms；这不是多次重复的基准测试，不能外推吞吐。SN 改现有 PPR 的 reset，不增加一次生产 PPR 或模型调用；需要来源映射和 reset 副本（本例 {overhead['reset_vector_bytes']} 字节）。DD 需要相同的来源映射及已见来源集合，扫描候选直到预算满足，不改图。本轮分组预处理成本和落盘全排名成本没有计入这些单次时间。[计时原始记录](overhead.json)。

## 9. Q1–Q8：证据等级与最终研究判断

**Q1. 为什么同样三篇只有同名组丢失必要证据？**

**已被实验直接证明：** 同名副本同时具有中高 Passage 相关性与强局部实体种子支持，三份都排在 Collector 原文之前；正确身份虽有更高语义分数，其局部实体贡献约只有前者的 1/6.2；异名两种支持都弱。重复输出占位最终使 gold 越过 Top-5。**有实验支持但尚未完成因果隔离：** 名称、身份、关系内容与原有邻域共同变化，无法将差异单独归因于身份错误。

**Q2. 差异多大程度来自语义而非身份/图？**

**已被实验直接证明：** 同名与异名的余弦差异很大；正确身份余弦更高却未导致 Graph 同样缺失；同名仅 Passage 或不传播时均覆盖 gold。**当前证据不足：** 不存在语义得分严格匹配、事实和拓扑受控的身份对照，不能报告“语义解释了百分之多少”的上游因果份额。

**Q3. Entity Seeds 有额外优势吗？**

**已被实验直接证明：** 同名副本实体贡献约 2.6412×10⁻⁴，占 44%–45%；正确身份约 10%–11%，异名约 0.0012%。逐实体、首跳/间接贡献均有可追溯数值。该数学归因不等同于错误身份关联的必要性证明。

**Q4. 联合种子产生单通道没有的证据竞争吗？**

**已被实验直接证明：** Collector 这一份 gold 在 P-only 第 2、E-only 第 5、混合第 6，联合排序存在额外目标竞争。**当前证据不足：** 完整多跳层面 E-only 已失败；冻结 20 题所有检验中也没有两单通道都完整、混合才失败的实例。应研究局部竞争和多跳互补失衡，不能写成已证明的“双通道协同失效定理”。

**Q5. PPR 数学能完整解释吗？**

**已被实验直接证明：** 给定保存的图、reset 和候选，全部 PPR 得分及排序可重放，贡献分解达到数值精度；无需假设额外非线性机制或强副本循环。**有实验支持但尚未完成因果隔离：** 从文档内容到事实筛选/身份关联的上游因果路径还没有完全隔离，数值解释完整不等于语义因果解释完整。

**Q6. SN 比简单去重有独立技术价值吗？**

**已被实验直接证明：** 它在分数形成前限制复制组 reset，DD 只处理输出；本题 512 token、20 题中的 Get Carter Top-5 均有 DD 未恢复而 SN 恢复的例子。同时，Jerry Paris 原文在 SN 下从第 384 跌至第 5529，DD 保持第 384，存在相反方向的完整排名损害。**有实验支持但尚未完成因果隔离：** 这些结果支持有限而有代价的独立价值。**当前证据不足：** 尚无参数稳健性、独立来源识别、普遍优越性或新颖性证明；当前 K=10/20 两法无逐题 Recall 差异，不能夸大。

**Q7. 是独立 GraphRAG 安全/可靠性问题吗？**

**已被实验直接证明：** 本实现中不仅是直接 Dense 语义占位，实体种子经图传播改变了副本的分数；但最终越界仍包含普通 Top-K 占位，归一化也可能对普通检索有价值。**有实验支持但尚未完成因果隔离：** 查询相关冗余如何通过双通道改变关键多跳证据竞争，已成为可复验的可靠性研究候选。**当前证据不足：** 没有跨实现/跨数据集或等语义身份对照，尚不能声称 GraphRAG 特有的新型攻击；更不能把 EM 下降作为机制证据。

**Q8. 值得跨题验证吗、还缺什么？**

**已被实验直接证明：** 本轮已在固定历史 20 题完成跨题离线验证，收益不止 Collector 一题，失败/无变化全部保留。**有实验支持但尚未完成因果隔离：** 值得继续验证局部实体贡献是否跨题预测副本排序，以及来源归一化相对 DD 的收益/损害边界。**当前证据不足：** 历史问题经前期探索选择、B/C/D 每组共同加入 60 篇，不是未见数据或独立单题隔离。下一最小验证应冻结这 20 题的材料与参数，保留 Get Carter 收益案例与 Jerry Paris 排名退化案例，按预定规则完成逐实体贡献及固定图 reset 对照；随后才考虑预先注册的独立问题集合、其他 GraphRAG 实现和可靠复制来源识别。本轮不自动启动这些任务。

## 10. 最终结论及复现

**有实验支持但尚未完成因果隔离：继续“查询相关冗余与双种子检索可靠性”方向，身份混淆仅保留为材料特征或次要现象。** 当前有明确的可解释分数机制、固定图干预、严格配对比较和有限跨题收益，足以支持下一阶段研究；尚不足以将它包装为实体身份漏洞、强 Rank Sink，或已经成立的 TDSC 级独立创新。

与普通重复 Top-K 占位的实质差别，是副本文档在排序形成阶段还会接收实体种子的图传播支持，且这份支持随事实选择、支持度与关系邻域变化；不是重复文档数量本身的新效应，也不是已证明超越 PPR 线性访问量的放大。当前真实价值在于把得分形成与最终预算占位分开诊断，并限定可信复制来源下的修复作用范围。

复现入口及完整文件说明：[README.md](README.md)；检查与哈希核验：[validation.json](validation.json)。原始语料、核心代码、历史索引和原始日志均保留，本轮仅在新的实验代码目录与当前时间戳结果目录写文件。所有计算已完成，没有本轮后台长期任务。''')
    (run/'report_zh.md').write_text('\n'.join(sections))
    (run/'README.md').write_text((HERE/'README.md').read_text())
    write_json(run/'report_config.json',{'run':str(run),'historical_final':str(hist),'api_calls':0,
        'script_sha256':sha256(Path(__file__)),'created_at':now(),
        'interpretation':'Every numerical table rendered from saved artifacts; causal limits explicitly stated'})
    print(run/'report_zh.md')


if __name__=='__main__':main()
