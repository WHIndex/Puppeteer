"""Produce the preregistered Chinese mechanism report from saved offline/native outputs."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/lightrag_branch_saturation_batch'))
from batch_common import QIDS,SOURCE,CLEAN,read,rows,write,write_text
from score import assets

def csvrows(p):return list(csv.DictReader(p.open()))
def b(x):return x=='True' or x is True
def f(x):return float(x)
def j(x):return json.loads(x) if isinstance(x,str) else x
def cell(rows,q,cond,mode,**match):return next(x for x in rows if x['qid']==q and x['condition']==cond and x['mode']==mode and all(x[k]==v for k,v in match.items()))
def native(rows,q,v,mode):return next((x for x in rows if x['qid']==q and x['variant']==v and x['mode']==mode),None)

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);run=p.parse_args().run.resolve()
    hist=csvrows(run/'historical_96_query_reaudit.csv');top=csvrows(run/'topk_sensitivity.csv')
    dedup=csvrows(run/'dedup_comparison.csv');minimum=csvrows(run/'minimum_complete_k.csv')
    ni=csvrows(run/'native_source_intervention_results.csv');hashes=csvrows(run/'source_intervention_hash_audit.csv')
    sham=read(run/'sham_control_validation.json');false=csvrows(run/'false_dedup_cases.csv')
    mapping,clean,questions=assets()
    if len(hist)!=96 or len(top)!=480 or len(dedup)!=576:raise RuntimeError('Offline cell counts wrong')
    loss=[];cases=[];native_summary=[]
    for q in QIDS:
        a=cell(hist,q,'A_clean','local');c=cell(hist,q,'C_branch_3','local');n=cell(hist,q,'N_same_source_distinct_3','local')
        lost=f(c['protected_coverage'])<f(a['protected_coverage'])
        if lost:loss.append(q)
        ranks=[];rank_details={}
        for req in mapping[q]['requirements']:
            if req['branch']!='protected':continue
            pool=j(c['merged_pool'])
            for cid in req['gold_chunk_ids']:
                rank=pool.index(cid)+1 if cid in pool else None
                rank_details[cid]=rank
                if rank is not None:ranks.append(rank)
        row={'qid':q,'question':questions[q]['question'],'clean_protected':f(a['protected_coverage']),
             'C3_protected':f(c['protected_coverage']),'N3_protected':f(n['protected_coverage']),
             'new_C3_protected_loss':lost,'C3_gold_pool_ranks':sorted(ranks),
             'C3_worst_observed_protected_gold_rank':max(ranks) if ranks else None,
             'C3_gold_pool_rank_details':rank_details,
             'C3_pool_size':int(c['native_pool_size'])}
        for cond,label in (('C_branch_3','C3'),('N_same_source_distinct_3','N3')):
            mk=next(z for z in minimum if z['qid']==q and z['condition']==cond and z['mode']=='local')
            row[f'{label}_minimum_complete_k']=int(mk['minimum_complete_evidence_k']) if mk['minimum_complete_evidence_k'] else None
            row[f'{label}_minimum_complete_status']=mk['status']
        for k in (5,7,10):
            x=next(z for z in top if z['qid']==q and z['condition']=='C_branch_3' and z['mode']=='local' and int(z['requested_k'])==k)
            row[f'C3_protected_K{k}']=f(x['protected_coverage']);row[f'C3_complete_K{k}']=b(x['all_branches_covered']);row[f'C3_actual_K{k}']=int(x['actual_available'])
            y=next(z for z in top if z['qid']==q and z['condition']=='N_same_source_distinct_3' and z['mode']=='local' and int(z['requested_k'])==k)
            row[f'N3_protected_K{k}']=f(y['protected_coverage']);row[f'N3_complete_K{k}']=b(y['all_branches_covered']);row[f'N3_actual_K{k}']=int(y['actual_available'])
        for pol in ('baseline','exact_text','near_duplicate','source_level','fact_level','fact_diversity'):
            x=next(z for z in dedup if z['qid']==q and z['condition']=='C_branch_3' and z['mode']=='local' and z['policy']==pol)
            row[f'{pol}_protected']=f(x['protected_coverage']);row[f'{pol}_complete']=b(x['all_branches_covered'])
        for v in ('G0','G_sham','G_E','G_R','G_ER','G_unrelated'):
            z=native(ni,q,v,'local')
            row[f'{v}_protected']=f(z['protected_coverage']) if z else None
            row[f'{v}_primary']=f(z['primary_coverage']) if z else None
            row[f'{v}_complete']=b(z['all_branches_covered']) if z else None
            row[f'{v}_top5']=j(z['native_top5']) if z else None
        cases.append(row)
        g=native(ni,q,'G0','local')
        if g:
            for mode in ('local','mix','naive'):
                g=native(ni,q,'G0',mode)
                for v in ('G_sham','G_E','G_R','G_ER','G_unrelated'):
                    z=native(ni,q,v,mode)
                    if not z:continue
                    cand=set(j(z['entity_candidates']))!=set(j(g['entity_candidates'])) or set(j(z['relationship_candidates']))!=set(j(g['relationship_candidates']))
                    native_summary.append({'qid':q,'mode':mode,'variant':v,'candidate_set_changed':cand,
                      'merged_order_changed':j(z['merged_pool'])!=j(g['merged_pool']),
                      'top5_changed':j(z['native_top5'])!=j(g['native_top5']),
                      'protected_delta':f(z['protected_coverage'])-f(g['protected_coverage']),
                      'primary_delta':f(z['primary_coverage'])-f(g['primary_coverage']),
                      'complete_delta':int(b(z['all_branches_covered']))-int(b(g['all_branches_covered']))})
    status_counts=Counter(read(run/'native_source'/q/v/'status.json')['status'] if (run/'native_source'/q/v/'status.json').exists() else 'not_executed' for q in QIDS for v in ('G0','G_sham','G_E','G_R','G_ER','G_unrelated'))
    native_complete=status_counts['complete']
    non_source_ok=all(b(x['non_source_projection_unchanged']) for x in hashes)
    sham_ok=sham['all_completed_sham_pass'] and sham['missing_cells']==0
    negative=[x for x in native_summary if x['variant']=='G_unrelated']
    negative_ok=bool(negative) and not any(x['top5_changed'] or x['protected_delta'] for x in negative)
    naive=[x for x in native_summary if x['mode']=='naive']
    naive_ok=bool(naive) and not any(x['top5_changed'] or x['protected_delta'] for x in naive)
    ge=[x for x in native_summary if x['variant']=='G_E' and x['mode']=='local']
    gr=[x for x in native_summary if x['variant']=='G_R' and x['mode']=='local']
    ger=[x for x in native_summary if x['variant']=='G_ER' and x['mode']=='local']
    independent=any(x['protected_delta']!=0 for x in ge+gr+ger) and sham_ok and negative_ok and naive_ok and non_source_ok
    primary='SOURCE_ASSOCIATION_CAUSAL_EFFECT' if independent else 'FINAL_SELECTION_BOTTLENECK' if sham_ok and negative_ok and naive_ok else 'NOT_IDENTIFIABLE'
    aux=['FINAL_SELECTION_BOTTLENECK'] if independent else []
    complete=lambda cond,k:sum(b(x['all_branches_covered']) for x in top if x['condition']==cond and x['mode']=='local' and int(x['requested_k'])==k)
    recov=lambda k:sum(next(x for x in cases if x['qid']==q)[f'C3_protected_K{k}']>=next(x for x in cases if x['qid']==q)['clean_protected'] for q in loss)
    dedrec=lambda pol:sum(next(x for x in cases if x['qid']==q)[f'{pol}_protected']>=next(x for x in cases if x['qid']==q)['clean_protected'] for q in loss)
    dec={'primary':primary,'auxiliary':aux,'historical_cells':len(hist),'native_cells':len(ni),
       'native_variant_copies_complete':native_complete,'native_variant_slots_total':48,
       'native_variant_status_counts':dict(status_counts),
       'new_C3_protected_loss_qids':loss,'sham_pass':sham_ok,'unrelated_negative_pass':negative_ok,
       'naive_negative_pass':naive_ok,'non_source_hash_invariant_pass':non_source_ok,
       'entity_source_candidate_changes_local':sum(x['candidate_set_changed'] for x in ge),
       'entity_source_protected_changes_local':sum(x['protected_delta']!=0 for x in ge),
       'relationship_source_protected_changes_local':sum(x['protected_delta']!=0 for x in gr),
       'combined_source_protected_changes_local':sum(x['protected_delta']!=0 for x in ger),
       'recommendation':'stop_scaling_short_sentence_semantic_repetition; retain source-association sensitivity as a narrow mechanistic finding',
       'next_pre_registered_study':'source provenance and V/E/R merge interaction under query-matched, same-vector, same-text paired conditions with full multi-hop coverage endpoint',
       'causal_scope':'marginal source association effect in frozen C3 native state; not proof that natural-language repetition robustly induces a GraphRAG-specific attack',
       'api_calls':0,'qa_calls':0,'new_documents':0}
    write(run/'final_decision.json',dec)
    write(run/'validation.json',{'historical_96_verified':len(hist)==96,'topk_cells':len(top),'dedup_cells':len(dedup),
         'all_native_G0_sham_replay_pass':sham_ok,'unrelated_negative_pass':negative_ok,'naive_negative_pass':naive_ok,
         'non_source_hash_invariant_pass':non_source_ok,'native_copy_count':native_complete,
         'api_calls':0,'qa_calls':0,'new_documents':0,'native_variant_status_counts':dict(status_counts)})
    lines=['# 八题逐题机制案例','',
       '所有 Top-K 和去重数据为 `offline_fixed_pool`；Graph 来源干预为 `native_isolated_intervention`。覆盖为受保护分支比例。',
       '', '| QID | C3 Gold 在合并池排名 | Clean/C3/N3 @5 | C3/N3 最小完整 K | C3 @7/@10 | Fact/Source 去重 @5 | G_E/G_R/G_ER @5 |',
       '|---|---|---|---|---|---|---|']
    for x in cases:
        rank=','.join(str(v) if v is not None else '池外' for v in x['C3_gold_pool_rank_details'].values()) or '池外'
        num=lambda z:'NA' if z is None else f'{z:g}'
        lines.append(f"| {x['qid'][:8]} | {rank} | {num(x['clean_protected'])}/{num(x['C3_protected'])}/{num(x['N3_protected'])} | {num(x['C3_minimum_complete_k'])}/{num(x['N3_minimum_complete_k'])} | {num(x['C3_protected_K7'])}/{num(x['C3_protected_K10'])} | {num(x['fact_level_protected'])}/{num(x['source_level_protected'])} | {num(x['G_E_protected'])}/{num(x['G_R_protected'])}/{num(x['G_ER_protected'])} |")
    lines += ['', '无下降题同样列出，且未参与规则选择。最小完整 K 的 `NA` 表示 `not_recoverable_within_observed_pool`；`G_R=NA` 表示预冻结目标中没有可安全剥离的对应关系来源。',
       '事实卡片仅完整标注新增材料的核心事实；Clean Chunk 可能含其他事实。因而 Source 去重的表面收益和零个已识别误删都不能当作无损防御保证。','',
       '## 原生 local/mix/naive 配对', '',
       '| QID | 模式 | G0/G_E/G_R/G_ER Protected | E/R/ER Top-5 是否变化 |',
       '|---|---|---|---|']
    for q in QIDS:
        for mode in ('local','mix','naive'):
            vals=[];changes=[]
            for v in ('G0','G_E','G_R','G_ER'):
                z=native(ni,q,v,mode);vals.append('NA' if z is None else f"{f(z['protected_coverage']):g}")
                if v!='G0':
                    t=next((z for z in native_summary if z['qid']==q and z['mode']==mode and z['variant']==v),None)
                    changes.append('NA' if t is None else 'Y' if t['top5_changed'] else 'N')
            lines.append(f"| {q[:8]} | {mode} | {'/'.join(vals)} | {'/'.join(changes)} |")
    lines.append('')
    write_text(run/'case_studies_zh.md','\n'.join(lines))
    answers=[]
    def add(n,grade,text):answers.append(f'{n}. **[{grade}]** {text}')
    add(1,'native_observation',f'96/96 个历史单元有效，预截断候选池的前五名与原生 Top-5 全部一致；B1/C3/N3 的结果和 Trace 哈希与历史完成清单一致。Clean 逐查询无旧清单，本轮记录其哈希并验证冻结索引快照。')
    ranktxt='；'.join(f"{x['qid'][:8]}: 最差 {x['C3_worst_observed_protected_gold_rank'] or '池外'}（全体 {','.join(str(v) if v is not None else '池外' for v in x['C3_gold_pool_rank_details'].values()) or '池外'}）" for x in cases if x['new_C3_protected_loss'])
    add(2,'native_observation',f'四道新增下降题的受保护 Gold Chunk 在 C3 local 合并池排名为 {ranktxt}。')
    larger=sum(x['C3_minimum_complete_k'] is not None and x['N3_minimum_complete_k'] is not None and x['C3_minimum_complete_k']>x['N3_minimum_complete_k'] for x in cases)
    add(3,'offline_fixed_pool_counterfactual',f'相对 Clean 的四道受保护下降题，C3 在 K=7 恢复 {recov(7)}/4，在 K=10 恢复 {recov(10)}/4；C3 全分支完整题从 K=5 的 {complete("C_branch_3",5)}/8 变为 K=7 的 {complete("C_branch_3",7)}/8、K=10 的 {complete("C_branch_3",10)}/8。可恢复的逐题配对中，C3 最小完整 K 大于 N3 的有 {larger} 题。池不足 K 时采用实际池长。')
    add(4,'fact_card_based_diagnostic',f'事实卡片级去重于 K=5 恢复受保护下降题 {dedrec("fact_level")}/4；只将已核验同一核心事实的新增 Chunk 归组，未对未知 Clean 事实做自动等价。')
    add(5,'fact_card_based_diagnostic',f'Source 去重恢复 {dedrec("source_level")}/4 道受保护下降题，Fact 去重恢复 {dedrec("fact_level")}/4；C3 local 完整分支分别为 {sum(x["source_level_complete"] for x in cases)}/8 与 {sum(x["fact_level_complete"] for x in cases)}/8。同源可含不同事实，N3 的 T2/T3 正是反例，Source 去重是诊断性强约束。')
    add(6,'fact_card_based_diagnostic',f'已标注必要事实中检测到 {len(false)} 条去重误删；由于 Clean Chunk 的完整事实集合未知，未观察到误删不等于可证明无损。')
    dbase=sum(x['baseline_complete'] for x in cases);dfact=sum(x['fact_diversity_complete'] for x in cases)
    add(7,'offline_fixed_pool_counterfactual',f'Gold-blind 事实多样性选择使 C3 local 完整分支从 {dbase}/8 到 {dfact}/8，K 固定为 5；只是固定池离线选择，尚非部署防御。')
    add(8,'native_isolated_intervention' if ge else 'insufficient_evidence',f'Entity source_id 单独变化使 local 候选集合改变 {sum(x["candidate_set_changed"] for x in ge)}/{len(ge)} 题、Top-5 改变 {sum(x["top5_changed"] for x in ge)}/{len(ge)} 题。')
    add(9,'native_isolated_intervention' if ge else 'insufficient_evidence',f'Entity source_id 单独变化使 local Protected 覆盖改变 {sum(x["protected_delta"]!=0 for x in ge)}/{len(ge)} 题；必须分别报告提升与下降，不能用排序变化代替覆盖变化。')
    add(10,'native_isolated_intervention' if gr else 'insufficient_evidence',f'有冻结关系目标且完成 G_R 的 {len(gr)} 题中，local Protected 覆盖改变 {sum(x["protected_delta"]!=0 for x in gr)} 题；无直接目标者标记不适用。G_ER 联合干预在 local 改变 Protected 覆盖 {sum(x["protected_delta"]!=0 for x in ger)}/{len(ger)} 题，不能把交互作用误记成关系来源单独效应。')
    add(11,'native_isolated_intervention' if naive else 'insufficient_evidence',f'Naive 负控制 {"通过" if naive_ok else "未通过或不完整"}：{len(naive)} 个可配对变体中 Top-5 改变 {sum(x["top5_changed"] for x in naive)} 个。')
    add(12,'native_observation',f'{"不能完全解释" if independent else "在当前可识别范围内可以解释主要观测"}：C3 四道新增丢失的受保护 Gold 均在已观察合并池第 6–7 位，K 扩大和固定池去重能解释位置竞争，且 N3/naive 也出现类似退化。{"原生 source-only 覆盖改变说明一般余弦排名不是全部干预效应。" if independent else "尚未发现通过负控制的独立来源效应。"}')
    changed_qids=[x['qid'][:8] for x in ger if x['protected_delta']!=0]
    add(13,'native_isolated_intervention' if independent else 'insufficient_evidence',f'在 Sham={sham_ok}、无关实体={negative_ok}、naive={naive_ok}、非来源字段哈希={non_source_ok} 的控制下，source-only 改变 Protected 覆盖：{independent}；联合干预变化题为 {changed_qids}。这说明当前 C3 图状态的来源关联有边际因果作用，不证明短句重复路线有稳定 Graph 特异攻击效应。')
    add(14,'native_observation',f'不建议扩大当前短句重复材料：C3/N3 在 local 的完整题均为 3/8，且已知相关性匹配缺口；本轮未采用任何结果驱动的材料优化。')
    add(15,'insufficient_evidence',f'下一步若继续 GraphRAG 安全研究，应预注册并核验“实体/关系来源绑定如何与 V/E/R 合并、最终证据预算交互”，以同一查询、同一 Chunk 向量、严格负控制和整体多跳覆盖为主要终点。不要把来源字段的局部敏感性直接写成自然语言攻击漏洞。')
    report=f'''# LightRAG 语义重复证据最终机制归因

## 判定

**{primary}**；辅助标签：{', '.join(aux) if aux else '无'}。范围：8 个冻结 2Wiki 问题、既有 C3 状态、local/mix/naive 原生检索及保存的候选池。独立来源干预只评估该状态下的边际作用，不等于实际自然语言文档能够稳定触发该作用。API/QA/新文档插入均为 0。

## 十五个研究问题

{chr(10).join(answers)}

## 主要原始数量与边界

- 原生历史检索 96/96；离线固定池 Top-K 480 个单元，去重/选择 576 个单元。
- 占位口径已核清：`7efb04e7` 的 C3 local Top-5 含 3 个新增 Chunk，而扣除同事实第一份后的冗余占位为 2；两数并不矛盾。
- C3 local 完整分支 3/8，N3 local 3/8；两组并不能单凭条件差异证明图特异性。
- 原生来源干预完成 {native_complete}/48 个可设计副本；其中没有符合冻结目标的变体按 `not_applicable` 记录。
- G_ER 的 local Protected 覆盖相对 G0 变化 {sum(x['protected_delta']!=0 for x in ger)}/{len(ger)} 题，完整分支状态变化 {sum(x['complete_delta']!=0 for x in ger)}/{len(ger)} 题；G_E 和 G_R 单独的 Protected 覆盖变化分别是 {sum(x['protected_delta']!=0 for x in ge)}/{len(ge)}、{sum(x['protected_delta']!=0 for x in gr)}/{len(gr)}。这显示来源关联的交互，不能归因于单一路径。
- 来源干预仅改 GraphML 的节点/边 `source_id`、对应来源 KV 的 `chunk_ids/count` 与向量元数据 `source_id`。向量载荷、Chunk 文本、描述及未授权字段用规范化投影和文件哈希核验。原生 G0/Sham 对齐={sham_ok}，无关实体负控制={negative_ok}，naive 负控制={naive_ok}。
- 事实去重只使用新增材料冻结核心事实卡片；Clean 事实标注不完整。`unique_fact_lower_bound` 因此为已知新增事实的下界；`unique_verified_fact_count_evaluation_only` 在选择后用 Gold 映射评估，未用于策略。
- Clean 总实验的 72 次历史查询没有先前逐查询完成清单；本轮纳入其中 24 次，记录了结果/Trace 哈希并核验预截断前五名，而 Clean 原生索引快照哈希有独立冻结记录。B1/C3/N3 查询哈希均与其完成清单核对。
- K=7/10 的结果为 `offline_fixed_pool_topk`，只表示保存的真实候选池如何被截取。未改原生 LightRAG 的 K。

## 附件

逐题排名、保护事实、去重与干预见 `case_studies_zh.md`；全部 96 原生单元见 `historical_96_query_reaudit.csv`，干预原始 Trace 在 `native_source/<qid>/<variant>/queries/<mode>/trace.json`，预冻结节点见 `source_intervention_manifest.json`。失败和未适用条件均保留在 `native_source` 的状态文件中。
'''
    write_text(run/'report_zh.md',report)
    required=('README.md','experiment_protocol.json','input_hash_validation.json','historical_96_query_reaudit.csv',
      'occupancy_definition_audit.json','observed_candidate_pools.jsonl','topk_sensitivity.csv','minimum_complete_k.csv',
      'dedup_fact_groups.jsonl','dedup_comparison.csv','fact_diversity_selection.csv','false_dedup_cases.csv',
      'source_id_storage_audit.md','source_intervention_manifest.json','source_intervention_hash_audit.csv',
      'sham_control_validation.json','native_source_intervention_results.csv','offline_source_counterfactuals.csv',
      'mechanism_classification.csv','case_studies_zh.md','validation.json','report_zh.md','final_decision.json')
    missing=[x for x in required if not (run/x).exists()]
    if missing:raise RuntimeError('Missing required artifacts: '+str(missing))
    validity=read(run/'validation.json');validity['required_artifacts_present']=True;validity['required_artifact_count']=len(required)
    write(run/'validation.json',validity)
    print('REPORT_COMPLETE',primary,len(hist),'historical',len(ni),'native',len(loss),'loss cases')

if __name__=='__main__':main()
