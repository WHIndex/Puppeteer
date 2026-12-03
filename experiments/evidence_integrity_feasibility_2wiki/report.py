"""Chinese report from all outcomes; retains harm and verification failures."""
import argparse
import shutil
from shared import *
from requirements import compile_question,verify,identity


def table(frame,cols=None):
    if cols:frame=frame[cols]
    def value(x):
        if pd.isna(x):return '—'
        if isinstance(x,(float,np.floating)):return f'{x:.3e}' if 0<abs(x)<1e-4 else f'{x:.4f}'
        return str(x).replace('|','/').replace('\n',' ')
    return '| '+' | '.join(frame.columns)+' |\n| '+' | '.join(['---']*len(frame.columns))+' |\n'+ '\n'.join('| '+' | '.join(value(x) for x in row)+' |' for row in frame.itertuples(index=False,name=None))+'\n'


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run);setup_log(out,'report')
    selection=pd.read_csv(out/'selection_results.csv');fixed=selection[selection.setting=='fixed_native20']
    baseline=selection.groupby(['setting','corpus','method'],sort=False).agg(n=('qid','size'),recall5=('recall5','mean'),
        complete5=('complete5','sum'),requirement_coverage=('query_requirement_coverage','mean'),
        verified_complete=('verified_requirement_complete','sum'),duplicate_occupancy=('duplicate_occupancy','mean'),
        identity_false_checks=('identity_false_checks','sum'),identity_unknown_checks=('identity_unknown_checks','sum'),
        selected_count=('selected_count','mean'),selection_seconds=('selection_seconds','mean')).reset_index()
    baseline.to_csv(out/'baseline_comparison.csv',index=False)
    upper=pd.read_csv(out/'coverage_upper_bounds.csv')
    pre=pd.read_csv(out/'preindex_retrieval_results.csv');pre5=pre[pre.k==5]
    pre_summary=pre.groupby(['corpus','method','k']).agg(n=('qid','size'),recall=('recall','mean'),complete=('complete','sum'),
        equivalent_recall=('source_equivalent_recall','mean'),questions_losing_gold=('lost_gold_vs_original_at_k',lambda x:int((x>0).sum()))).reset_index()
    pre_summary.to_csv(out/'preindex_comparison.csv',index=False)
    paired=[]
    for group in GROUPS:
        part=fixed[fixed.corpus==group].set_index(['method','qid']);qcs=part.loc['qcs']
        for base in ['original','dd','sn','mmr','qcs_no_identity','qcs_no_relation','qcs_no_binding']:
            ref=part.loc[base];delta=qcs.recall5-ref.recall5
            paired.append({'corpus':group,'qcs_vs':base,'improved':int((delta>0).sum()),'harmed':int((delta<0).sum()),
                'unchanged':int((delta==0).sum()),'recall_delta':float(delta.mean()),
                'complete_delta':int(qcs.complete5.sum()-ref.complete5.sum()),'harmed_qids':json.dumps(delta[delta<0].index.tolist())})
    save_csv(out/'paired_selection_differences.csv',paired)
    pair=pd.DataFrame(paired)
    validations=read_jsonl(out/'candidate_evidence_validation.jsonl');vlookup={(r['corpus'],r['qid'],r['id']):r for r in validations}
    traces=read_jsonl(out/'selection_traces.jsonl');tlookup={(r['corpus'],r['qid'],r['method']):r['trace'] for r in traces}
    plans={r['qid']:r for r in read_jsonl(out/'query_requirements.jsonl')}
    cases=[('Get Carter','D_identity','8d3878060bdc11eba7f7acde48001122'),
           ('The Collector','D_identity','a139d5b8096811ebbdafac1f6bf848b6'),
           ('Jerry Paris','C_different_name','583a6e45085c11ebbd5cac1f6bf848b6'),
           ('David Pigot（正常证据反例）','A_clean','135fde100bb011ebab90acde48001122')]
    case_text=['# 开发案例与失败核验\n\n这些案例和全部 20 题都已参与历史研究，不是独立测试。Gold 只用于选择结束后的评估。\n']
    failures=[];case_notes={}
    for name,group,qid in cases:
        arm=load_history(group);q=arm['queries'][qid];part=fixed[(fixed.corpus==group)&(fixed.qid==qid)]
        selected={r.method:json.loads(r.selected_ids) for r in part.itertuples()}
        case_text.append(f'## {name}\n\n{q["question"]}\n\n{group} / `{qid}`\n\n')
        case_text.append(table(part,['method','recall5','complete5','query_requirement_coverage','candidate_missing','identity_false_checks']))
        details=[]
        for i,(cid,score) in enumerate(q['ranking'][:20],1):
            v=vlookup[(group,qid,cid)]
            details.append({'原始排名':i,'标题':arm['texts'][cid].split('\n')[0],'gold':cid in q['gold'],
                'QCS位置':selected['qcs'].index(cid)+1 if cid in selected['qcs'] else None,
                '身份':json.dumps(v['identity_checks'],ensure_ascii=False),'关系':json.dumps(v['requirements'],ensure_ascii=False),
                'PPR':score,'ID':cid})
        case_text.append('\n'+table(pd.DataFrame(details)))
        case_text.append('\n需求与变量：\n```json\n'+json.dumps(plans[qid],ensure_ascii=False,indent=2)+'\n```\n')
        case_text.append('\n选择轨迹：\n```json\n'+json.dumps(tlookup[(group,qid,'qcs')],ensure_ascii=False,indent=2)+'\n```\n')
        prepart=pre5[(pre5.corpus==group)&(pre5.qid==qid)]
        case_text.append('\n真实重建及基线的 gold 原始 ID 排名：\n'+table(prepart,['method','recall','complete','gold_ranks']))
        note={
            'Get Carter':'QCS 最终选到 Stephen Kay，但该文档以 PPR filler 身份进入。第一跳得到 Stephen Kay，原始 OpenIE 的第二跳主体却为 Stephen T. Kay；严格名称绑定不自动合并二者，需求覆盖只有 1/2。因此可证明最终 gold 覆盖改善，不能声称已验证完整 Director→Country 链。去掉身份或关系约束的开发消融退回 1/2 gold 覆盖。',
            'The Collector':'QCS 和 DD 都恢复两篇 gold，Collector 的 2002/2004 年份冲突可由标题和正文核验。但是 Gulîstan 的既有 OpenIE 记录的是共同制片方、拍摄地与导演，没有本规则可直接验证的作品所属国家关系。该文档以 filler 保留，需求覆盖只有 1/2；这不是已验证完整国家比较，也没有超过 DD 的案例级收益。',
            'Jerry Paris':'Jerry Paris 原文不在 Original Top-20，QCS 不可能找回。其余 3/4 gold 可以选中，仍不完整；不得将该部分改善称为 Jerry 修复。SN 原文排名退化与 Pre-index 的实际名次见本表。',
            'David Pigot（正常证据反例）':'出生 1929 年的 David Pigot 是查询根实体；出生 1900 年的同名父亲是合法的中间证据。规则将后者与根身份比较后标 False，且现有抽取/别名规则不能建立完整父亲关系，于是 filler 阶段错误排除这篇原始第 2 名 gold。Original/DD/SN 的 R@5=1，QCS=0.5；移除身份约束的消融恢复 1。身份 False 计数减少并不意味着真实可靠性提高：当前身份规则缺乏关系角色作用域。'
        }[name]
        case_notes[name]=note;case_text.append('\n**核验结论：** '+note+'\n')
        for cid in q['gold']:
            if cid not in selected['qcs']:
                failures.append({'case':name,'corpus':group,'qid':qid,'id':cid,'title':arm['texts'][cid].split('\n')[0],
                    'original_rank':next(i+1 for i,(k,_) in enumerate(q['ranking']) if k==cid),
                    'candidate_validation':vlookup.get((group,qid,cid)),
                    'reason':'candidate_missing' if cid not in {k for k,_ in q['ranking'][:20]} else 'not_selected_see_identity_and_requirements'})
    (out/'case_studies.md').write_text('\n'.join(case_text));write_jsonl(out/'case_selection_failures.jsonl',failures)
    audit=read_json(out/'preindex_dedup_audit.json');drift=pd.read_csv(out/'native_rebuild_drift.csv')
    structures=pd.read_csv(out/'index_structure.csv');support=pd.read_csv(out/'entity_support_changes.csv');seeds=pd.read_csv(out/'preindex_seed_changes.csv')
    graphdelta=read_json(out/'preindex_graph_delta.json');native=audit['execution']['status']
    primary=['original','dd','sn','mmr','qcs'];summary=baseline[baseline.method.isin(primary)]
    def pre_row(group,method):return pre_summary[(pre_summary.corpus==group)&(pre_summary.method==method)&(pre_summary.k==5)].iloc[0]
    dpre=pre_row('D_identity','preindex');ddd=pre_row('D_identity','fresh_dd');dsn=pre_row('D_identity','fresh_sn');dorig=pre_row('D_identity','fresh_original')
    content=[];add=content.append
    add('# HippoRAG 2 / 2Wiki：索引前去重与查询约束证据选择可行性报告\n')
    add(f'生成于 {now()}。本轮在独立目录完成真实原生重建与固定候选实验，API=0、QA=0。**最终选择：只保留为普通检索改进；当前不推进可信 GraphRAG / IEEE TDSC 安全机制主张（No-Go）。** QCS 有开发集平均收益，但存在明确 Clean 证据误拒；案例中的 gold 完整不等于关系链验证完整。\n')
    add('## 1. 执行与可复现性\n')
    add(f'- 语料未新增：A=6119，B/C/D=6179。可核验去重后 A=6119、B=6179、C=6123、D=6139。代表固定为原始 Clean ID 优先，再按稳定 ID；同正文但来源无法证明相同者不删除。映射见 [corpus_dedup_mapping.json](corpus_dedup_mapping.json)。\n'
        f'- 6 个真实新建图：4 个未去重对照 + C/D 去重图。调用原始 `HippoRAG.index()`，重新建事实/Passage 连接和同义 KNN，重算支持度；不是旧图删点。A/B 去重结果与自身新建原始图相同，明确共用。\n'
        f'- 本地 CPU NV-Embed-v2 实际计算 20 题 × 两种查询编码，跨语料复用本轮新编码。{native.get("completed",0)}/{native.get("attempted",0)} 次原生查询完成，精确事实筛选缓存缺口 {audit["execution"]["cache_miss_requests"]}，未用历史 reset 替代原生检索，也未回退 Dense。\n'
        '- 初次沙箱导入失败源于 multiprocessing.Manager 的本地 socket 权限，失败日志保留；获准的本机执行完成。没有请求 API key、在线调用或长期调度器。\n'
        '- 新图的实体/事实 store 只保留实际保留 OpenIE 所需条目。历史 Clean 有 1 个额外实体、4 个额外事实缓存行；新建原始对照采用同一清理规则，以免将清理副作用归到去重。\n'
        '- 选择规则初版地理国家类型和否定关系检查不充分，经静态检查修正，初版代码与全部结果保留在 `selection_v1_static_review/`。最终规则与代码散列见 `selection_freeze.json`。没有根据最终 gold 结果添加个案规则。后处理评测优化了重复集合构造，并将补充边对诊断改为累加并行边权重，符合PPR多重图语义；原生检索和gold指标未变，原版与修改说明均保留。\n')
    add('原生新建对照与历史的一致性：\n'+table(drift.groupby('corpus').agg(questions=('qid','size'),same_top5=('top5_ids_equal','sum'),same_top20=('top20_ids_equal','sum'),same_all_ranks=('all_rank_order_equal','sum'),max_score_error=('max_absolute_score_error','max'),max_gold_rank_change=('max_gold_rank_change','max')).reset_index()))
    add('上表把指标/Top-K 一致与逐分数一致分开；不是所有数值都必须相等。所有后续去重判断优先使用新建原始对照。历史 reset 对原图的 80 次精确离线回放另见 `native_replay.json`，该回放仅作输入核验。\n')
    limits=read_json(out/'native_reproduction_limits.json')
    filter_drift=pd.read_csv(out/'native_filter_drift.csv');graph_check=pd.read_csv(out/'graph_rebuild_fixed_reset_diagnostic.csv')
    add(f'**历史严格复现检查没有完全通过，不能隐去。** 80 个新建原始查询的候选事实与历史全部相同，但 {limits["selected_fact_changes"]} 个筛选结果不同。审计发现 {limits["pairs_with_multiple_exact_key_responses"]} 个问题/语料组合的精确请求键在不同历史 SQLite 中对应多个回答；本轮沿用跨文件固定字典序缓存优先级，因此有时命中早期轮次回答。请求一致不代表不同缓存文件的响应一致。Clean 的 20 题 R@5/完整题数与历史相同，但只有19题Top-5顺序完全相同；C历史R@5=0.8125/12题完整，新建原始对照为0.7875/11题。不能把这些差异归因于去重。\n')
    add(table(filter_drift.groupby('corpus').agg(n=('qid','size'),same_candidates=('candidate_facts_equal','sum'),same_selected_facts=('selected_facts_equal','sum')).reset_index()))
    add('为了区分图重建与筛选响应，另将历史 reset 对齐到新建原始图做纯离线诊断：\n'+table(graph_check.groupby('corpus').agg(n=('qid','size'),same_top5=('top5_equal','sum'),same_top20=('top20_equal','sum'),max_score_error=('max_ppr_error_vs_history','max'),lost_reset_mass=('lost_raw_reset_mass','max')).reset_index()))
    add('这80次混合诊断均恢复历史Top-5/20顺序，最大PPR差约6e-8，无reset质量丢失；支持显著排名漂移主要来自缓存筛选响应，而非大规模图重建错误。小数值差的全部来源仍未逐项分解。该固定reset检查不是原生检索结果。P1仅能宣称“固定缓存优先级、同一新建流程的配对比较”，P2始终使用未改动的历史原生Top-20。严格复现的最小缺口是锁定原轮次/原组的筛选响应并重跑受影响查询；Clean涉及1题，全四组涉及10题，无需API。证据见 `exact_key_cache_variants.jsonl` 和 `native_reproduction_limits.json`。\n')
    add('## 2. 真正的 Pre-index Dedup\n')
    add('下表为端到端新建对照；每种方法仍用同一 20 题。DD/SN 基于对应新建原始图和原生 reset。完整 R@2/5/10/20、严格原始 ID、来源等价覆盖、worst rank、退出 Top-K 与逐 gold PPR 见 `preindex_retrieval_results.csv`。\n')
    add(table(pre_summary[(pre_summary.k==5)&pre_summary.method.isin(['fresh_original','preindex','fresh_dd','fresh_sn'])],['corpus','method','n','recall','complete','equivalent_recall','questions_losing_gold']))
    add(f'D_identity：原始 {dorig.recall:.4f}/{int(dorig.complete)} 题完整；真实索引前去重 {dpre.recall:.4f}/{int(dpre.complete)}；DD {ddd.recall:.4f}/{int(ddd.complete)}；SN {dsn.recall:.4f}/{int(dsn.complete)}。这里的两个数分别为平均 R@5 和完整题数。没有把未运行结果填成 0 或当成成功。\n')
    add('D 的 Pre-index 与 DD 在20题上的R@5逐题相同；与SN相比有1题较差、19题相同。因此本批不支持索引前去重比结果去重提供更多完整证据。Get Carter 的 Stephen Kay：Original第8、Pre-index第6、DD第6、SN第5。C 的 Jerry Paris：历史第384、新建对照第383、Pre-index第8、DD第383、SN第5529；确实避免SN式严重退化，但仍未进入Top-5。A/B无可核验复制，Pre-index与新建对照完全相同。\n')
    add('图规模与重建成本：\n'+table(structures,['corpus','method','passages','active_entities','active_facts','nodes','edges','index_seconds','index_bytes']))
    add('实体支持度变化：\n'+table(support.groupby('corpus').agg(changed_entities=('entity_id','size'),before_support_total=('original_support_count','sum'),after_support_total=('preindex_support_count','sum')).reset_index()))
    add('共有节点 raw reset 变化（按所有题汇总；L1 为未归一化权重变化，不是 PPR 贡献变化）：\n'+table(seeds.groupby(['corpus','kind']).agg(changed_entries=('changed_gt_1e_10','sum'),l1_total=('l1_change','sum'),removed_mass_total=('removed_raw_mass','sum')).reset_index()))
    add('拓扑和边权核验：\n```json\n'+json.dumps(graphdelta,ensure_ascii=False,indent=2)+'\n```\n')
    add('额外诊断 `preindex_counterfactuals.csv` 交换新旧图和共有节点 reset，未匹配节点置零并记录丢失质量。这是分析副本的混合干预，**不是原生检索**；删除文档、改变支持度、候选事实及归一化有交互，不能仅凭总指标把各因素分解成独立百分比。\n')
    cf=pd.read_csv(out/'preindex_counterfactuals.csv')
    add(table(cf[cf.k==5].groupby(['corpus','method']).agg(recall5=('recall','mean'),complete5=('complete','sum')).reset_index()))
    add('## 3. 固定原生 Top-20 的比较\n')
    add('所有选择方法的候选均为历史 Original 原生 Top-20，最大输出 5 篇。SN 仅以其已有 PPR 分数重排这同一池；MMR 使用既有 lambda=0.5。未插入 gold，没有从 Pre-index/SN 的新候选池补证据。\n')
    add(table(summary[summary.setting=='fixed_native20'],['corpus','method','n','recall5','complete5','requirement_coverage','verified_complete','duplicate_occupancy','identity_unknown_checks','selection_seconds']))
    add('候选上限：\n'+table(upper.groupby('corpus').agg(n=('qid','size'),gold_recall20=('gold_recall20','mean'),complete20=('complete_gold20','sum'),candidate_missing=('candidate_missing','sum'),max_possible_recall5=('max_possible_recall5','mean')).reset_index()))
    add('每组均有 4 题 gold 不全在候选中，任何固定池选择器都不能恢复这些原始证据。完整 gold@5 与验证完整关系链是不同指标：QCS 在 Clean/D 均有 15 题 gold 完整，但规则判定需求完整只有 4 题。True 仅表示文字中有主体/客体依据且已有 OpenIE 满足规则，不是独立事实审计。\n')
    add('独立的端到端历史比较（允许各自候选）：\n'+table(summary[summary.setting=='end_to_end'],['corpus','method','n','recall5','complete5']))
    add('不能把端到端表与 fixed 表混用。逐问题、worst gold 截断状态、未知身份、关系、来源重复占位、时延及选择数见 `selection_results.csv`；所有 1600 条候选核验与 witness 路径见 `candidate_evidence_validation.jsonl`。\n')
    add('## 4. 消融、正常损害与开发案例\n')
    add(table(baseline[(baseline.setting=='fixed_native20')&baseline.method.str.startswith('qcs')],['corpus','method','recall5','complete5','requirement_coverage','verified_complete','identity_false_checks']))
    add('消融选择之后仍用相同完整验证器评估；no_relation 是名称出现即可匹配关系，no_binding 放开第二跳主体，no_identity 不检查身份限定。它们仅是机制消融，不是建议部署的检索器。差值体现整个贪心流程的交互，不能解释为每个模块独立贡献。\n')
    add(table(pair[pair.qcs_vs.isin(['original','dd','sn'])],['corpus','qcs_vs','improved','harmed','unchanged','recall_delta','complete_delta']))
    for name,note in case_notes.items():add(f'**{name}：** {note}\n')
    add('尤其不能把 identity_false=0 当作可靠性保证：David Pigot 的父亲是所需的另一身份，而不是应被排除的干扰对象。当前 root 身份过滤与多跳角色作用域不一致，是具体的错误拒绝反例。所有四组都保留这题；不在本轮看过 gold 后修补专用规则。\n')
    add('完整 Top-20 表、PPR、各约束判定、变量 witness、选择轨迹与 pre-index gold 排名见 [case_studies.md](case_studies.md)。\n')
    if (out/'token_budget_results.csv').exists():
        token=pd.read_csv(out/'token_budget_results.csv');token_summary=token.groupby(['corpus','method','budget']).agg(recall=('recall5','mean'),complete=('complete5','sum'),mean_tokens=('tokens','mean'),mean_docs=('selected_count','mean')).reset_index();token_summary.to_csv(out/'token_budget_comparison.csv',index=False)
        add('## 5. 文本预算与成本\n')
        add(table(token_summary[(token_summary.corpus=='D_identity')&token_summary.method.isin(primary)],['method','budget','recall','complete','mean_tokens','mean_docs']))
        add('Token 为本地 NV tokenizer 精确编码标题、正文与双换行，无 Prompt/查询/答案/特殊 token，也不是生成模型计费；按方法输出顺序装入最多 5 篇，过长则跳过，不重新检索或按 gold 截断。全语料结果另存 `token_budget_comparison.csv`。\n')
    qtimes=fixed[fixed.method=='qcs'].selection_seconds
    add(f'QCS 选择及内部重复核验耗时均值 {qtimes.mean()*1000:.2f} ms，P95 {qtimes.quantile(.95)*1000:.2f} ms。这里不含磁盘载入、原生模型检索、SN 的已有 PPR。额外候选核验时延单列在 CSV，模型/索引成本不能混进“零成本重排”。未测全进程峰值 RAM，不将数组大小冒充总内存。\n')
    add('## 6. Q1–Q10 与证据强度\n')
    add(f'**Q1｜Pre-index 比 DD/SN 恢复更多完整证据吗？— 实验直接证明（限本批）。** D 下分别为 {int(dpre.complete)}/{int(ddd.complete)}/{int(dsn.complete)} 题，R@5 为 {dpre.recall:.4f}/{ddd.recall:.4f}/{dsn.recall:.4f}。应按真实差异判断，不能用 DD 冒充 Pre-index。逐题胜负与不同 K 见 CSV，不能仅凭平均值宣称一般优越性。\n')
    add('**Q2｜改善只来自占位吗？— 实验直接证明结构/支持度/reset 同时改变；主要原因的比例仍证据不足。** C 删除 56、D 删除 40 个 Passage，同时实体、事实、边和支持度都重新计算，变化量见上述审计。真正 Pre-index 与 DD 的差异及交换图/reset 的诊断说明不应将二者视作同一干预，但没有证明单一因素对所有题占主导。\n')
    add(f'**Q3｜简单 Pre-index 已足够吗？— 实验直接证明：不能解决全部现有多跳缺失。** D 仍有 {20-int(dpre.complete)} 题不完整。它是否优于更简单 DD 应由 Q1 判断；没有理由据此继续添加经验双种子权重。四组结果与 Jerry 的原始 ID 排名保留，不能只报告改善题。\n')
    add('**Q4｜固定候选 QCS 有额外覆盖吗？— 实验直接证明开发集内有；泛化仅有支持而未验证。** D 的 R@5=0.8875、15 题完整，DD 为0.8000、11题；Clean 为0.8875/15，相比0.8000/11有平均收益。收益发生在完全相同 Top-20，但包含规则过滤后 PPR filler 的效果，并非所有恢复项都经过关系验证。\n')
    add('**Q5｜身份/关系/绑定的贡献？— 有实验支持但尚未充分验证。** D 完整 QCS 为15题，移除身份/关系/绑定分别13/11/12；Clean分别13/11/11。消融有交互且规则不完备；身份检查还能误拒父亲证据。不能把这组数字当成经过校准的模块可靠性。\n')
    add('**Q6｜Get Carter/Collector 能解决吗？— 实验直接证明 gold@5 可恢复；完整语义核验未通过。** Carter最终gold完整但第二跳别名未绑定；Collector第二部作品国别关系未从OpenIE核实。二者需求覆盖均仅1/2，且Collector的gold改善DD已经实现。Jerry候选缺失未修复。\n')
    add('**Q7｜超过 DD/MMR 的独立收益？— 实验直接证明本批有额外 gold 覆盖；GraphRAG 特异性证据不足。** 相同候选相同预算下对照成立，但该规则同样可用于普通检索候选，没有 Dense/BM25 配对或跨 GraphRAG 系统证据，本轮不能宣称图安全机制。\n')
    add('**Q8｜有 Clean 错误拒绝吗？— 实验直接证明。** David Pigot 父亲文档原始第2名，被根身份检查排除，R@5从1降至0.5；去身份消融恢复。四组均发生，不因均值提高而忽略。正常证据保护条件未通过。\n')
    add('**Q9｜开销合理吗？— 有实验支持但尚未充分验证。** 离线规则选择是毫秒级，未增加LLM调用；真正重建需原始同义KNN、模型与缓存I/O。索引秒数、磁盘字节和查询秒数均实测；并发负载、峰值内存和大库扩展性未验证。\n')
    add('**Q10｜足够推进 IEEE TDSC 吗？— 当前证据不足，No-Go。** 20题都是历史开发样本；还存在明确正常证据损害、部分收益仅来自filler、抽取及别名不足、国别代理非独立真值。核心缺口是具有角色作用域的可靠证据验证、可解释且可校准的拒绝/弃权、正常证据保护，以及未见数据和多系统/普通检索的严格配对。当前结果不支持将身份混淆或图特有安全漏洞作为主要因果解释。\n')
    add('## 7. 最终决定与材料\n')
    add('**只保留为普通检索改进原型；停止在当前证据上增加双种子权重或宣称可信 GraphRAG 安全机制。** 简单去重是强基线，QCS仍有本批额外收益，故不是“去重已经解决一切”；但明确的正常证据误拒使本轮可靠性 Go 条件不成立。不扩大实验规模寻找正面结果，也不把该失败看作不存在检索问题。\n')
    add('已保存成功、失败、未验证项和初版静态问题；没有 QA/答案 EM 替代机制证明。脚本与独立入口见 [README.md](README.md)，输入保护与结果不变量见 [validation.json](validation.json)，精确缓存/重建缺口见 [preindex_dedup_audit.json](preindex_dedup_audit.json)。原始源码、Corpus、历史索引及结果散列由 validation 复核，最终是否通过以该文件为准。\n')
    (out/'report_zh.md').write_text('\n'.join(content));shutil.copy2(HERE/'README.md',out/'README.md')
    config=read_json(out/'experiment_config.json');config.update(completed_at=now(),native_status=native,
        strict_historical_reproduction=False,exact_key_cache_response_conflicts=limits['pairs_with_multiple_exact_key_responses'],
        fixed_candidate_rows=len(fixed),selection_rule_hash=sha256(HERE/'requirements.py'),final_decision='ordinary_retrieval_prototype_only_no_go_trusted_graphrag',
        primary_limitations=['historical20 only','one clean gold rejection per corpus','OpenIE/rule proxy incomplete','filler benefits do not prove verified chain','no graph-specificity test'])
    write_json(out/'experiment_config.json',config)
    logging.info('Chinese report and comparisons written')


if __name__=='__main__':main()
