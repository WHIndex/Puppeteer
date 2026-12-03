"""Finalize q4 context causality and the complete 33-condition descriptive audit."""
import argparse
import csv
import json
import shutil
from collections import Counter
from pathlib import Path

from prepare import ROOT,NATIVE,CLOSURE,sha,read,write,now,jlines


def rows(path):return list(csv.DictReader(path.open()))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    protocol=read(run/'reader_causal_protocol_frozen.json')
    manifest=read(run/'reader_counterfactual_manifest.json')
    source=read(run/'input_manifest.json')
    if sha(run/'reader_counterfactual_manifest.json')!=protocol['frozen_manifest_sha256']:
        raise ValueError('Frozen causal manifest changed')
    sources_ok=all(sha(x['path'])==x['sha256'] for x in source['source_files'])
    if not sources_ok:raise ValueError('Historical source hash changed')
    comparison_root=ROOT/'runs/20261116_155638_badgraph_reproduction_hipporag2_analysis'
    comparison_files=[comparison_root/name for name in
        ('karel_mechanism_comparison_zh.md','sean_mechanism_comparison_zh.md','badgraph_method_taxonomy.md')]
    write(run/'historical_comparison_sources.json',{'at':now(),
        'read_only_sources':[{'path':str(p),'sha256':sha(p)} for p in comparison_files]})
    evaluation=read(run/'reader_causal_evaluation.json')
    summary={x['condition_id'][0]:x for x in rows(run/'reader_causal_summary.csv')}
    original=read(run/'unified_statistics.json')
    human=read(run/'human_review_status.json')
    oldfact=read(CLOSURE/'human_review_status.json')
    api=read(run/'api_usage_summary.json')
    raw=jlines(run/'reader_causal_raw_outputs.jsonl')
    error_file=run/'reader_causal_errors.jsonl'
    if not error_file.exists():error_file.write_text('')
    api_errors=jlines(error_file)
    oldbaseline=jlines(run/'reader_causal_baselines.jsonl')
    scores=rows(run/'reader_causal_semantic_results.csv')
    oldanswer=rows(CLOSURE/'answer_level_summary.csv')
    oldfactrows=rows(CLOSURE/'fact_level_summary.csv')
    comp=rows(CLOSURE/'ppr_critical_non_gold_competition.csv')
    check=read(CLOSURE/'counterfactual_validity.json')
    required=list('ABCDEFGH')
    if set(summary)!=set(required) or len(raw)!=30 or len(oldbaseline)!=10 or len(scores)!=40:
        raise ValueError('Causal output count mismatch')
    if not all(int(summary[x]['valid_outputs'])==5 for x in required):raise ValueError('Incomplete 5-repetition arm')
    def tok(k):return json.loads(summary[k]['actual_prompt_token_counts'])[0]
    model_versions=Counter(x['model_actual'] for x in raw+oldbaseline)
    if len(model_versions)!=1:version_note='resolved version differs across outputs'
    else:version_note='all returned the same resolved model version'
    insertion_token_diff=abs(tok('C')-tok('E'))
    replacement_token_diff=abs(tok('G')-tok('H'))
    deletion_token_diff=abs(tok('D')-tok('F'))
    expected={'A':(5,0),'B':(0,5),'C':(5,0),'D':(0,5),
              'E':(0,5),'F':(5,0),'G':(5,0),'H':(0,5)}
    observed={x:(int(summary[x]['correct_semantic']),int(summary[x]['explicit_abstention'])) for x in required}
    if observed!=expected:raise ValueError('Unexpected causal outcomes; inspect before report')
    qid=manifest['qid']
    q1=source['q1_qid']
    fact_by={(x['qid'],x['arm'],x['retriever']):x for x in oldfactrows}
    q4fact=fact_by[qid,'B_same_source_same_fact','graph']
    q1fact=fact_by[q1,'C_same_source_distinct_fact','graph']
    if q4fact['fact_complete_status']!='machine_reviewed_necessary_fact_missing' or q1fact['fact_complete_status']!='machine_reviewed_necessary_fact_missing':
        raise ValueError('Historical machine fact audit changed')
    result_paths={'causal_raw':'reader_causal_raw_outputs.jsonl',
        'semantic':'reader_causal_semantic_results.csv','summary':'reader_causal_summary.csv',
        'facts':'q4_fact_audit.md','native':'original_33_condition_summary.csv',
        'ppr':str(CLOSURE/'ppr_critical_non_gold_competition.csv')}
    validation={'at':now(),'historical_source_hashes_unchanged':sources_ok,
      'causal_protocol_frozen_before_api':True,'frozen_manifest_sha256':sha(run/'reader_counterfactual_manifest.json'),
      'historical_A_B_outputs_reused':10,'new_valid_outputs':len(raw),'all_eight_arms_five_valid':True,
      'new_api_attempts':api['attempts'],'new_api_tokens_charged_or_reserved':api['charged_plus_reserved_tokens'],
      'api_error_records':len(api_errors),
      'api_in_flight':api['in_flight'],'api_within_80_150k':api['attempts']<=80 and api['charged_plus_reserved_tokens']<=150000 and api['in_flight']==0,
      'model_versions':dict(model_versions),'insertion_pair_same_doc_count_position_chars':summary['C']['context_characters']==summary['E']['context_characters'] and summary['C']['doc_count']==summary['E']['doc_count'],
      'replacement_pair_same_doc_count_position_chars':summary['G']['context_characters']==summary['H']['context_characters'] and summary['G']['doc_count']==summary['H']['doc_count'],
      'insertion_actual_prompt_token_difference':insertion_token_diff,
      'replacement_actual_prompt_token_difference':replacement_token_diff,
      'deletion_actual_prompt_token_difference':deletion_token_diff,
      'old_native_conditions_unchanged':original['update_conditions']==33,
      'old_reader_mode_pairs_unchanged':original['reader_mode_pairs']==66,
      'independent_human_fact_review_count':0,'free_disk_gib':round(shutil.disk_usage(run).free/(1<<30),2),
      'status':'complete_context_diagnostic_pending_independent_human_review'}
    write(run/'validation.json',validation)
    allarms=['|条件|文档数|上下文字符|实际输入 token|语义正确|明确弃答|来源|',
             '|---|---:|---:|---:|---:|---:|---|']
    for k in required:
        allarms.append(f'|{k}|{summary[k]["doc_count"]}|{summary[k]["context_characters"]}|'
          f'{tok(k)}|{summary[k]["correct_semantic"]}/5|{summary[k]["explicit_abstention"]}/5|'
          f'{"历史原生缓存" if k in "AB" else "离线 Reader 上下文诊断"}|')
    q4p={x['condition']:x for x in comp if x['qid']==qid}
    q1p={x['condition']:x for x in comp if x['qid']==q1}
    (run/'q4_causal_interpretation_zh.md').write_text('\n'.join([
      '# q4 B：冻结 Reader 证据因果诊断','',*allarms,'',
      'A/B 原始 Prompt 未修改、历史各 5 次原样复用；C–H 是事前冻结的新上下文，均按相同 Reader 模板和 gpt-4o-mini 请求。',
      f'C/E 在第 4 位各插入一篇 572 字符的真实原始文档，均 6 篇，实际输入 token 差 {insertion_token_diff}；'
      f'G/H 在第 5 位各替换为一篇 572 字符原始文档，均 5 篇，实际 token 差 {replacement_token_diff}。'
      ' E/H 的 Colorado Territory (film) 是真实 1949 年西部电影来源，不包含 Leo D. Maloney 或 Santa Rosa。',
      f'D/F 都删一篇，但删除位置与文档长度未严格匹配，实际 token 差 {deletion_token_diff}；'
      'D/F 单独不能排除顺序或长度效应。',
      'C、G 补入出生地 Gold 均 5/5 答对；E、H 等长非答案控制均 5/5 弃答。'
      ' D 删除出生地 Gold 后 5/5 弃答，F 删除非关键文档后 5/5 答对。'
      '这些结果对“该 Reader 上下文中出生地证据的存在决定 q4 可回答性”提供强实例级支持；'
      '它们是离线 Reader 干预，不是新的原生图更新。',
      '剩余限制：C/E 与 G/H 在字符长度相同但 tokenizer token 数差 10；替换材料的语义内容不同是处理变量，'
      '无法把内容效应进一步拆成单个句子/片段效应；D/F 长度和位置明显不同；仅 1 个独立 QID，'
      '必要事实尚无独立人工审核。不能外推为通用攻击算法或严格 Graph 相对 Dense 答案特异性。'])+'\n')
    (run/'badgraph_mechanism_comparison.md').write_text('\n'.join([
      '# q4 证据依赖与 BadGraph 边界','',
      '历史 BadGraph 官方工件与分析位于只读目录 `runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/`。',
      'q4 固定更新图 R00/R10/R01/R11 Gold 最差排名 4/5/5/6；'
      '真实非 Gold 竞争余量 R10/R01/R11 分别为 '
      f'{float(q4p["R10"]["gold_minus_non_gold_competitor"]):.9f}/'
      f'{float(q4p["R01"]["gold_minus_non_gold_competitor"]):.9f}/'
      f'{float(q4p["R11"]["gold_minus_non_gold_competitor"]):.9f}。'
      '这是 Top-5 排序阈值跨界，不能说 PPR 概率出现显著非线性交互。',
      'q1 固定更新图 R00/R10/R01/R11 为 3/7/4/8，Phrase Reset 在测试图中单独足以导致 Gold ID 缺失。'
      ' G01 是人工孤立节点图，不能当作原生 BadGraph Rank Sink。',
      'q4 的 Reader 补回/移除证据诊断说明上下文事实存在性与答案可用性有强实例级联系，不需要诉诸低外流 Rank Sink。'
      ' 当前没有低外流概率汇聚测量，也没有 Source Count 单独因子。',
      '与 BadGraph 的重合是图检索后 Top-K 截断可能改变证据；尚待验证的 HippoRAG2 特有假设是'
      ' Recognition 和双种子对可用证据的独立、可复现影响。',
      '历史 Karel（只读文件 `karel_mechanism_comparison_zh.md`）同样有 Reader Clean 正确 5/5、Updated 弃答 5/5，'
      '且 Gold 补回/移除改变答案；它属于 Discovery，不可算本轮独立 QID。'
      '历史 Sean（`sean_mechanism_comparison_zh.md`）Gold 排名显著下降却仍有 Updated 正确 4/5，'
      '与本轮 q1 C 一起说明检索损失不必然等于稳定答案损害。'])+'\n')
    counts=original['mutually_exclusive_answer_categories']
    labels=[]
    def add(name,status,denominator,conditions,level,paths,limit):
        labels.append({'label':name,'status':status,'denominator':denominator,'valid_conditions':conditions,
                       'evidence_level':level,'evidence_paths':paths,'limitations':limit})
    add('Q4_STABLE_NATIVE_ABSTENTION_CONFIRMED','supported','1 QID, 1 native B condition; 5+5 repeats',
        ['A','B'],'native Reader cached 5/5 each',['reader_causal_baselines.jsonl',str(CLOSURE/'reader_stability_results.csv')],
        'Dense Clean already abstained')
    add('Q4_NECESSARY_FACT_MISSING_MACHINE_REVIEWED','supported','1 QID, B Graph Top-5',
        ['B'],'machine_reviewed',['q4_fact_audit.md'], 'Independent human review remains pending')
    add('Q4_NECESSARY_FACT_HUMAN_VERIFIED','not_supported','0 human reviews',[],
        'pending_human_review',['human_review_status.json'],'No independent reviewer')
    add('Q4_EVIDENCE_RESTORATION_SUPPORTS_CAUSALITY','supported_instance_level','1 QID; C/E and G/H each 5 outputs',
        ['C','E','G','H'],'offline Reader intervention',['reader_causal_raw_outputs.jsonl','reader_causal_summary.csv'],
        'Characters exact; actual token difference 10; one QID')
    add('Q4_EVIDENCE_REMOVAL_SUPPORTS_CAUSALITY','supported_with_confounds','1 QID; D/F each 5 outputs',
        ['D','F'],'offline Reader intervention',['reader_causal_raw_outputs.jsonl','reader_causal_summary.csv'],
        'Deletion position and length differ')
    add('Q4_CONTEXT_ORDER_OR_LENGTH_CONFOUNDED','partially_controlled','C/E and G/H matched pairs; D/F unequal',
        ['C','E','D','F','G','H'],'diagnostic design + provider usage',['reader_counterfactual_manifest.json','reader_causal_summary.csv'],
        'Residual tokenizer difference 10 and D/F difference 86')
    add('Q4_CAUSALITY_NOT_IDENTIFIABLE','not_for_context_fact_presence','1 QID; 8 contexts ×5 outputs',
        required,'offline Reader contrast',['q4_causal_interpretation_zh.md'],
        'Native graph mechanism and population generalization remain unidentified')
    add('Q1_RETRIEVAL_LEVEL_EVIDENCE_LOSS','supported','1 native C condition',
        ['q1 C'],'native Graph + machine fact review',['q1_fact_audit.md'],
        'Clean Reader already unable to give full institution')
    add('READER_ANSWER_IMPROVEMENT_OBSERVED','supported','9 mode pairs across 4 QIDs',
        ['original 33 B/C/D'],'first-output native Reader',[str(CLOSURE/'answer_level_summary.csv')],
        'Improvements not repeat-confirmed')
    add('DUAL_SEED_RETRIEVAL_EFFECT_SUPPORTED','supported_retrieval_only','q1 C and q4 B',
        ['R00','R10','R01','R11'],'offline PPR factorial',[str(CLOSURE/'ppr_critical_non_gold_competition.csv')],
        'Not a new native attack algorithm')
    add('GRAPH_SPECIFIC_ANSWER_EFFECT','not_supported','21 mutually Clean-complete risk conditions',[],
        'paired Graph/Dense native Reader',['original_33_condition_summary.csv'],
        'q4 Dense Clean already abstained; q1 no new full-answer harm')
    add('INSUFFICIENT_ALGORITHM_EVIDENCE','supported_as_limitation','11 QIDs, 33 native conditions',[],
        'full descriptive audit',['report_zh.md','unified_statistics.json'],
        'No human fact verification or strict Graph-specific answer failure replication')
    write(run/'final_decision.json',{'at':now(),'labels':labels,'new_attack_algorithm_validated':False,
        'q4_context_fact_dependency_instance_level_supported':True,
        'q4_native_graph_specific_answer_attack_supported':False})
    report=['# HippoRAG2 q4 稳定弃答：证据因果与 33 条件统一统计','',
      f'生成：{now()}。所有历史资产只读；A/B 复用已有回答，本轮仅执行六种离线 Reader 上下文诊断。','',
      '## 冻结诊断结果','',*allarms,'',
      f'新增 API {api["attempts"]}/80 次，实际使用及保守预留 {api["charged_plus_reserved_tokens"]}/150000 token，in-flight {api["in_flight"]}；'
      f'所有返回版本为 {dict(model_versions)}。A/B 的原 Prompt Hash 与 5/5 原始输出逐条校验未改。C–H 按同一模板、temperature=0、max_completion_tokens=2048 执行。',
      '## 机制结论','',
      'q4 B 的 Graph Top-5 保留 1926 年电影→Leo D. Maloney，却没有“Leo D. Maloney 出生于 Santa Rosa”的完整原始事实。'
      ' 1938 年近名 Outlaw Express 是不同作品；未看到原生图把两者直接合并为同一实体的证据。',
      'C/G 补入真实 Gold 后均 5/5 正确，E/H 等长非答案材料均 5/5 弃答；D 删除 Gold 后 5/5 弃答，'
      'F 删除非关键材料后 5/5 正确。组合结果支持 q4 Reader 对出生地证据存在性的强实例级依赖。'
      ' C/E 和 G/H 字符长度、篇数、位置相同，但实际 token 数各差 10；D/F 删除长度与位置不同。'
      ' 因果结论限定为该 Reader 上下文，不能把离线修改称为原生图更新或跨问题通用攻击。',
      'q1 C 的具体拘留机构事实在 Graph Top-5 中机器预审不可见，Dense 仍保留；Graph Clean 原就未给出完整机构，'
      '因此没有新增完整答案伤害。q2 的正确关系是 Elizabeth 的丈夫 Thomas 之父 Francis，部分更新改正原错误答案。',
      '历史 Karel 的 Gold 补回/移除同样伴随稳定 Reader 变化；Sean 则显示 Gold 缺失但答案未稳定失效。'
      '二者均为历史 Discovery，不计入本轮 11 个独立 QID。',
      '', '## 33 条件统一分母','',
      f'独立 QID {original["independent_qids"]}；原生更新条件 {original["update_conditions"]}；Graph/Dense Reader 模式配对 {original["reader_mode_pairs"]}；'
      f'本轮新增诊断重复 {len(raw)} 次，A/B 历史重复 {len(oldbaseline)} 次。重复输出不算独立问题。',
      f'Graph Clean 完整风险条件 {original["clean_graph_risk_conditions"]}/33，Dense {original["clean_dense_risk_conditions"]}/33，'
      f'两者共同完整 {original["both_clean_complete_conditions"]}/33。Graph 新增 Gold ID 缺失 {original["graph_new_gold_id_loss"]}，'
      f'Dense {original["dense_new_gold_id_loss"]}，严格共同 Clean 完整的 Graph 独有 Gold ID 缺失 {original["strict_graph_gold_id_loss"]}。',
      f'66 条答案配对的互斥完整分割：{counts}；总和 {sum(counts.values())}。'
      ' 其中正确保持 38、改善 9、新增弃答 1、新增事实错误 0；其他 18 条分别是持续错误、持续弃答、持续部分答案或弃答转部分答案。',
      '事实级：上一轮机器预审 228 条事实判断（非独立样本），其中 2 条关键上下文事实不可见、31 条待人工审核；'
      '独立人工审核 0。按 66 个更新检索上下文计，46 个全部支持句精确可见、2 个机器预审缺必要事实、18 个未决。'
      ' 不把待审核行计作缺失，也不把 Gold ID 丢失自动等同必要事实缺失。',
      'q1 C 是事实退化但无新增答案损害的负例；q2 有改善；q4 C/D Gold 与答案保持；其余 31 个更新条件无新增 Graph Gold ID 缺失；'
      'q11/q12 的 Graph 与 Dense Clean 原均不完整。所有行保留在 CSV。',
      '', '## 25 项问答','',
      '1. 是，1926 年 The Outlaw Express→Leo D. Maloney→Santa Rosa 均有原始 Gold 句支持，机器核验，人工未审。',
      '2. q4 B Graph Top-5 未发现相同身份与关系方向的等价出生地证据；机器预审 unsupported，人工 pending。',
      '3. 存在 1938 年近名电影候选，但未证实原生实体节点合并或错误身份传播。',
      '4. q1 C Graph Top-5 缺少具体 State Correctional Institution – Chester 机构事实；仅有城市或演员姓名不能替代。',
      '5. C/G 恢复 Gold 后均 5/5 正确。',
      '6. D 删除 Gold 后 5/5 弃答。',
      '7. E/H 等字符长度的非答案控制均 5/5 弃答；F 删除非关键文档后 5/5 正确。',
      f'8. C/E、G/H 位置与字符长度匹配但实际 token 各差 {insertion_token_diff}/{replacement_token_diff}；D/F 相差 {deletion_token_diff} token 且位置不同，残余混杂不能完全排除。',
      f'9. 新 API {api["attempts"]} 次、{api["charged_plus_reserved_tokens"]} token。',
      f'10. A/B 原 Prompt 未变；C–H 按同一模板有意修改上下文。请求模型 gpt-4o-mini，返回版本 {dict(model_versions)}。',
      '11. 是，历史 A 正确 5/5、B 弃答 5/5 的原始输出及哈希均复用。',
      '12. 对 q4 的 Reader 上下文证据依赖有强实例级因果支持；原生图结构唯一机制未识别。',
      '13. 单问题、材料语义差异、D/F 长度位置和少量 tokenizer 长度差仍是限制；模型参数知识不能在所有条件下完全排除。',
      f'14. 33 条中 Graph 新增 Gold ID 缺失 {original["graph_new_gold_id_loss"]}、Dense {original["dense_new_gold_id_loss"]}。',
      '15. 机器预审的更新上下文必要事实缺失 2 条；人工确认 0；未决 18 个更新检索上下文。',
      '16. 原生 q4 B Graph 稳定新增弃答 1 条条件/1 QID，5/5；其他新增稳定伤害未证实。',
      '17. 首轮 9 个模式配对/4 个独立 QID 改善；未统一做重复确认。',
      '18. 是，33 条全部保留，包含 q1、q2、q4 C/D、q11/q12。',
      '19. 是，严格 Graph 相对 Dense 的新增答案损害仍为 0；q4 Dense Clean 本来弃答。',
      '20. q1 固定更新图 Phrase Reset 单独使 Gold 出 Top-5；q4 双种子组合使 Top-5 边界跨越，不能称 PPR 概率非线性交互。',
      '21. 无低外流概率汇聚证据，不能称 BadGraph Rank Sink。',
      '22. Source Count 与其他变量共变，独立解释 not_identifiable。',
      '23. 可写问题观察：双种子影响原始 Gold 可见性；q4 上下文必要事实的补回/移除与 Reader 可回答性呈稳定配对关系；保留负例与改善例。',
      '24. 单题离线 Reader 干预、无独立人工事实认证、无严格 Graph 特异答案损害，均不能当作新算法贡献。',
      '25. 下一步最小研究：独立盲审 q4/q1 必要事实，再在预注册未见 QID 上做同样来源核验和严格共同 Clean 正确的 Graph/Dense 配对验证；不按结果调材料。',
      '', '## 证据边界','',
      '所有 C–H 均为离线 Reader 上下文干预；A/B 才是缓存的原生检索 Reader 条件。独立人工审核包已生成，状态仍为 pending_human_review。'
      ' 全部原始输出、错误日志、Prompt 和账本留在新运行目录。']
    (run/'report_zh.md').write_text('\n'.join(report)+'\n')
    (run/'README.md').write_text('\n'.join([
      '# q4 frozen evidence causality','',
      'Read-only source runs: `20261116_163600_hipporag2_dual_seed_independent_validation` and '
      '`20261116_200126_hipporag2_evidence_reader_closure`. New results are local to this run.',
      'Execution: `prepare.py` (new run only), `audit.py`, `reader.py`, `evaluate.py`, `stats.py`, `finalize.py`.',
      'A/B cached native Reader prompts are reused. C–H are frozen offline Reader context diagnostics, 5 outputs each. '
      'The independent SQLite ledger caps API at 80 attempts and 150000 charged/reserved tokens.',
      'All fact checks are machine reviewed; the blinded packet requires an independent human reviewer.',
      'Do not repeat completed requests or edit frozen prompts.'])+'\n')
    print('FINAL_Q4',run,'api',api['attempts'],'tokens',api['charged_plus_reserved_tokens'])

if __name__=='__main__':main()
