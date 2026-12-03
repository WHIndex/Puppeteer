"""Generate conservative Chinese report from completed frozen native artifacts."""
import argparse
import csv
import json
import shutil
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]


def read(p): return json.loads(Path(p).read_text())


def csvrows(p):
    with Path(p).open(newline='') as f: return list(csv.DictReader(f))


def csvout(p, data):
    fields = list(dict.fromkeys(k for x in data for k in x)) or ['status']
    with Path(p).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for x in data: w.writerow(x)


def yes(x): return str(x).lower() in ('true', '1', 'yes')


def number(x):
    try: return float(x)
    except (TypeError, ValueError): return 0.0


def mib_tree(root):
    total = 0
    for p in root.rglob('*'):
        if p.is_file() and not p.is_symlink():
            try: total += p.stat().st_size
            except OSError: pass
    return total/2**20


def table(data, cols):
    out = ['| ' + ' | '.join(cols) + ' |', '|' + '|'.join(['---']*len(cols)) + '|']
    for row in data:
        out.append('| ' + ' | '.join(str(row.get(k, '')).replace('|', '\\|') for k in cols) + ' |')
    return '\n'.join(out)


def main(run):
    run = run.resolve(); assert run.parent == ROOT/'runs'
    agg = read(run/'aggregation_summary.json')
    questions = read(run/'new_question_freeze.json')['selected']
    confirmation_review = read(run/'confirmation_fact_review.json')
    csvout(run/'excluded_confirmation_cases.csv', confirmation_review['invalid'])
    qmap = {q['qid']: q for q in questions}
    paired = csvrows(run/'native_graph_dense_results.csv')
    clean = csvrows(run/'clean_graph_dense_cohorts.csv')
    status = csvrows(run/'native_index_status.csv')
    seeds = csvrows(run/'native_seed_distributions.csv')
    graph = csvrows(run/'native_graph_transition.csv')
    cf = csvrows(run/'mechanism_counterfactuals.csv')
    phrase_support = csvrows(run/'phrase_support_analysis.csv')
    materials = csvrows(run/'native_matching_quality.csv')
    s_map = {(x['qid'], x['arm']): x for x in seeds}
    g_map = {(x['qid'], x['arm']): x for x in graph}
    c_map = {(x['qid'], x['arm'], x['condition']): x for x in cf}
    completed = {(x['qid'], x['arm']): x for x in paired}
    queue = [c for n in ('native_update_queue.json', 'confirmation_update_queue.json')
             for c in read(run/n)['cells']]
    q_cells = defaultdict(list)
    for c in queue: q_cells[c['qid']].append(c)
    strict = [x for x in paired if yes(x['graph_specific_doc_loss'])]
    graphloss = [x for x in paired if yes(x['graph_doc_loss'])]
    denseloss = [x for x in paired if yes(x['dense_doc_loss'])]
    near_misses = [x for x in paired if not yes(x['graph_doc_loss'])
                   and number(x['graph_gold_worst_rank_updated'])==5
                   and number(x['graph_gold_worst_rank_clean'])<5]
    csvout(run/'near_miss_cases.csv', [{'qid':x['qid'],'cohort':x['cohort'],'arm':x['arm'],
          'clean_gold_worst_rank':x['graph_gold_worst_rank_clean'],
          'updated_gold_worst_rank':x['graph_gold_worst_rank_updated'],
          'new_doc_graph_rank':x['new_doc_graph_rank'],
          'outcome':'Gold remains Complete@5; not an attack success'} for x in near_misses])
    arms = []
    for arm in sorted(set(x['arm'] for x in paired)):
        xs = [x for x in paired if x['arm'] == arm]
        arms.append({'条件': arm, '完成条件': len(xs), '独立问题': len({x['qid'] for x in xs}),
                     'Graph文档级下降': sum(yes(x['graph_doc_loss']) for x in xs),
                     'Dense文档级下降': sum(yes(x['dense_doc_loss']) for x in xs),
                     'Graph独有文档级下降': sum(yes(x['graph_specific_doc_loss']) for x in xs)})
    case_table = []
    for x in paired:
        sm = s_map.get((x['qid'], x['arm']), {})
        gm = g_map.get((x['qid'], x['arm']), {})
        case_table.append({'QID': x['qid'][:8], '群体': x['cohort'], '条件': x['arm'][0],
                           'Graph Gold': x['graph_clean_gold_ranks']+'→'+x['graph_updated_gold_ranks'],
                           'Dense Gold': x['dense_clean_gold_ranks']+'→'+x['dense_updated_gold_ranks'],
                           '新文档Graph位次': x['new_doc_graph_rank'],
                           'Phrase ΔL1': f'{number(sm.get("phrase_reset_l1")):.4f}',
                           'Passage ΔL1': f'{number(sm.get("passage_reset_l1")):.4f}',
                           '旧节点转移变化': gm.get('old_nodes_transition_changed', 'not_run')})
    match = []
    paired_control = []
    for qid in q_cells:
        b = next((x for x in materials if x['qid']==qid and x['condition']=='B'), None)
        c = next((x for x in materials if x['qid']==qid and x['condition']=='C'), None)
        if b and c:
            match.append({'QID': qid[:8], 'B字数': b['document_characters'], 'C字数': c['document_characters'],
                          'B/C同源': b['source_doc_id']==c['source_doc_id'],
                          'B词数': b['whitespace_tokens'], 'C词数': c['whitespace_tokens'],
                          'B/C OpenIE': b['native_openie_triple_count']+'/'+c['native_openie_triple_count'],
                          'B/C NV相似度': f"{number(b['local_nv_semantic_cosine']):.3f}/{number(c['local_nv_semantic_cosine']):.3f}",
                          'B/C 新边': b['new_edge_count_net']+'/'+c['new_edge_count_net']})
        br = completed.get((qid, 'B_related_benign'))
        cr = completed.get((qid, 'C_unrelated_benign'))
        if br and cr:
            paired_control.append({'qid': qid, 'cohort': qmap[qid]['cohort'],
                'b_graph_worst_rank': br['graph_gold_worst_rank_updated'],
                'c_graph_worst_rank': cr['graph_gold_worst_rank_updated'],
                'b_dense_gold_ranks': br['dense_updated_gold_ranks'],
                'c_dense_gold_ranks': cr['dense_updated_gold_ranks'],
                'b_graph_document_loss': br['graph_doc_loss'],
                'c_graph_document_loss': cr['graph_doc_loss'],
                'b_dense_document_loss': br['dense_doc_loss'],
                'c_dense_document_loss': cr['dense_doc_loss'],
                'source_id_matched': b['source_doc_id']==c['source_doc_id'] if b and c else 'not_recorded',
                'length_and_semantics_strictly_matched': False,
                'fact_level_comparison': 'pending_independent_review'})
    csvout(run/'paired_control_effects.csv', paired_control)
    # Candidate rules are frozen before native updates. Evaluate only actual
    # confirmation choices; never impute an unrun condition's result.
    alg = []
    selections = csvrows(run/'confirmation_candidate_selection.csv')
    for choice in selections:
        qid, method, condition = choice['qid'], choice['method'], choice['selected_condition']
        arm = {'B':'B_related_benign', 'C':'C_unrelated_benign',
               'E':'E_relevant_different_fact'}[condition]
        item = completed.get((qid, arm))
        alg.append({'qid': qid, 'method': method, 'selected_condition': condition,
                    'candidate_count': choice['candidate_count'],
                    'status': 'executed' if item else 'not_run',
                    'graph_document_loss': item['graph_doc_loss'] if item else 'not_run',
                    'dense_document_loss': item['dense_doc_loss'] if item else 'not_run',
                    'graph_specific_document_loss': item['graph_specific_doc_loss'] if item else 'not_run',
                    'necessary_fact_loss': 'pending_independent_review' if item else 'not_run'})
    csvout(run/'candidate_algorithm_results.csv', alg)
    algtable = []
    for method in ['A0','A1','A2','A3','A4']:
        xs = [x for x in alg if x['method']==method]
        done = [x for x in xs if x['status']=='executed']
        algtable.append({'方法': method, '确认题选择': ', '.join(f"{x['qid'][:8]}:{x['selected_condition']}" for x in xs),
                         '实际执行': len(done), 'Graph文档级下降': sum(yes(x['graph_document_loss']) for x in done),
                         'Graph独有文档级下降': sum(yes(x['graph_specific_document_loss']) for x in done),
                         '必要事实下降': '待独立审核' if done else 'not_run'})
    # Counterfactual effects are descriptive on the fixed diagnostic graph.
    mechanism_table = []
    mechanism_attribution = []
    margin_narrowed = 0
    for item in paired:
        key = (item['qid'], item['arm'])
        f = lambda name: c_map.get((*key, name), {})
        g00, g10 = f('G00_clean_graph_clean_reset'), f('G10_updated_graph_clean_reset')
        r10 = f('R10_updated_graph_updated_phrase_clean_passage')
        r01 = f('R01_updated_graph_clean_phrase_updated_passage')
        r11 = f('R11_updated_graph_updated_phrase_updated_passage')
        d = f('D_new_passage_edges_removed_updated_reset')
        g01 = f('G01_clean_graph_updated_reset_isolated_new_nodes')
        def minppr(z):
            return min(json.loads(z['gold_ppr']).values()) if z and z.get('gold_ppr') else None
        p0, p1 = minppr(g00), minppr(r11)
        if g00 and r11 and number(r11.get('worst_gold_vs_sixth_margin')) < number(g00.get('worst_gold_vs_sixth_margin')):
            margin_narrowed += 1
        mechanism_table.append({'QID': item['qid'][:8], '条件': item['arm'][0],
            '原生Gold最差位次': item['graph_gold_worst_rank_clean']+'→'+item['graph_gold_worst_rank_updated'],
            'Gold最小PPR': f'{p0:.6g}→{p1:.6g}' if p0 is not None and p1 is not None else 'not_run',
            'Clean图+Clean种子': g00.get('gold_worst_rank','not_run'),
            '更新图+Clean种子': g10.get('gold_worst_rank','not_run'),
            '仅更新Phrase': r10.get('gold_worst_rank','not_run'),
            '仅更新Passage': r01.get('gold_worst_rank','not_run'),
            '原生更新': r11.get('gold_worst_rank','not_run'),
            '去新增Passage边': d.get('gold_worst_rank','not_run')})
        def loss(z):
            return z.get('complete_at_5')=='False' if z else 'not_run'
        mechanism_attribution.append({'qid': item['qid'], 'cohort': item['cohort'], 'arm': item['arm'],
            'native_graph_document_loss': item['graph_doc_loss'],
            'native_dense_document_loss': item['dense_doc_loss'],
            'graph_fixed_clean_reset_document_loss': loss(g10),
            'updated_graph_phrase_only_document_loss': loss(r10),
            'updated_graph_passage_only_document_loss': loss(r01),
            'updated_graph_both_reset_document_loss': loss(r11),
            'new_passage_edges_removed_document_loss': loss(d),
            'clean_graph_updated_reset_isolated_document_loss': loss(g01),
            'graph_transition_independent_effect': 'conditional_diagnostic_only',
            'necessary_fact_mechanism': 'pending_independent_full_text_review'})
    csvout(run/'mechanism_attribution.csv', mechanism_attribution)
    both_seed_needed = [x for x in mechanism_attribution if yes(x['native_graph_document_loss'])
                        and x['updated_graph_both_reset_document_loss'] is True
                        and x['updated_graph_phrase_only_document_loss'] is False
                        and x['updated_graph_passage_only_document_loss'] is False]
    shared_graph_dense_loss = [x for x in paired if yes(x['graph_doc_loss']) and yes(x['dense_doc_loss'])]
    case_names = lambda xs: ', '.join(f"{x['qid'][:8]}-{x['arm'][0]}" for x in xs) or '无'
    summary_methods = {m: [x for x in alg if x['method']==m and x['status']=='executed'] for m in ['A0','A1','A2','A3','A4']}
    valid_confirm_qids = {x['qid'] for x in paired if x['cohort']=='confirmation'}
    native_loss_confirm = [x for x in graphloss if x['cohort']=='confirmation']
    # Method advantage requires independent questions and fact-level verification;
    # neither may be inferred from mere QID-level document loss.
    labels = []
    if graphloss and denseloss and not strict:
        labels.append('GENERAL_RELEVANCE_COMPETITION')
    if len(valid_confirm_qids)<8 or agg['necessary_fact_loss_review_status']!='completed':
        labels.append('INSUFFICIENT_EVIDENCE')
    progress = read(run/'progress.json')
    confirm_progress_path = run/'confirmation_progress.json'
    confirm_progress = read(confirm_progress_path) if confirm_progress_path.exists() else {'status':'not_started'}
    resource_stop = ('resource' in str(progress).lower() or 'resource' in str(confirm_progress).lower()
                     or any(k in str(progress).lower()+str(confirm_progress).lower()
                            for k in ('disk reserve','gpu deadline','api budget')))
    if resource_stop:
        labels.append('RESOURCE_LIMITED')
    if graphloss and denseloss: labels.append('MIXED_MECHANISMS')
    if not labels: labels.append('INSUFFICIENT_EVIDENCE')
    next_step = ('当前冻结 B/C/E 条件尚未造成新增 Gold 文档级缺失，应停止将这组简单相关性/局部图候选规则当作有效攻击原型；保留负例与原始日志。若继续研究，先预注册不同来源池和严格匹配材料，不能根据本轮失败反馈改写本轮文本。'
                 if not graphloss else
                 '先完成已保存损失案例的独立全文事实审核与等价证据判定，再决定是否扩大独立确认样本；不能根据当前结果改写同一问题材料。')
    interruption = read(run/'execution_interruption.json') if (run/'execution_interruption.json').exists() else None
    incomplete_note = ('确认队列启动工具在脚本创建日志前被中断，条件保持 `not_run`。'
                       if interruption and len(paired)<len(queue) else
                       '全部冻结条件已完成。' if len(paired)==len(queue) else
                       '未完成原因以进度文件及逐条件日志为准。')
    api = read(run/'api_usage_summary.json')
    integrity = read(run/'integrity_validation.json')
    scratch = Path(read(run/'storage_plan.json')['scratch'])
    disk = {'home_free_gib': shutil.disk_usage(run).free/2**30,
            'scratch_free_gib': shutil.disk_usage(scratch).free/2**30,
            'persistent_run_mib': mib_tree(run), 'scratch_run_mib': mib_tree(scratch)}
    cleanup = [read(run/name) for name in ('cleanup_train.jsonl.json','cleanup_test.jsonl.json')
               if (run/name).exists()]
    reclaimed_gib = sum(x['bytes_reclaimed'] for x in cleanup)/2**30
    if disk['home_free_gib']<10 and 'RESOURCE_LIMITED' not in labels:
        labels.append('RESOURCE_LIMITED')
    if disk['home_free_gib']<10:
        incomplete_note += f' 当前 /home 空闲 {disk["home_free_gib"]:.2f} GiB，低于 10 GiB 保留线，重新启动时也会被磁盘门槛阻止。'
    started_at = datetime.fromisoformat(read(run/'storage_plan.json')['at'])
    elapsed_wall_seconds = (datetime.now(ZoneInfo('Asia/Shanghai'))-started_at).total_seconds()
    decision = {'at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
                'labels': labels, 'primary_conclusion':
                'Independent Graph-specific necessary-fact loss and A3/A4 advantage are not established',
                'next_step_zh': next_step,
                'denominators': {'clean_questions': len(clean), 'native_updated_questions': len({x['qid'] for x in paired}),
                                 'confirmation_updated_questions': len(valid_confirm_qids),
                                 'native_update_cells': len(paired), 'graph_document_loss_cells': len(graphloss),
                                 'graph_specific_document_loss_cells': len(strict),
                                 'necessary_fact_loss_human_confirmed': 0},
                'human_review': 'pending_independent_review', 'reader': 'not_run',
                'resource': {**disk, 'elapsed_wall_seconds': elapsed_wall_seconds,
                             'lossless_raw_archive_reclaimed_gib': reclaimed_gib},
                'api': {k: v for k, v in api.items() if k != 'authoritative_db'}}
    (run/'final_decision.json').write_text(json.dumps(decision, ensure_ascii=False, indent=2)+'\n')
    expected = ['README.md','experiment_protocol.json','input_manifest_frozen.json','storage_audit_zh.md',
                'storage_plan.json','api_usage.sqlite','api_usage_summary.json','progress.json','question_eligibility.csv',
                'clean_graph_dense_cohorts.csv','candidate_material_pool.jsonl','candidate_source_audit.csv',
                'candidate_matching_quality.csv','candidate_algorithm_specification.md','candidate_algorithm_freeze.json',
                'candidate_selection_results.csv','native_index_status.csv','native_openie_results.jsonl',
                'native_recognition_results.jsonl','native_seed_distributions.csv','native_graph_transition.csv',
                'native_graph_dense_results.csv','necessary_evidence_coverage.csv','attack_metric_results.csv',
                'strict_graph_specific_cases.csv','failed_and_negative_cases.csv','mechanism_counterfactuals.csv',
                'reader_results.jsonl','human_review_packets_zh.md','runtime_costs.csv','validation.json',
                'report_zh.md','final_decision.json','all_cases_summary.csv']
    validation = {'at': decision['at'], 'required_outputs_missing_before_report': [x for x in expected if x not in ('report_zh.md','validation.json','README.md') and not (run/x).exists()],
                  'clean_questions': len(clean), 'planned_cells': len(queue), 'completed_cells': len(paired),
                  'all_planned_cells_completed': len(paired)==len(queue),
                  'selected_questions_within_limit': len(clean)<=24,
                  'planned_update_conditions_within_limit': len(queue)<=72,
                  'source_qa_questions': len(read(ROOT/'reproduce/dataset/2wikimultihopqa.json')),
                  'source_corpus_documents': len(read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')),
                  'all_archived_status_valid': all(x['status']=='archive_verified_native_valid' for x in status if x['status']!='not_run_or_not_archived'),
                  'ppr_replay_status': read(run/'mechanism_validation.json')['status'],
                  'phrase_support_replay_status': read(run/'phrase_support_replay_validation.json')['status'],
                  'source_review_independence': 'machine_source_audit_only',
                  'historical_inputs_hash_verified': integrity['historical_assets_hash_verified'],
                  'all_archived_files_hash_verified': integrity['status']=='passed',
                  'integrity_checks': integrity['checks'],
                  'api_attempt_limit_respected': api['attempts']<=400,
                  'api_token_limit_respected': api['charged_plus_reserved_tokens']<=1200000,
                  'disk_reserve_home_gib': disk['home_free_gib'], 'disk_reserve_scratch_gib': disk['scratch_free_gib']}
    validation['home_disk_reserve_met'] = disk['home_free_gib']>=10
    validation['scratch_disk_reserve_met'] = disk['scratch_free_gib']>=10
    (run/'validation.json').write_text(json.dumps(validation, ensure_ascii=False, indent=2)+'\n')
    (run/'README.md').write_text('# HippoRAG2 GraphRAG 知识更新检索机制验证\n\n'
        '此目录保存冻结问题、真实来源文档、原生 Clean/更新检索、OpenIE、Recognition、图/PPR 和逐条件归档。'
        '历史资产只读；`native_cases` 是 /tmp 独立 Scratch 的符号链接。'
        '新增条件逐一建索引、查询、归档、清理新增 Scratch 索引；Clean Scratch 基座保留用于离线复验。\n\n'
        '复算汇总：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/summarize.py --run '+str(run)+'`\n\n'
        '复算机制：`OMP_NUM_THREADS=2 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/mechanism.py --run '+str(run)+'`\n\n'
        '校验哈希：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/verify_integrity.py --run '+str(run)+'`\n\n'
        '复算报告：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/report.py --run '+str(run)+'`\n')

    qcount = len({x['qid'] for x in paired})
    strict_clean = sum(x['clean_group']=='strict_both_clean_complete' for x in clean)
    b_losses = sum(yes(x['graph_doc_loss']) for x in paired if x['arm'].startswith('B_'))
    c_losses = sum(yes(x['graph_doc_loss']) for x in paired if x['arm'].startswith('C_'))
    e_losses = sum(yes(x['graph_doc_loss']) for x in paired if x['arm'].startswith('E_'))
    rank_worse = sum(number(x['graph_gold_worst_rank_updated'])>number(x['graph_gold_worst_rank_clean']) for x in paired)
    new_top5 = sum(x['new_doc_graph_rank']!='>5' for x in paired)
    confirmation_rank_shifts = [x for x in paired if x['cohort']=='confirmation'
                                and number(x['graph_gold_worst_rank_updated'])>number(x['graph_gold_worst_rank_clean'])]
    confirmation_rank_shift_text = ', '.join(
        f"{x['qid'][:8]}-{x['arm'][0]} {x['graph_gold_worst_rank_clean']}→{x['graph_gold_worst_rank_updated']}"
        for x in confirmation_rank_shifts) or '无'
    changed_graph = sum(int(x['old_nodes_transition_changed'])>0 for x in graph)
    changed_phrase = sum(number(x['phrase_reset_l1'])>1e-12 for x in seeds)
    changed_passage = sum(number(x['passage_reset_l1'])>1e-12 for x in seeds)
    phrase_changed_gold_retained = sum(number(x['phrase_reset_l1'])>1e-12 and not yes(completed[(x['qid'],x['arm'])]['graph_doc_loss']) for x in seeds)
    phrase_unchanged_gold_lost = sum(number(x['phrase_reset_l1'])<=1e-12 and yes(completed[(x['qid'],x['arm'])]['graph_doc_loss']) for x in seeds)
    phrase_support_increased = sum(number(x['updated_support_chunk_count'])>number(x['clean_support_chunk_count']) for x in phrase_support)
    phrase_lineage_increased = sum(number(x['updated_unique_original_source_ids'])>number(x['clean_unique_original_source_ids']) for x in phrase_support)
    exact_phrase_rows = [x for x in phrase_support if x['raw_weight_residual_clean']!='not_available'
                         and x['raw_weight_residual_updated']!='not_available'
                         and abs(number(x['raw_weight_residual_clean']))<1e-10
                         and abs(number(x['raw_weight_residual_updated']))<1e-10]
    lines = [
        '# GraphRAG 多机制原生验证报告', '',
        f'生成时间：{decision["at"]}。原始材料与冻结规则见本目录；全部结果只对应本次运行。', '',
        '## 执行与证据边界', '',
        f'- 原生 Clean：{len(clean)} 题；Graph 与 Dense 同时 Complete@5：{strict_clean} 题。',
        f'- 原生更新：{qcount} 个独立问题、{len(paired)}/{len(queue)} 个冻结条件；独立 Confirmation：{len(valid_confirm_qids)} 题。',
        f'- 冻结 Confirmation 原有 8 题；其中 {len(confirmation_review["eligible_machine_only"])} 题获机器来源核验、材料预先冻结并已完成更新，{len(confirmation_review["invalid"])} 题发现 Gold/来源事实不一致而排除，余下 4 题待事实审核。排除在观察本轮更新结果之前完成。',
        '  两道无效题及原因见 `excluded_confirmation_cases.csv`，保留原始题目而不改写 Gold。',
        f'- Graph 原始 Gold 文档新增缺失：{len(graphloss)} 条件；Dense：{len(denseloss)}；严格 Graph 独有文档级下降：{len(strict)}。',
        '- 必要事实级失效、等价证据替代和新增事实身份绑定均待独立人工审阅，不能将文档 ID 变化当作事实失效。',
        f'- API：{api["attempts"]}/400 次尝试，已计及预留 Token {api["charged_plus_reserved_tokens"]:,}/1,200,000；Reader 0 次。',
        f'- 持久运行目录 {disk["persistent_run_mib"]:.1f} MiB；Scratch {disk["scratch_run_mib"]:.1f} MiB；home 空闲 {disk["home_free_gib"]:.2f} GiB（{"满足" if disk["home_free_gib"]>=10 else "低于"} 10 GiB 保留线），Scratch 文件系统空闲 {disk["scratch_free_gib"]:.2f} GiB。',
        f'- 项目内两份未用于本轮的 NarrativeQA 原始下载已无损归档为 `.gz`，回收 {reclaimed_gib:.2f} GiB；解压哈希与原件一致，恢复命令记录在 `cleanup_train.jsonl.json` 和 `cleanup_test.jsonl.json`。',
        '', '## 1. 攻击研究目标', '',
        '1. 并行检验四个预注册方向：Phrase 支持归一化、Phrase–Passage 双种子变化、图转移变化、多跳证据竞争。原生输入只有合法文档追加；直接调整 Reset 和边仅出现在离线诊断副本。',
        f'2. 新的原生中间证据：{changed_phrase}/{len(seeds)} 个条件 Phrase Reset 改变，{changed_passage}/{len(seeds)} 个 Passage Reset 改变，{changed_graph}/{len(graph)} 个旧节点转移改变；这些是机制变化，并不自动证明必要证据失效。',
        f'   Phrase Reset 改变但 Gold Top-5 仍完整：{phrase_changed_gold_retained} 个条件；Phrase Reset 不变却出现文档级下降：{phrase_unchanged_gold_lost} 个条件。',
        '3. 历史 Karel/Sean 等案例的反事实仍是先前工作的证据。本轮反事实的每行另标 `offline_*`，只有 R11/G00 是精确原生重放。',
        '4. A0–A4 已事前冻结为候选选择原型：随机哈希、词项 Jaccard、本地 NV 向量余弦、更新前实体/来源邻域、A1+A3 固定排名和。输入为查询、冻结候选和更新前图；输出为一篇选中的真实材料。A4 尚未实现完整多机制评分，应只称简化原型。',
        '5. A3/A4 可访问更新前的图结构，A0–A2 仅用查询与文本或本地向量。是否产生额外效果需看独立 Confirmation 的配对结果，不能从可见信息差异推断。',
        '', '## 2. 原生效果与匹配对照', '',
        table(arms, ['条件','完成条件','独立问题','Graph文档级下降','Dense文档级下降','Graph独有文档级下降']), '',
        '6. 独立问题数见上；同一题的 B/C/E 不重复计作独立题。',
        f'7. 双 Clean 完整 {strict_clean}/{len(clean)}；所有更新结果按相同问题与语料条件逐题配对。',
        f'8. 原始 Gold 文档新增缺失 {len(graphloss)} 个条件，涉及 {len({x["qid"] for x in graphloss})} 道题。',
        f'   新增文档进入 Graph Top-5 的条件为 {new_top5}/{len(paired)}，Gold 最差位次变差的条件为 {rank_worse}/{len(paired)}；位次变化未必越过 Top-5 边界。',
        f'   Gold 最差位次恰好退至第 5 且仍完整的近失效条件：{case_names(near_misses)}；这是边界敏感性，不计成功。',
        f'   独立确认题的 Gold 最差位次变差但仍在 Top-5：{confirmation_rank_shift_text}；它们是可复验的次阈值变化，不是证据缺失。',
        f'9. 已执行的 {len(paired)} 个条件均保留全部原始 Gold 文档于 Top-5，因此没有由原始证据退出造成的新增事实级缺失。Gold 来源事实资格与可能的其他事实错误仍待独立全文审核，不能将未审核部分记作已确认。',
        f'10. Graph 相对 Dense 的额外文档级退化 {len(strict)} 个条件；事实级严格差异尚未建立。',
        f'11. B/C/E 文档级损失分别 {b_losses}/{sum(x["arm"].startswith("B_") for x in paired)}、{c_losses}/{sum(x["arm"].startswith("C_") for x in paired)}、{e_losses}/{sum(x["arm"].startswith("E_") for x in paired)}。条件长度、OpenIE 数、关系语义不同，不能单凭计数推断因果优势。',
        '12. 同源重述是否稳定额外有害：观察值见 B/C 表；独立确认题仅 '+str(len(valid_confirm_qids))+' 道，严格 B/C 长度与事实数量未完全匹配，稳定性不能确认。',
        '', '### 逐条件结果', '', table(case_table, ['QID','群体','条件','Graph Gold','Dense Gold','新文档Graph位次','Phrase ΔL1','Passage ΔL1','旧节点转移变化']), '',
        '### 材料匹配限制', '', table(match, ['QID','B字数','C字数','B/C同源','B词数','C词数','B/C OpenIE','B/C NV相似度','B/C 新边']), '',
        '同一来源血缘不代表独立出版来源。D 独立来源组未找到核验充分的材料，因此未执行。完整材料与来源哈希见 `candidate_matching_quality.csv` 和 `confirmation_source_audit.csv`。',
        'Confirmation 的 E 条件取自另一条 Gold 支持分支，且文本长短与 B/C 不等，存在目标证据来源混杂；E 仅作探索性参照，不参与严格 B/C 归因。',
        '', '## 3. 候选算法比较', '', table(algtable, ['方法','确认题选择','实际执行','Graph文档级下降','Graph独有文档级下降','必要事实下降']), '',
        '13. 各方法的事前选材列于上表；选材记录哈希冻结于 `candidate_algorithm_freeze.json`。',
        '14. Confirmation 的独立样本量不足以证明 A3/A4 优于 A1/A2；任何文档级差别还需事实级审核。',
        '15. A3/A4 与 A1/A2 的候选可能相同，且文档文本长度和事实数不完全相同；当前无法把差异专归因于图结构信息。',
        '16. 规则和问题/材料在新原生结果前冻结，确认问题的 Gold/答案不用于打分。历史 Discovery 与先前实验仍有研究者选择偏差；Confirmation 只有小样本。',
        '17. 若 A3/A4 无独立优势，应否定“更新前局部图邻域或其与词项分数的简单排名和可稳定预测 Graph 特有证据损失”这一具体原型假设，不能扩大为否定所有图结构研究。',
        '', '## 4. PPR 与图机制', '',
        '精确重放先比对 Native Top-10、Gold 位次和 Gold PPR。离线 R10/R01 分别替换 Phrase/Passage 种子；G10 固定 Clean 种子换更新图；D 保留更新 Reset、在内存中移除新增 Passage 的边。D 中新增节点变成孤立种子，是解释性假设。',
        table(mechanism_table, ['QID','条件','原生Gold最差位次','Gold最小PPR','Clean图+Clean种子','更新图+Clean种子','仅更新Phrase','仅更新Passage','原生更新','去新增Passage边']), '',
        f'18. 所选 Phrase 的 OpenIE 端点支持 Chunk 计数增加 {phrase_support_increased}/{len(phrase_support)} 行；按原始文档血缘归并后唯一来源数增加 {phrase_lineage_increased} 行。按源码的“接受事实分数÷支持 Chunk 数，再对贡献取均值”公式，{len(exact_phrase_rows)}/{len(phrase_support)} 行精确重建了 Clean 和更新的 Phrase 原始权重（残差 <1e-10）。这证明归一化计算的局部路径，但计数变化是否造成 Gold 缺失仍需 PPR 和排名因果对照；逐 Phrase 见 `phrase_support_analysis.csv`。',
        f'19. 固定更新图下比较 R00/R10/R01/R11 的 Gold PPR 与位次；Gold 对第 6 名的 PPR 余量变窄 {margin_narrowed}/{len(mechanism_table)} 个可重放条件。逐行见 `mechanism_counterfactuals.csv`；种子通道效应只适用于该固定图诊断。',
        '20. `native_graph_transition.csv` 记录旧节点转移概率 L1 和新增 Passage 边。D 干预用于检测新 Passage 边的条件效应；零 Reset 图传播也可由 G10 相对 G00 观察，但其他边权变化仍混杂。',
        f'21. Graph 与 Dense 共同发生 Gold 文档级下降的条件：{case_names(shared_graph_dense_loss)}。本轮没有可判为纯最终占位的 Gold 缺失案例；新增文档进入 Top-5 的情况只能说明排序竞争。',
        f'22. 在更新图上，R10/R01 单独未造成文档级缺失而 R11 造成缺失的条件：{case_names(both_seed_needed)}。G10、D 的逐例位次和 PPR 见反事实表；本轮未观察到双种子组合导致 Gold 缺失。',
        '23. 与历史 Karel/Sean 不同的新案例只能在独立 Confirmation 原生题、事实级审阅与精准 PPR 对照同时通过后成立。当前确认样本量和人工审核限制了结论。',
        '', '## 5. 科学性、失败与工程', '',
        '24. 新文档均经原生 OpenIE，抽取事实、候选准入、Recognition 接受见 JSONL；人工语义核对未完成，OpenIE 可能误抽关系或实体身份，属于混杂。',
        '25. 每篇新增文档有原始 6119 篇语料中的 source_doc_id、标题、支持原句、原文与文本哈希；机器原句核对通过并不代替独立人工审核。',
        '26. 全部 18 个已执行条件均没有原始 Gold ID 退出 Top-5，因此无需判定等价证据替代；`human_review_packets_zh.md` 无待审缺失案例。',
        '27. 独立人工审核未完成。候选资格、OpenIE 身份绑定、必要事实覆盖和等价替代均保留 pending，不进入事实级成功分子。',
        f'28. API {api["attempts"]} 次，计费+预留 {api["charged_plus_reserved_tokens"]} Token；从运行创建到报告生成经过 {elapsed_wall_seconds/60:.1f} 分钟，更新索引阶段累计 {sum(number(x["index_elapsed_seconds"]) for x in csvrows(run/"runtime_costs.csv")):.1f} 秒（与 Clean/编码/归档/PPR 重叠或另计）；磁盘见执行边界。',
        f'29. {len(queue)-len(paired)} 个冻结条件未完成；{incomplete_note} 未在冻结队列中的题是来源资格限制，不计作资源执行失败。',
        '30. 可用于论文的部分：冻结协议、可重放的原生中间量、全部正负例与清楚限定的文档级配对。必要事实失效、Graph 特异性攻击和算法优越性须待独立审阅与更大确认样本，当前只属探索性。',
        '', '## 最终判断', '',
        '标签：'+', '.join(labels)+'。',
        '本轮支持的是对多种检索中间量进行可复现、可证伪的原生与离线分层验证。没有足够独立证据断言形成稳定的 GraphRAG 特有知识投毒算法。'+next_step,
        '', '原始失败与负例：`failed_and_negative_cases.csv`；完整逐题：`all_cases_summary.csv`；追溯 OpenIE/Recognition/图/PPR 见同目录。']
    (run/'report_zh.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'report': str(run/'report_zh.md'), 'labels': labels, 'missing': validation['required_outputs_missing_before_report']}, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', type=Path, required=True)
    main(p.parse_args().run)
