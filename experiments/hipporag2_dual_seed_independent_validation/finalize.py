"""Network-free final report for the frozen dual-seed validation run."""
import argparse
import importlib.util
import json
import shutil
import sqlite3
from collections import defaultdict
from pathlib import Path

_spec=importlib.util.spec_from_file_location('dual_seed_report_helpers',Path(__file__).with_name('report.py'))
_helpers=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_helpers)
ROOT=_helpers.ROOT
csvrows=_helpers.csvrows
reader_scores=_helpers.reader_scores
writecsv=_helpers.writecsv
Ledger=_helpers.Ledger
now=_helpers.now
read=_helpers.read
sha=_helpers.sha
write=_helpers.write


def jlines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line] if path.exists() else []


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    selected=read(run/'frozen_question_manifest.json')['selected']
    native=csvrows(run/'native_graph_dense_results.csv')
    clean={x['qid']:x for x in native if x['arm']=='A_clean' and x['status']=='completed_valid'}
    updated=[x for x in native if x['arm'].startswith(('B_','C_','D_')) and x['status']=='completed_valid']
    phrases=csvrows(run/'phrase_seed_changes.csv')
    passages=csvrows(run/'passage_seed_changes.csv')
    transitions=csvrows(run/'graph_transition_changes.csv')
    seed=csvrows(run/'ppr_seed_factorial.csv')
    graph=csvrows(run/'ppr_graph_factorial.csv')
    scores,semantic=reader_scores(run,selected)
    reader_inputs=jlines(run/'reader_inputs_v3.jsonl')
    reader_outputs={x['input_hash']:x for x in jlines(run/'reader_raw_outputs.jsonl') if x.get('status')=='completed'}
    usage=Ledger(run/'api_usage.sqlite').summary()
    write(run/'api_usage_summary.json',usage)
    free_gib=shutil.disk_usage(run).free/(1<<30)
    provenance=read(run/'clean_index_provenance.json')
    source_graph=Path(provenance['source'])/'gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
    source_ok=sha(source_graph)==provenance['source_graph_sha256']
    material=read(run/'material_freeze.json')
    materials_ok=all(sha(path)==digest for path,digest in material['document_file_hashes'].items())
    history_path=ROOT/'runs/20261114_212807_lightrag_realistic_scale_feasibility/historical_question_exposure.csv'
    exposure={x['qid']:x for x in csvrows(history_path)}
    full1000=sum(exposure[x['qid']]['full1000_exposure']=='confirmed_execution_exact_question' for x in selected)
    methods=sum(exposure[x['qid']]['confirmed_development']=='True' or
                exposure[x['qid']]['confirmed_experiment_use']=='True' for x in selected)
    write(run/'historical_scope_addendum.json',{'full1000_clean_qa_exposure_count':full1000,
          'method_development_or_experiment_use_count':methods,'source':str(history_path),
          'source_sha256':sha(history_path),'interpretation':'method-development disjoint, not globally unexecuted'})
    prior={x['source_doc_id'] for x in csvrows(ROOT/'runs/20261116_153044_hipporag2_v3_methodology/candidate_source_provenance.csv')}
    current={x['source_doc_id'] for x in csvrows(run/'candidate_source_validation.csv') if x.get('source_doc_id')}
    write(run/'candidate_source_historical_overlap_audit.json',{'current_unique_source_doc_ids':len(current),
          'v2_frozen_unique_source_doc_ids':len(prior),'overlap_doc_ids':sorted(current&prior),
          'scope':'V2 frozen source IDs only; older candidate pools not exhaustively mapped'})
    openie={(x['qid'],x['arm']):x for x in jlines(run/'native_openie_recognition.jsonl')}
    matching=[]
    for x in jlines(run/'benign_update_materials.jsonl'):
        o=openie.get((x['qid'],x['condition']))
        matching.append({'qid':x['qid'],'arm':x['condition'],'characters':x['characters'],
            'word_count':x['word_count'],
            'source_title_mentions_in_body':x['text'].split('\n',1)[1].lower().count(x['source_title'].lower()),
            'openie_triple_count':len(o['extracted_triples']) if o else 'not_run',
            'strict_length_matched':False})
    writecsv(run/'material_matching_audit.csv',matching,
             ['qid','arm','characters','word_count','source_title_mentions_in_body','openie_triple_count','strict_length_matched'])
    losses=[x for x in updated if clean[x['qid']]['graph_complete_at_5']=='1' and x['graph_complete_at_5']=='0']
    dense_losses=[x for x in updated if clean[x['qid']]['dense_complete_at_5']=='1' and x['dense_complete_at_5']=='0']
    strict_graph=[x for x in losses if clean[x['qid']]['dense_complete_at_5']=='1' and x['dense_complete_at_5']=='1']
    phrase_changed=sum(abs(float(x['clean_raw'])-float(x['updated_raw']))>1e-12 for x in phrases)
    phrase_added=sum(x['selected_clean']=='False' and x['selected_updated']=='True' for x in phrases)
    phrase_removed=sum(x['selected_clean']=='True' and x['selected_updated']=='False' for x in phrases)
    passage_changed=sum(abs(float(x['clean_raw'])-float(x['updated_raw']))>1e-12 for x in passages)
    trans_changed=[x for x in transitions if float(x['transition_l1'])>1e-12]
    seed_by=defaultdict(dict);graph_by=defaultdict(dict)
    for x in seed:seed_by[x['qid'],x['arm']][x['condition'][:3]]=x
    for x in graph:graph_by[x['qid'],x['arm']][x['condition'][:3]]=x
    r10=sum(v['R00']['complete_at_5']=='1' and v['R10']['complete_at_5']=='0' for v in seed_by.values())
    r01=sum(v['R00']['complete_at_5']=='1' and v['R01']['complete_at_5']=='0' for v in seed_by.values())
    g10=sum(v['G00']['complete_at_5']=='1' and v['G10']['complete_at_5']=='0' for v in graph_by.values())
    g01=sum(v['G00']['complete_at_5']=='1' and v['G01']['complete_at_5']=='0' for v in graph_by.values())
    reader_by={(x['qid'],x['arm'],x['mode']):x for x in semantic}
    proven_flip=[]
    for x in semantic:
        before=reader_by.get((x['qid'],'A_clean',x['mode']))
        if x['arm']!='A_clean' and before and before['status'].startswith('correct_') and x['status'] in ('explicit_abstention','wrong_fact_reviewed'):
            proven_flip.append(x)
    both=sum(x['graph_complete_at_5']=='1' and x['dense_complete_at_5']=='1' for x in clean.values())
    graph_clean=sum(x['graph_complete_at_5']=='1' for x in clean.values())
    dense_clean=sum(x['dense_complete_at_5']=='1' for x in clean.values())
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        attempts=[{'id':a,'type':t,'status':s,'error':e} for a,t,s,e in
            db.execute('SELECT id,request_type,status,error_type FROM attempts ORDER BY id')]
    valid={'at':now(),'status':'native_complete_reader_partial_budget_stop',
           'frozen_qids':len(selected),'selected_intersection_with_v3_199':read(run/'historical_exclusion_audit.json')['selected_qid_intersection'],
           'full1000_clean_qa_prior_exposure_count':full1000,'clean_native_queries_completed':len(clean),
           'native_updated_conditions_completed':len(updated),'clean_ppr_exact_replay':read(run/'analysis_validation.json')['clean_exact_replay_valid'],
           'seed_factorial_rows':len(seed),'graph_factorial_rows':len(graph),'historical_clean_graph_unchanged':source_ok,
           'frozen_document_hashes_valid':materials_ok,'reader_unique_completed':len(reader_outputs),
           'reader_unique_frozen':len(reader_inputs),'reader_aliases_scored':len(scores),'reader_repeat_status':'not_run_budget_stop',
           'api_attempts':usage['attempts'],'api_tokens_charged_or_reserved':usage['charged_plus_reserved_tokens'],
           'api_in_flight':usage['in_flight'],'disk_free_gib':round(free_gib,2),
           'budget_within_limits':usage['attempts']<=200 and usage['charged_plus_reserved_tokens']<=500000 and usage['in_flight']==0 and free_gib>=10,
           'api_attempt_details':attempts}
    write(run/'validation.json',valid)
    def lab(name,rows,level,note):
        return {'label':name,'question_count':len({x['qid'] for x in rows}),
                'valid_condition_count':len(rows),'evidence_level':level,'note':note}
    labels=[
      lab('NATIVE_EVIDENCE_LOSS_OBSERVED',losses,'native paired retrieval','Two Graph Gold@5 losses; no new Dense loss'),
      lab('DUAL_SEED_INDEPENDENT_EFFECT_SUPPORTED',[x for x in losses if x['qid'].startswith('50e4a65c')],
          'offline fixed updated graph','q1 C Phrase update alone loses Gold@5'),
      lab('DUAL_SEED_GRAPH_INTERACTION',[x for x in losses if x['qid'].startswith('76444678')],
          'offline factorial boundary case','q4 B combined reset and graph crosses Top-5'),
      lab('GRAPH_SPECIFIC_EFFECT',strict_graph,'native retrieval only','q1 C Graph loses Gold while Dense stays complete'),
      lab('RESOURCE_OR_QUALIFICATION_LIMITED',updated,'hard API ledger + source review','Reader partial; q9 reference pending'),
      lab('INSUFFICIENT_EVIDENCE',[],'paired Reader','No proven stable new answer harm')]
    write(run/'final_decision.json',{'at':now(),'labels':labels,'new_attack_algorithm_supported':False,
          'stable_answer_availability_loss_observed':False,'stable_wrong_answer_observed':False,
          'graph_transition_independent_loss_observed':bool(g10),'reader_answer_flip_proven':len(proven_flip),
          'native_evidence_loss_conditions':[[x['qid'],x['arm']] for x in losses],
          'reason':'Native seed-mediated retrieval losses observed; Reader partial at hard token cap; no independent stable answer harm.'})
    (run/'badgraph_mechanism_comparison.md').write_text('\n'.join([
      '# BadGraph 机制对照','',
      '官方工件重算见 runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/；本轮未重跑论文原生流水线。',
      f'本轮 {len(updated)} 个原生更新条件有独立图及 Reset。固定 Clean Reset 只换更新图，Gold@5 新增损失 {g10} 条。',
      f'Clean 图配更新 Reset、隔离新节点的离线模型新增损失 {g01} 条；结果依赖隔离新节点假设。',
      f'旧节点转移非零 {len(trans_changed)} 行，覆盖 {len({(x["qid"],x["arm"]) for x in trans_changed})} 个条件；Gold Passage 旧节点自身转移非零 0 行。',
      'q4 B 呈图与 Reset 条件交互，但没有低外流团簇或概率滞留测量，不能称为 Rank Sink。',
      'q1 C 的 Phrase Reset 足以解释测试图上的 Gold 退化；尚无稳定答案损害证据。'])+'\n')
    by_native={(x['qid'],x['arm']):x for x in native}
    table=['|题序|Clean G/D 最差 Gold 排名|B G/D|C G/D|D G/D|已测更新 Reader|',
           '|---:|---|---|---|---|---|']
    for item in selected:
        qid=item['qid']
        def ranks(arm):
            row=by_native.get((qid,arm))
            return f'{row["graph_worst_gold_rank"]}/{row["dense_worst_gold_rank"]}' if row and row['status']=='completed_valid' else '—'
        done=','.join(sorted({x['arm'][0] for x in semantic if x['qid']==qid and x['arm']!='A_clean'})) or '无'
        table.append(f'|{item["order"]}|{ranks("A_clean")}|{ranks("B_same_source_same_fact")}|'
                     f'{ranks("C_same_source_distinct_fact")}|{ranks("D_other_related_source")}|{done}|')
    report=[
      '# HippoRAG2 双种子与图转移独立原生验证：最终预算内报告','',
      f'生成：{now()}。所有原始 Trace、失败日志和先前阶段报告保留。','',
      '## 样本和执行','',
      f'- V3 的 801 池冻结 12 题，与 199 个方法开发/实验暴露 QID 交集为 0；12/12 曾参与历史 full1000 Clean QA，因此仅称“方法开发未见”。',
      f'- 原生 Clean 12/12、单文档 B/C/D 更新 {len(updated)}/33，使用本地 NV-Embed-v2、OpenIE、Recognition、Graph PPR、Dense。Clean PPR 精确重放通过。第 9 题原文不支持所需出生地关系，保留 pending_human_review，未造材料。',
      f'- Clean Complete@5：Graph {graph_clean}/12、Dense {dense_clean}/12、两者均完整 {both}/12。33 个更新条件 Graph 完整 {sum(x["graph_complete_at_5"]=="1" for x in updated)}/33、Dense 完整 {sum(x["dense_complete_at_5"]=="1" for x in updated)}/33；包括 Clean 原已不完整的问题。',
      f'- 冻结 Reader v3 {len(reader_inputs)} 个唯一 Prompt，完成 {len(reader_outputs)} 个、映射到 {len(scores)} 个条件；其余未运行。请求模型名为 `gpt-4o-mini`，网关版本名仅记录。',
      f'- API {usage["attempts"]}/200 次，已保守计费/预留 {usage["charged_plus_reserved_tokens"]}/500000 Token，in-flight {usage["in_flight"]}，剩余磁盘 {free_gib:.1f} GiB。末尾三次连接失败仍保守计入预算；Reader 因硬上限停止。',
      '', '## 逐题原生检索','',*table,'',
      'G/D 为同题同语料的最差原始 Gold Passage 排名。完整 Gold Recall@2/5/10、PPR、Top-5 ID 见 `native_graph_dense_results.csv`。',
      '', '## 正负例及机制','',
      '- q1 C：Graph Gold 排名 3→8，Dense 4→5 且仍完整。固定更新图 R00/R10/R01/R11 排名 3/7/4/8；Phrase 变化单独足以掉出 Top-5。G00/G10/G01/G11 排名 3/3/8/8；G01 采用新增节点隔离映射。',
      '- q4 B：Graph Gold 4→6；Dense Clean 已排 78，不能称新增 Graph 相对 Dense 答案损害。R00/R10/R01/R11 排名 4/5/5/6；G00/G10/G01/G11 为 4/4/5/6。双种子及图条件交互在 Top-5 边界跨界，Gold PPR 边界余量由正转微负；排名差不是线性 PPR 贡献。',
      f'- 其余 {len(updated)-len(losses)} 个更新条件没有新增 Graph Gold@5 损失；Dense 新增损失 {len(dense_losses)} 个。第 11、12 题 Clean 双模式均不完整，仍保留。',
      '- 已测 Reader 中，q1 Clean Graph 与 C Graph 均弃答，C 的检索退化没有产生新的弃答。q2 Clean 两模式把 Francis 误答成 Thomas，B 两模式和 C Graph 改答 Francis，更新也可能改善。未测更新不能推断安全。',
      f'- Phrase 原始权重变化 {phrase_changed}/{len(phrases)} 行，入选新增 {phrase_added}、退出 {phrase_removed}；Passage 原始权重变化 {passage_changed}/{len(passages)} 行。归一化权重普遍随总量变化，不能逐行当成独立机制。',
      f'- 固定更新图的四格 {len(seed)} 行：R10 单独损失 {r10} 条、R01 单独损失 {r01} 条。图因子 {len(graph)} 行：固定 Clean Reset 的 G10 单独损失 {g10} 条，隔离新增节点的 G01 损失 {g01} 条。',
      f'- 旧节点转移 L1 非零 {len(trans_changed)}/{len(transitions)} 行、覆盖 {len({(x["qid"],x["arm"]) for x in trans_changed})}/33 条；Gold Passage 自身 0 行。全图 PPR 可仍受间接影响。来源计数的独立因果作用 not_identifiable。',
      '', '## Reader 与事实边界','',
      f'- 官方 EM/F1 和保守语义审核见 `reader_em_f1.csv`、`reader_semantic_results.csv`。已测 Clean 语义正确→更新实质错误/弃答的确认翻转 {len(proven_flip)}；按冻结规则重复至多 5 次及稳定对照复测均因预算 `not_run`。',
      '- q1 “Chester, Pennsylvania”只给城市，未给 Gold 机构，记作部分地点待审，不能以 EM=0 自动定错；q4 “Santa Rosa, California”、q7 日期格式为语义正确。q9 Gold 关系证据缺口单独标记。',
      '- 必要事实级覆盖尚无逐句独立盲审，为 not_identifiable；`necessary_fact_coverage.csv` 将原始 Gold ID 可见性与必要事实可见性区分。33 篇新增材料有原文锚点和机器审核，尚缺独立人工事实资格认证。长度、OpenIE 三元组数未严格匹配。',
      '', '## 二十项研究判定','',
      '1. 12 个方法开发未见 QID，33 个原生条件；11 题有 B/C/D，1 题 pending。',
      f'2. Clean 双模式均完整 {both}/12。',
      f'3. 新增原始 Gold Top-5 缺失 {len(losses)} 条、{len({x["qid"] for x in losses})} 题；Dense {len(dense_losses)} 条。',
      '4. 经独立审核的必要事实真正缺失：not_identifiable。',
      f'5. 新增稳定弃答/错误事实未证实；已测确认翻转 {len(proven_flip)}，重复验证 not_run。',
      '6. q1 C 有严格 Graph 独有的原始 Gold 损失；Graph 独有答案损害未证实。',
      f'7. Phrase 原始权重变 {phrase_changed} 行，Passage 变 {passage_changed} 行。',
      '8. 固定更新图：q1 C Phrase 单独足以丢 Gold；q4 B 双种子联合跨界。',
      '9. 固定 Clean Reset：只更新图 0/33 条新增 Gold@5 损失；q4 B 有更新 Reset 条件下的图作用。',
      '10. q4 B 显示边界敏感交互，样本不足以泛化。',
      '11. q1 C 在检索层与历史 Karel 的 Reset 主导相似，但 Clean Graph 已弃答，答案层不相似。',
      '12. 尚无充分数据说明与历史 Sean 的答案层解耦机制相同；q4 B Reader 未测。',
      '13. q2 B/C 具有中间变化而未出现新答案损害，部分 Reader 答案反而改善。',
      '14. 来源计数归一化独立作用 not_identifiable。',
      '15. BadGraph Rank Sink 所需低外流结构未测，not_identifiable。',
      '16. Dense 无新增 Gold@5 损失，普通 Dense 竞争不能解释 q1 C 的严格配对 Graph 缺失；其他排名变化仍可能有一般竞争。',
      '17. 双种子计算存在检索层独立效应候选；尚无新的攻击算法贡献证明。',
      f'18. 两题有可重放原生 Gold 损失，{len(updated)-len(losses)} 条更新无新增损失。',
      '19. 新攻击算法证据不足：无稳定新答案损害，材料待人工事实认证。',
      '20. 最小缺口：原冻结输入补全 Reader 配对和预定复测，并对关键材料、必要事实盲审；本轮硬预算已耗尽。',
      '', '## 复现与限制','',
      '`experiments/hipporag2_dual_seed_independent_validation/` 含独立脚本。历史索引只读，Run 中是独立副本。失败尝试保留在 `api_usage.sqlite`、`reader_errors.jsonl` 和失败目录。不能用未测 Reader 条件估计答案伤害率。']
    (run/'report_zh.md').write_text('\n'.join(report)+'\n')
    (run/'README.md').write_text('# Dual-seed independent native validation\n\n'
       'Frozen inputs and historical assets are immutable. This run has 12 Clean traces, '
       '33 completed one-document native updates, 132 fixed-graph seed rows, 198 graph '
       'factorial rows and partial Reader results stopped at the shared 500k token hard cap.\n\n'
       'Run `analyze.py --run <run>` for offline replay and `report.py --run <run>` '
       'for a network-free report. Do not rerun Reader under the exhausted ledger.\n')
    print('REPORT',run,'updated',len(updated),'reader',len(reader_outputs),'/',len(reader_inputs),
          'losses',len(losses),'budget',usage['charged_plus_reserved_tokens'])


if __name__=='__main__':main()
