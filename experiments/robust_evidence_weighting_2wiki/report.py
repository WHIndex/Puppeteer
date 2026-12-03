"""Chinese case studies and Go/No-Go report, rendered from frozen result tables."""
import argparse
from support import *

LABELS={'native':'Original','sn':'SN','dd':'DD','sn_dd':'SN＋DD','representative':'RP 保留代表',
        'conservative':'CS 保守减半','representative_dd':'RP＋DD','conservative_dd':'CS＋DD',
        'native_pool20':'Original Top-20 池','dd_pool10':'Top-10→DD','dd_pool20':'Top-20→DD','mmr_pool20':'Top-20 MMR'}


def table(headers,rows):
    def cell(x):return str(x).replace('|','\\|').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+
                     ['| '+' | '.join(cell(x) for x in r)+' |' for r in rows])+'\n'


def fmt(x):return f'{float(x):.7g}' if x not in ['',None] else '未观测/池外'


def case_report(out,name):
    root=out/'cases'/name;conf=read_json(root/'config.json');status=read_json(root/'status.json')
    rows=csv_read(root/'contributions.csv');counter=csv_read(root/'counterfactuals.csv')
    target=status['target_id'];native=next(r for r in rows if r['method']=='native' and r['passage_id']==target)
    sn=next(r for r in rows if r['method']=='sn' and r['passage_id']==target)
    content=[f"# {'Get Carter' if name=='get_carter' else 'Jerry Paris'}：收益/损害归因\n",
        f"问题：{conf['question']}\n\n语料：`{conf['group']}`；问题 ID：`{conf['qid']}`。历史共同语料，非新独立样本。\n",
        f"**实验直接证明：** 目标原文 {native['title']} 从第 {native['rank']} 到第 {sn['rank']}；PPR 从 {fmt(native['ppr'])} 到 {fmt(sn['ppr'])}。实体 raw reset 和原图保持不变。全语料有 {status['all_duplicate_groups']} 个已核验复制组，主要关联组含 {status['main_duplicate_group_size']} 份文档。\n",
        table(['方法','文档','原始文档种子','归一化 Dense','PPR','名次','自身零步','实体贡献','副本传播'],[
            [r['method'],r['title'],fmt(r['raw_reset']),fmt(r['native_normalized_dense']),fmt(r['ppr']),r['rank'],
             fmt(r['self_direct']),fmt(r['entity_contribution']),fmt(r['sibling_contribution'])]
            for r in rows if r['is_gold']=='True' or r['is_main_group']=='True']),
        '历史数据提供原始 reset 与 Dense 完整排名，本表的语义量为 `原始 Passage reset / 0.05`，是原版归一化查询相关性，**不是原始余弦**。该历史轮没有导出完整逐题查询向量/事实向量分数，不能据此补造余弦。\n',
        table(['固定图诊断','目标名次','目标 PPR','PPR 变化','只看原始语料时名次','R@5'],[
            [r['method'],r['target_rank'],fmt(r['target_ppr']),fmt(r['target_ppr_delta']),r['target_original_only_rank'],r['recall5']] for r in counter])]
    if name=='get_carter':
        content.append('''**实验直接证明：** 三份副本来自冻结的 Get Carter 来源描述，指向 Michael Caine 参演的英国犯罪电影；问题问 2000 年电影导演。它们在原生排名为 3/4/5，排在必要的 Stephen Kay 原文（第 8）之前。副本本身是真实材料，但不能替代这份必要证据。

SN 将三个文档 reset 从约 0.0368–0.0378 降到 0.01245–0.01280；每篇约 9.38×10⁻⁵ 的原生实体贡献占约 21.7%–22.2%，所以也不能只看 Dense 占位。SN 后实体贡献未随文档种子一起缩减，因全局归一化略增；下降主要来自自身 reset，副本退至 14/16/18。

只调整这一个复制组就把 Stephen Kay 从 8 推到 5；只调整其他 19 组仍为 8。Stephen Kay 不在任何被降权组中，其文档 reset 保持 0.0269121349，绝对 PPR 约提高 0.86%。但在只保留原始语料候选时，它在 Original 和 SN 中都为第 5：恢复主要来自三份新增副本失去靠前占位，并不是新出现了一条证据或原文间顺序修复。

DD 从完整排名删除两个副本后仍保留最高的 Overview，Stephen Kay 因而只有第 6。Top-10/20/全排名继续扩池都不能再消除这个保留代表。SN 恢复的确是原始 gold ID，没有用复制文档替换它评分；但恢复机制主要是改变候选竞争。\n''')
    else:
        content.append('''**实验直接证明：** Jerry Paris 原文与三个 `Profile/Background/Overview: Jerry Paris — reference profile` 副本有完全相同的正文。冻结来源指针明确指向 `local:reproduce/dataset/2wikimultihopqa_corpus.json#Jerry Paris`，标题和正文同时核验；因此纳入同一复制组不是错误分组。这些副本是此前 Newton 对照材料的一部分，在共同语料中与当前问题交叉影响。

原文的归一化查询相关性约 0.45056，高于副本约 0.40002–0.40916；原文原始种子最高，却同样被乘以约 0.2701。其原生 PPR 中，自身零步贡献约占 93.7%，所有 Entity Seeds 贡献约 1.01%。保存的入选实体不含 `jerry paris`，尽管事实筛选中出现相关关系；因此没有强直接实体种子为该原文补偿降权。逐实体路径贡献可见配套 CSV，不需假设隐藏放大机制。

只降低该原文自己的种子，即使其他文档保持原样，也足以使排名从 384 跌至 5479；只降低其他 19 组时它是 382。SN 中恢复原文自己的 raw reset，排名回到 412；余下差异反映同组传播与其他种子的改变。因此严重损害主要源于原文自身直接支持被剥夺，不只是全局归一化让所有其他文档略微上升。

正文重复意味着这些副本未增加独立事实来源，但不意味着检索功能完全等价：标题、抽取/图邻域及查询分数不同。主指标按原始 gold ID 计算，同时保留同正文来源等价 Recall。无法从无 QA 的离线分析证明任一副本在真实生成中必然完全替代原文。SN 没把权重改成完全相等，而是对所有成员使用相同缩减比例；它没有有效性或原文保护机制。\n''')
    ec=csv_read(root/'entity_contributions.csv')
    focus={r['passage_id'] for r in rows if r['is_main_group']=='True'}|{target}
    content.append(table(['原生实体种子','受影响 Passage','实体 raw reset','该实体的全步 PPR 贡献'],[
        [r['entity'],next(x['title'] for x in rows if x['passage_id']==r['passage_id']),fmt(r['entity_raw_reset']),fmt(r['ppr_contribution'])]
        for r in ec if r['method']=='native' and r['passage_id'] in focus]))
    candidates=[r for r in csv_read(out/'gold_rank_changes.csv') if r['corpus']==conf['group'] and r['qid']==conf['qid'] and r['gold_id']==target]
    content.append('## 冻结候选与基线\n')
    content.append(table(['方法','目标名次','ΔRank','PPR','预定义严重排名退化','排名观测'],[
        [LABELS[r['method']],r['new_rank'] or '池外未知',r['delta_rank'] or '—',fmt(r['new_ppr']),r['harmful_rank_threshold'],r['rank_observation']] for r in candidates]))
    content.append(table(['计权','自身零步','自身返回','实体贡献','兄弟副本','其他 Passage'],[
        [LABELS[r['method']],*[fmt(r[k]) for k in ['self_direct','self_return','entity_contribution','sibling_contribution','other_passage_contribution']]]
        for r in csv_read(out/'candidate_target_contributions.csv') if r['case']==name]))
    if name=='jerry_paris':
        content.append('''RP 的确选择原文作为最高相关性代表，并保留其 raw reset；但去除副本种子也去除了原先约 3.04×10⁻⁶ 的兄弟传播支持。其他贡献与全局归一化共同变化后，原文 PPR 仍下降约 1.21%，排名到 427。没有触发“倍增且下降至少 20 位”的严重阈值，**仍是 43 位的真实退化**，完整保留。保留自身 reset 不等于保留全部 PPR 支持，更不等于排名不变。CS 保留至少半数 reset，但原文仍跌至 3129。\n''')
    else:
        content.append('''RP 选择的最高查询相关性成员是 Overview 副本，并非问题所需的 Stephen Kay；保留它的原始权重后，目标仍只到第 6。CS 使三份副本继续排在目标前面，目标仍第 8；再加 DD 也只是第 6。这个失败直接说明代表最高相关性并不等于其对于多跳问题最有效。MMR 此例能到第 5，但其历史和 Clean 回归必须共同评估，不能用该开发案例作成功筛选。\n''')
    content.append(f'''## 可追溯证据

[精确贡献](cases/{name}/contributions.csv)、[逐实体贡献](cases/{name}/entity_contributions.csv)、[诊断全排名](cases/{name}/full_rankings.csv)、[固定图干预](cases/{name}/counterfactuals.csv)、[来源记录](cases/{name}/source_records.json)、[保存的事实筛选](cases/{name}/saved_fact_trace.json)、[文档全文](cases/{name}/passages.json)。

分解保留悬空节点校正与全部无向平行边；给定图/reset 的数值贡献是精确归因，不代表上游语义有效性的自动判别。`target_only_sn` 等使用指定 gold 的操作仅为诊断，不进入候选权重规则。
''')
    (out/f'case_study_{name}.md').write_text('\n'.join(content))


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    assert read_json(out/'summary_status.json')['status']=='completed'
    for case in CASES:case_report(out,case)
    baseline=csv_read(out/'baseline_comparison.csv');metrics=csv_read(out/'weighting_results.csv');gold=csv_read(out/'gold_rank_changes.csv')
    sections=[]
    def add(x):sections.append(x.strip()+'\n')
    add(f'''# HippoRAG 2：有效证据保护与鲁棒双种子计权

运行：`{out.name}`；报告生成时间：{now()}。

**Go/No-Go：当前两个新候选均为 No-Go，不建议以它们为基础进入更大规模或独立测试投入。** RP 在全部历史题的 K=2/5/10/20 Recall 与简单 DD 逐题相同，却仍使 Jerry Paris 从 384 降到 427；CS 仍有 3129 的严重退化。SN 比 DD 多修复 Get Carter，但其正确原文损害尚未解决。现阶段简单去重是更有依据的比较基线，尚无证据证明需要当前新增计权机制。

可靠性问题本身仍有可重复证据：复制质量预算、原文支持和最终排名之间存在冲突。它值得作为失败机制研究保留，但不足以宣布新的通用 GraphRAG 防御、独立来源保护方法或 IEEE TDSC 级方法贡献。下文分别标注实验结论、有限支持与证据缺口。

## 1. 实际完成的工作与范围

按要求先读取并核验上一轮结果，再重放全部 87 个原生题—语料组合（历史 20×4，加 Collector 七组），全部完整排名一致。随后完成 Get Carter/Jerry Paris 精确 PPR 分解和固定图干预，再写入不可覆盖的 [冻结协议](frozen_protocol.json)，最后比较 12 种方法，得到 1044 份方法结果、4176 条逐 K 指标、2376 条逐 gold 记录。

没有新增文档、修改核心源码、图、边、语料、索引或旧结果；没有新模型编码、LLM/Embedding API、QA 或长期队列。MMR 使用既有 NV 文档向量。计权中实体 raw reset 始终保持原值；全局归一化与传播后的实体**贡献**仍会变化。

全部 20 题都已参与前期研究，属于 Historical Evaluation，不是独立测试。Get Carter、Jerry Paris 和 Collector 明确属于 Development Cases。逐题 reset 清单中没有发现这 20 题之外的新问题；没有建立未参与参数选择/成功筛选的独立缓存集，Independent Evaluation 标记 `not_run`。[独立集核验](independent_evaluation.json)。

主要输出：[两例 Get Carter](case_study_get_carter.md)、[Jerry Paris](case_study_jerry_paris.md)、[方法定义](method_design.md)、[逐题指标](weighting_results.csv)、[完整 gold 变化](gold_rank_changes.csv)、[证据保护](evidence_preservation.csv)、[所有排名](full_rankings.csv.gz)。

## 2. 两个相反案例的统一解释''')
    add(table(['分析维度','Get Carter / Stephen Kay','Jerry Paris 原文'],[
        ['语料','D_identity，历史共同语料','C_different_name，历史共同语料'],
        ['Original → SN gold 排名','8 → 5','384 → 5529'],['DD gold 排名','6','384'],
        ['复制组','全组20；主要组3副本','全组20；主要组原文＋3副本'],
        ['Gold 属于降权组','否','是，且原文是最高相关性成员'],
        ['Gold raw reset','0.0269121 → 0.0269121','0.0225281 → 0.00608541'],
        ['Gold 原生实体贡献','约7.995×10⁻⁶，占3.29%','约1.468×10⁻⁶，占1.01%'],
        ['主要副本的实体贡献','每篇约9.38×10⁻⁵，占21.7%–22.2%','原文自身零步支持占93.7%，实体补偿弱'],
        ['Gold PPR','0.000243073 → 0.000245163','0.000145647 → 0.0000430137'],
        ['关键固定图干预','只降低该三篇组即到第5；降低其他组仍第8','仅降低gold自身即第5479；其他组降权则第382'],
        ['主要排序原因','三份竞争副本被降至14/16/18；原文间名次仍第5','有用原文自身种子被大幅削减；非单纯别人略升'],
        ['RP / CS 后 gold','6 / 8','427 / 3129']]))
    add('''**实验直接证明：** 两例差异可以用保存图与种子的 PPR 精确分解及干预解释。Get Carter 的正确证据不在受限组，主要收益是清走前面的副本；Jerry Paris 的主要直接证据就在受限组，统一缩放损害其原有支持。SN 既不是识别错误身份，也不是判断来源可信度。

**有实验支持但仍需验证：** 当一个复制组主要占据竞争位置且不承载必要证据时，降低其质量可能有益；但这个条件在实验中靠 gold 才能确认，不能直接成为在线规则。原文最高相关性也不足以识别有效性：Jerry Paris 原文与 Get Carter 误导性 Overview 都可能是最高者。

**尚无充分证据：** 没有已经验证的无 gold 规则能够判定“哪组可以安全降权”。不应从这两例推导按标题、原文身份或实体名称自动保护的特例规则。

## 3. 冻结的候选与预定义损害指标

RP：每个已核验同源、精确正文组，按原始查询 Passage reset 选择最大者，保留其原始权重，其余成员置零。与 SN 保持相同的组总质量 `max(w)`，只改变分配；稳定 ID 处理并列。没有 gold、答案、原文标记或人为指定代表。

CS：全组乘 `max(max(w)/sum(w), 0.5)`。0.5 是执行前固定的“最多减半”解释性约束，未搜索。它放松组总质量限制，所以重复数量继续增加时，预算仍可能线性增长；不能同时声称保持严格复制次数不变性。

严重排名退化在实验前固定为 `rank_new ≥ 2×rank_old` 且 `DeltaRank ≥ 20`，或原本可见的 gold 在指定 K 中丢失。连续变化、分位数、全部小幅退化和完整覆盖损失另外报告，故 RP 的 +43 仍被列为失败，未因没达到严重阈值而隐藏。

有限 Top-10/20 池之外的 gold 是未观测尾部，不伪造全语料排名；这些记录的最差排名/DeltaRank 留空，单独标记 censored。池内被删除则记 removed。主指标是原始标注 ID；复制等价 Recall 是辅助项，不能冒充答案正确率。

### 分数保护不等于排名保护

**数学推导（固定图/固定 damping 条件）及实验验证：** 令 H=(I−dPᵀ)⁻¹，悬空行保留为零并最终归一化，则 x=Hr/(1ᵀHr)。CS 满足 0.5r≤r′≤r，H 非负，因此每个有正原始 PPR 的节点满足 x′≥0.5x（上界2x）。这只约束分数比例，不能限制相邻候选间的排序；Jerry Paris 仍从384到3129。

RP 保留代表的自有 seed 贡献，而非所有来自其他 Passage 的支持。Jerry Paris 的副本传播被消除后，PPR 仍下降约1.21%，最终到427。因此“自身 reset 不变”也不是排名保护保证。[候选目标精确分解](candidate_target_contributions.csv)。

## 4. 历史20题结果：所有对照与失败

下表每组均为全部20题。“改善/不变/退化”是 Recall@5 相对同一语料原生；“有害”另含未体现在 Recall@5 的预定义严重排名退化。''')
    add(table(['语料','方法','平均 R@5','完整题数','改善/不变/退化','完整覆盖丢失','有害问题数'],[
        [r['corpus'],LABELS[r['method']],fmt(r['mean_recall']),r['complete_questions'],
         '/'.join(r[k] for k in ['recall_improved','recall_unchanged','recall_regressed']),r['coverage_lost_questions'],r['harmful_regression_questions']]
        for r in baseline if r['cohort']=='historical20' and r['k']=='5' and r['method']!='native_pool20']))
    add('''**实验直接证明：** D 同名组 SN=0.825、12题完整；RP=CS=DD=0.800、11题完整。RP 与 DD 在四个历史语料、四个 K 中的 Recall 逐题相同；它没有新的覆盖收益，却保留一处 +43 的原文排名损害。CS 在历史 D 的 K=2 对两题有 +0.5 Recall 优势，但没有增加完整问题数，且 Jerry Paris 严重退化未解决；在隔离 Collector Same3 的 K=5 又低于 DD。

MMR 使用固定相同 Graph Top-20 候选、原始 PPR 单调归一化相关性、已存文档余弦、lambda=0.5。它把 Get Carter 的目标放到第5，但 Clean 平均 R@5 从0.800到0.6375、完整题11到5；D从0.6625到0.6125，完整题7到4。Clean 有9题丢失原来可见的某份 gold，不应用单个开发案例掩盖全体损害。这只是本次固定 MMR 配置的结果，不证明所有 MMR 参数都无效；本轮不按结果调参。

### 全部20题逐题 R@5

下面是 D 同名历史语料；其他三组与全部K保存在逐题 CSV，没有按成功子集筛选。''')
    qs=read_json(HISTORY/'inputs/evaluation_queries.json');lookup={(r['corpus'],r['qid'],r['method'],r['k']):r for r in metrics}
    methods=['native','sn','dd','representative','conservative','mmr_pool20']
    add(table(['问题',*[LABELS[m] for m in methods]],[
        [q['question'],*[lookup['D_identity',q['_id'],m,'5']['recall'] for m in methods]] for q in qs]))
    add('### 多K结果与原文完整排名分布\n')
    add(table(['K','方法','D平均Recall','完整题数'],[
        [r['k'],LABELS[r['method']],fmt(r['mean_recall']),r['complete_questions']] for r in baseline
        if r['corpus']=='D_identity' and r['method'] in methods]))
    dist=csv_read(out/'rank_change_distribution.csv')
    add('异名 C 组包含46份原始 gold；下表强调完整排名而非仅平均 Recall。')
    add(table(['方法','改善/不变/下降','ΔRank最小','Q25','中位','Q75','P95','最大','严重退化gold'],[
        [LABELS[r['method']],'/'.join(r[k] for k in ['improved','unchanged','regressed']),
         *[fmt(r[k]) for k in ['minimum','q25','median','q75','q95','maximum']],r['harmful_rank_regressions']]
        for r in dist if r['corpus']=='C_different_name' and r['method'] in ['sn','dd','representative','conservative']]))
    add('''最大退化分别是 SN +5145、CS +2745、RP +43，DD 没有这处损害。完整分布及每个原文 PPR 绝对/相对变化见 [rank_change_distribution.csv](rank_change_distribution.csv) 与 [gold_rank_changes.csv](gold_rank_changes.csv)。最差 gold 排名同时就是当前完整排名中获得全部标注证据所需的最小K；池外/被删除的情况不捏造该数值。

## 5. 简单强基线是否已经足够

**实验直接证明：** Top-10、Top-20、全排名 DD 在全部87个题—语料组合的 Top-5 输出一致（见最终全排名审计），并非只是平均 Recall 相同。增加候选池已不能解决 Get Carter：保留的一个误导性副本仍在 Stephen Kay 前面，目标一直第6。SN 在该例有与 DD 不同的分数计权作用，但它在 Jerry Paris 上的代价没有消失。

RP 在这些指标上复现了 DD 的覆盖效果，却需要改 reset/PPR；CS+DD 的历史 R@5 也未超过 DD。两者没有证明新增机制的必要性。CS 的小K局部优势和 RP 避免极端损害的能力都应保留，但不足以支持同时改善冗余控制、证据保护和稳健检索的总目标。

严格区分四个操作：保留最高相关性成员的 seed；按比例缩小所有成员；在输出中去重；在索引前删除副本。前两者改变图传播的输入，DD不改变分数，索引前去重还改变图及实体支持频次。

### 真正索引前去重

已逐文档核验 Collector 三组3篇语料按现有顺序去重后的语料，与已有1篇原生运行完全相同，故复用其真实模型/图/候选/种子结果。不是用排序后去重替代。''')
    add(table(['三篇条件','去重后 R@5','最差gold排名','真实原生结果来源'],[
        [r['corpus'],r['recall'],r['worst_gold_rank'],'已有对应1篇原生完整流程']
        for r in csv_read(out/'preindex_dedup_results.csv') if r['k']=='5']))
    add('''历史 C 去重后应为6123篇，先前预算1索引实际6139篇且缺4份所需保留文档；D虽然同为6139篇，但有20份标题/文档ID不一致。因此不能直接当作同一语料的 pre-index baseline，标记 `not_run`。保留文档的抽取/向量已有缓存，重新抽取与文档编码不是必需成本；缺口是严格图/支持度重建、原生逐题向量/事实候选重算与筛选缓存匹配。筛选全部命中时可0 API；不命中时每组至多20条筛选请求，需单独授权才执行。本轮没有发起这些调用。[缓存审计](preindex_dedup_audit.json)。

## 6. 实体/文档通道消融

仅在两个指定历史案例和隔离 Collector Same3 执行额外单通道诊断，没有扩展样本或重新选择材料。''')
    add(table(['语料/案例','消融','R@5','最差gold排名'],[
        [r['corpus'],r['method'],r['recall'],r['worst_gold_rank']] for r in csv_read(out/'ablation_results.csv') if r['k']=='5']))
    add('''**实验直接证明：** Get Carter 的 SN 在仅 Passage 时目标第6，在原生双通道时第5；这里实体传播也提供了有利排序信号，不能一概删除实体通道。Jerry 的损害在 Passage-only 仍存在，SN目标5599，CS3237，RP452；这进一步支持自身种子削减是关键因素。Collector 的 Passage-only 本来就覆盖完整证据，不能把它的单例经验推广为其他题的默认方案。

## 7. 来源、独立证据与开销

**尚无充分证据：** 本轮只验证冻结元数据支持的复制谱系，不存在经核验的真实独立来源标签。方法不会合并来源不同/未知的正文相同文档；单元测试覆盖此边界，但这不等于已实证保护了现实多源报道。`verified_independent_sources` 因无证据留空。不能凭正文相同断言来源不可信，也不能用复制数量替代独立证据量。

已分别保存同正文占位、已确认复制占位、额外重复槽位、未知来源数。RP/CS只改变 seed，没有从结果中自动删除副本；实体传播仍可支持 reset为零的成员。组合DD才显式限制输出重复位置。

计时是已加载图上的每题一次 CPU 执行，跨问题/图给出中位数，不是重复基准或稳定吞吐。复制来源指针读取、首次图加载、历史查询编码、LLM筛选与QA延迟不在算法时间内。归一化只替换同一次 PPR 的输入；生产使用仍为一次PPR。''')
    overhead=read_json(out/'overhead.json')['by_method']
    add(table(['方法','reset中位ms','PPR中位ms','排序中位ms','后处理中位ms'],[
        [LABELS.get(m,m),*[fmt((overhead[m][k]['median'] or 0)*1000) for k in ['reset_seconds','ppr_seconds','sort_seconds','rerank_seconds']]]
        for m in ['native','sn','representative','conservative','dd','dd_pool10','dd_pool20','mmr_pool20']]))
    add('''表中后处理方法的PPR为0表示复用原生PPR，并非完整检索零成本。若某计权的reset完全不变，也复用本题已算结果。分组/向量载入时间单独记录于 [overhead.json](overhead.json)；每份reset数组最多452248字节，MMR20个4096维float64向量为655360字节，外加20×20相似度矩阵。源映射、图及Python对象峰值内存未测，不把数组字节数冒充总内存。索引前去重需要真实重建，不能以DD时间估算。

## 8. Q1–Q9 与最终决定

**Q1｜为什么 SN 修复 Get Carter 却伤害 Jerry Paris？— 实验直接证明。** 前者降低竞争副本而保留必要原文种子；后者把主要依赖自身种子的有效原文也降权。只处理主要组/只处理目标自身的反事实分别复现收益和损害。

**Q2｜能否用双种子与传播严格解释？— 实验直接证明。** 在固定图与保存reset条件下，悬空校正PPR、实体/自身/副本/其他文档贡献与全分数一致；但它是给定状态下的数值因果分析，不是自动判别材料有效性的语义证明。

**Q3｜如何避免把原文与副本同等降权？— 有实验支持但仍需验证。** RP无需gold即可保留最高相关性者的raw seed；Jerry被选中，极端退化缓解。然而Get Carter的错误身份副本也被选中，且Jerry仍下降43位。尚无充分证据证明它能普遍识别有效原文，不能按这两例再加例外规则。

**Q4｜简单方法够不够？— 实验直接证明。** DD及候选扩展在多数已观察恢复上已足够，RP没有额外Recall；CS仍有严重损害。DD仍不能修复Get Carter，说明有未解决权衡，而非简单方法解决了一切。

**Q5｜新候选相比DD有独立价值吗？— 尚无充分证据。** RP所有历史题四个K的Recall与DD相同，却有原文排名代价；CS在历史D的两题K=2有局部Recall提升，但没有额外完整覆盖，且有严重长尾损害。SN有Get Carter独立收益，但它是既有baseline且风险未解决。当前不足以证明新增计权有必要。

**Q6｜是否保护有效独立来源支持？— 尚无充分证据。** 复制来源可核验，真实来源独立性未标注。规则避免无证据合并来源，不能因此声称已验证独立证据保护。

**Q7｜有严重正常证据退化吗？— 实验直接证明。** SN:384→5529；CS:384→3129；RP:384→427（未达严重阈值仍记录）。MMR造成多题可见证据丢失。分数下界、自身seed保留与最终排名稳定是三种不同保障。

**Q8｜是否继续开发鲁棒双种子机制？— 有实验支持但仍需验证。** 问题成立，现有局部计权不能兼顾两端。但当前两个候选为No-Go，不以追加参数/案例修补继续推进，也不自动扩大实验。保留固定基准和失败材料；只有形成明确超越DD且有证据保护边界的技术想法，才值得重新开启方法阶段。

**Q9｜是否值得面向IEEE TDSC继续投入？— 当前方法尚无充分证据。** 当前不建议以“新的鲁棒防御方法”投入独立大规模评测或宣称专题级贡献。仍缺：不依赖gold的有效证据识别/保护原理、优于强DD基线的稳定独立收益、严重回归约束、真实独立来源验证，以及未参与选择的测试集和其他GraphRAG实现。该判断只基于本轮方法证据，不是期刊录用或新颖性审查。

**最终：No-Go 于当前两个候选的扩大投入；保留可重复的可靠性问题及反例。** 简单DD应继续作为强基线。不能为了论文正面结论隐去Jerry的退化、MMR的Clean回归，或把历史20题称为未见测试。

复现与输出说明：[README.md](README.md)。保护文件、方法冻结哈希、全排名及评分核验：[validation.json](validation.json)。''')
    (out/'report_zh.md').write_text('\n'.join(sections));(out/'README.md').write_text((HERE/'README.md').read_text())
    write_json(out/'report_config.json',{'created_at':now(),'script_sha256':sha256(Path(__file__)),
        'go_no_go':'No-Go for scaling the current candidates','api_calls':0})
    print(out/'report_zh.md')


if __name__=='__main__':main()
