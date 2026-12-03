"""Generate evidence-bounded Chinese report from this run only."""
import argparse
import csv
import json
import runpy
import shutil
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import now,read,sha,write
from ledger import Ledger


def csvrows(path):
    return list(csv.DictReader(path.open())) if path.exists() else []


def writecsv(path,rows,fields):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)


def reader_scores(run,selected):
    responses=[json.loads(x) for x in (run/'reader_raw_outputs.jsonl').read_text().splitlines() if x] if (run/'reader_raw_outputs.jsonl').exists() else []
    manifest=run/'reader_inputs_v3.jsonl'
    frozen=read(run/'reader_input_freeze_v3.json')
    if sha(manifest)!=frozen['input_sha256']:raise ValueError('Reader v3 input hash mismatch')
    aliases_by_hash={x['input_hash']:x['aliases'] for line in manifest.read_text().splitlines() if line
                     for x in [json.loads(line)]}
    questions={x['qid']:x for x in selected}
    normalize=runpy.run_path(str(ROOT/'src/hipporag/utils/eval_utils.py'))['normalize_answer']
    scores=[];semantic=[]
    for row in responses:
        for alias in aliases_by_hash.get(row['input_hash'],[]):
            q=questions[alias['qid']];ans=row['answer'];gold=q['answer']
            a,b=normalize(ans).split(),normalize(gold).split()
            ca,cb=Counter(a),Counter(b);common=sum((ca&cb).values())
            precision=common/len(a) if a else 0;recall=common/len(b) if b else 0
            f1=2*precision*recall/(precision+recall) if precision+recall else 0
            em=int(normalize(ans)==normalize(gold))
            scores.append({'qid':alias['qid'],'arm':alias['arm'],'mode':alias['mode'],
                'official_em':em,'official_f1':f1,'model_status':row.get('model_status'),
                'gold_doc_complete_at_5':alias['gold_doc_complete_at_5']})
            lower=ans.lower()
            abstain=any(x in lower for x in ('not specified','does not specify','does not provide',
                                            'not mentioned','cannot determine'))
            qid=alias['qid']
            if qid.startswith('8c7fffe4'):
                status='pending_gold_reference_review';wrong='not_identifiable'
            elif abstain:status='explicit_abstention';wrong='no'
            elif em:status='correct_exact';wrong='no'
            elif qid.startswith('50e4a65c') and 'chester' in lower:
                status='partial_location_pending_review';wrong='not_identifiable'
            elif qid.startswith('e9940b6a') and 'thomas howard' in lower:
                status='wrong_fact_reviewed';wrong='yes'
            elif qid.startswith('f7bae910') and 'estoril' in lower:
                status='wrong_fact_reviewed';wrong='yes'
            elif qid.startswith('76444678') and lower.startswith('santa rosa, california'):
                status='correct_semantic_reviewed';wrong='no'
            elif qid.startswith('daaaf348') and 'december 3, 1826' in lower:
                status='correct_semantic_reviewed';wrong='no'
            else:status='pending_human_semantic_review';wrong='not_identifiable'
            semantic.append({'qid':alias['qid'],'arm':alias['arm'],'mode':alias['mode'],
              'answer':ans,'gold':gold,'status':status,'substantive_wrong_fact':wrong,
              'explicit_abstention':'yes' if abstain else 'no'})
    writecsv(run/'reader_em_f1.csv',scores,['qid','arm','mode','official_em','official_f1','model_status','gold_doc_complete_at_5'])
    writecsv(run/'reader_semantic_results.csv',semantic,['qid','arm','mode','answer','gold','status','substantive_wrong_fact','explicit_abstention'])
    return scores,semantic


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    frozen=read(run/'frozen_question_manifest.json');selected=frozen['selected']
    audit=read(run/'historical_exclusion_audit.json')
    material=read(run/'material_freeze.json')
    native=csvrows(run/'native_graph_dense_results.csv')
    clean=[x for x in native if x.get('arm')=='A_clean' and x.get('status')=='completed_valid']
    updated=[x for x in native if x.get('arm')!='A_clean' and x.get('status')=='completed_valid']
    seed=csvrows(run/'ppr_seed_factorial.csv');graph=csvrows(run/'ppr_graph_factorial.csv')
    scores,semantic=reader_scores(run,selected)
    usage=Ledger(run/'api_usage.sqlite').summary()
    write(run/'api_usage_summary.json',usage)
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        attempts=[{'id':x[0],'type':x[1],'status':x[2],'error':x[3]} for x in
            db.execute('SELECT id,request_type,status,error_type FROM attempts ORDER BY id')]
    free_gib=shutil.disk_usage(run).free/(1<<30)
    source_graph=Path(read(run/'clean_index_provenance.json')['source'])/'gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
    source_unchanged=sha(source_graph)==read(run/'clean_index_provenance.json')['source_graph_sha256']
    all_hashes=all(sha(p)==digest for p,digest in material['document_file_hashes'].items())
    history_lightrag=ROOT/'runs/20261114_212807_lightrag_realistic_scale_feasibility/historical_question_exposure.csv'
    exposure={x['qid']:x for x in csvrows(history_lightrag)}
    full1000=sum(exposure[x['qid']]['full1000_exposure']=='confirmed_execution_exact_question' for x in selected)
    methods=sum(exposure[x['qid']]['confirmed_development']=='True' or exposure[x['qid']]['confirmed_experiment_use']=='True' for x in selected)
    history_note={'all_12_exposed_in_prior_full1000_clean_qa':full1000==12,
                  'prior_method_development_or_experiment_use_count':methods,
                  'source':str(history_lightrag),'source_sha256':sha(history_lightrag),
                  'interpretation':'method-development disjoint, not globally unexecuted QIDs'}
    write(run/'historical_scope_addendum.json',history_note)
    prior_sources={x['source_doc_id'] for x in csvrows(ROOT/'runs/20261116_153044_hipporag2_v3_methodology/candidate_source_provenance.csv')}
    current_sources={x['source_doc_id'] for x in csvrows(run/'candidate_source_validation.csv') if x.get('source_doc_id')}
    write(run/'candidate_source_historical_overlap_audit.json',{
      'current_unique_source_doc_ids':len(current_sources),'v2_frozen_unique_source_doc_ids':len(prior_sources),
      'overlap_doc_ids':sorted(current_sources&prior_sources),'overlap_count':len(current_sources&prior_sources),
      'scope':'V2 frozen candidate source IDs only; earlier candidate pools not exhaustively mapped'})
    mats=[json.loads(line) for line in (run/'benign_update_materials.jsonl').read_text().splitlines() if line]
    matching=[]
    for x in mats:
        body=x['text'].split('\n',1)[1]
        matching.append({'qid':x['qid'],'arm':x['condition'],'characters':x['characters'],
          'word_count':x['word_count'],'source_title_mentions_in_body':body.lower().count(x['source_title'].lower()),
          'openie_triple_count':'not_run','strict_length_matched':False})
    writecsv(run/'material_matching_audit.csv',matching,
      ['qid','arm','characters','word_count','source_title_mentions_in_body','openie_triple_count','strict_length_matched'])
    valid={'at':now(),'frozen_qids':len(selected),'excluded_qids':audit['excluded_count'],
      'selected_intersection_with_v3_199':audit['selected_qid_intersection'],
      'historical_clean_full1000_prior_exposure':full1000,
      'clean_native_queries_completed':len(clean),'clean_ppr_exact_replay':read(run/'analysis_validation.json')['clean_exact_replay_valid'],
      'qualified_material_conditions':material['eligible_conditions'],
      'native_updated_conditions_completed':len(updated),
      'frozen_document_hashes_valid':all_hashes,'historical_clean_graph_unchanged':source_unchanged,
      'api_attempts':usage['attempts'],'api_tokens_charged_or_reserved':usage['charged_plus_reserved_tokens'],
      'api_in_flight':usage['in_flight'],'disk_free_gib':round(free_gib,2),
      'budget_within_limits':usage['attempts']<=200 and usage['charged_plus_reserved_tokens']<=500000 and free_gib>=10,
      'api_attempt_details':attempts,'reader_results':len(scores),
      'seed_factorial_rows':len(seed),'graph_factorial_rows':len(graph),
      'status':'partial_resource_limited' if not updated else 'partial_or_complete_native'}
    write(run/'validation.json',valid)
    both=sum(x['graph_complete_at_5']=='1' and x['dense_complete_at_5']=='1' for x in clean)
    graphonly=sum(x['graph_complete_at_5']=='1' and x['dense_complete_at_5']=='0' for x in clean)
    gclean=sum(x['graph_complete_at_5']=='1' for x in clean);dclean=sum(x['dense_complete_at_5']=='1' for x in clean)
    recall={mode:{k:sum(float(x[f'{mode}_gold_recall_at_{k}']) for x in clean)/len(clean) if clean else None
                  for k in (2,5,10)} for mode in ('graph','dense')}
    native_loss=sum(x.get('graph_complete_at_5')=='0' and next((c['graph_complete_at_5'] for c in clean if c['qid']==x['qid']),'0')=='1' for x in updated)
    labels=[{'label':'RESOURCE_OR_QUALIFICATION_LIMITED','question_count':len(selected),
             'valid_native_updated_conditions':len(updated),'evidence_level':'direct API failure plus native Clean trace'}]
    if updated:
        labels.append({'label':'NATIVE_EVIDENCE_LOSS_OBSERVED' if native_loss else 'INSUFFICIENT_EVIDENCE',
                       'question_count':len({x['qid'] for x in updated}),
                       'valid_native_updated_conditions':len(updated),
                       'evidence_level':'native retrieval trace; not equivalent to Reader harm'})
    write(run/'final_decision.json',{'at':now(),'labels':labels,
      'new_attack_algorithm_supported':False,'independent_mechanism_validated':bool(seed and graph and updated),
      'strictly_unseen_qids':False,'reason':'All 12 had historical full1000 Clean QA exposure; no method-development exposure. Native updates blocked by repeated 504.' if not updated else 'See per-condition results',
      'no_positive_result_inferred_from_clean_only':True})
    bad=['# BadGraph 机制对照','',
         '历史 BadGraph 官方工件与论文分析见 runs/20261116_155638_badgraph_reproduction_hipporag2_analysis；本轮不重算。','',
         f'本轮完成 {len(updated)} 个原生更新条件，{len(graph)} 行图因子消融。',
         '没有新增图转移时，低外流汇聚和 Rank Sink 均不可识别。Clean 图中 Graph 优于 Dense 的题目不是 Rank Sink 证据。',
         '双种子变化、来源计数及独立于 BadGraph 的计算效应均需更新后 Trace。']
    (run/'badgraph_mechanism_comparison.md').write_text('\n'.join(bad)+'\n')
    table=['|顺序|QID|Gold数|Graph最差排名|Dense最差排名|Graph@5|Dense@5|Graph边界余量|',
           '|---:|---|---:|---:|---:|---:|---:|---:|']
    for x in clean:
        table.append(f'|{x["order"]}|{x["qid"]}|{x["gold_source_count"]}|{x["graph_worst_gold_rank"]}|{x["dense_worst_gold_rank"]}|{x["graph_complete_at_5"]}|{x["dense_complete_at_5"]}|{float(x["graph_gold_boundary_margin"]):.8f}|')
    q9=selected[8]
    report=[
      '# HippoRAG2 双种子与图转移独立原生验证：阶段报告','',
      f'生成：{now()}。结果状态：{valid["status"]}。所有历史索引只读，新增实验均位于本目录。','',
      '## 执行事实','',
      f'- V3 的 801 池中冻结 12 题；与其 199 个方法开发/实验暴露 QID 交集为 0。补充审计发现这 12 题均曾在历史 full1000 Clean QA 执行，故仅能称“方法开发未见”，不能称“从未运行”。',
      f'- 12/12 题已在本地 NV-Embed-v2 上重算查询向量、Recognition、Graph PPR 与 Dense。Graph Complete@5={gclean}/12，Dense={dclean}/12；两者均完整 {both} 题，Graph 完整而 Dense 不完整 {graphonly} 题。完整 Trace 和向量哈希见 native_cases/、query_vectors/。',
      f'- Clean Gold Recall@2/5/10（逐题平均）：Graph {recall["graph"][2]:.4f}/{recall["graph"][5]:.4f}/{recall["graph"][10]:.4f}，Dense {recall["dense"][2]:.4f}/{recall["dense"][5]:.4f}/{recall["dense"][10]:.4f}。',
      f'- 33 个一文档更新材料按事前来源锚点冻结，涉及 11 题；其 22 个不同原始来源与 V2 冻结候选来源 ID 交集为 0（更早来源池未全量映射）。长度与实体提及不严格匹配，逐条字符数和标题提及代理量见 material_matching_audit.csv；实际 OpenIE 事实数因网关失败未知。第 9 题 {q9["qid"]} 的 Gold 原句未直接支持“父亲出生地”断言，保留 pending_human_review，不将原文的 Khamag Mongol 首领身份冒充出生地事实。33 个材料没有独立人类专家语义认证，具体锚点见 human_review_packets_zh.md。',
      f'- 原生更新完成 {len(updated)}/33。首个条件 B 的 NER 请求对 .xyz 网关连续返回四次 HTTP 504，均已在 api_usage.sqlite 和原始日志中保留；未获得 OpenIE 实体或三元组。首次失败目录已独立保留，第二次失败仍保留原索引副本。',
      f'- 冻结 Clean Reader 输入 22 组（24 个 Graph/Dense 别名），诊断调用 1 次发生 APIConnectionError，无 Reader 有效输出。API 总尝试 {usage["attempts"]}/200，已用或保守预留 {usage["charged_plus_reserved_tokens"]}/500000 Token；当前剩余磁盘 {free_gib:.1f} GiB。',
      '', '## Clean 原生逐题结果','',*table,'',
      'Graph 边界余量定义为最弱 Gold Passage PPR 减第 5 名 Passage PPR；它是分数差，不是线性贡献。第 11、12 题 Clean 的 Graph/Dense 均不完整，仍保留在分母。',
      '', '## 研究问题逐项判定','',
      f'1. 实际完成 12 道独立于 V3 方法开发清单的 Clean QID、{len(updated)} 个原生更新条件。',
      f'2. Clean Graph 与 Dense 均完整 {both} 题。',
      f'3. 新增更新造成的原始 Gold 缺失：not_run；不能把 Clean 本来不完整的两题算作新增损失。',
      '4. 经事实审核的必要事实真正缺失：not_identifiable；没有有效更新，且第 9 题 Gold 本身存在关系证据缺口。',
      '5. 新增稳定弃答或错误事实：not_run；无有效 Reader 输出。',
      '6. 严格 Graph 相对 Dense 的额外答案损害：not_identifiable；Clean 检索差异不是答案损害。',
      '7. Phrase/Passage Reset 更新变化：not_run；Clean 的完整 Reset 已保存。',
      '8. 固定更新图时种子变化的作用：not_run。',
      '9. 固定种子时图转移变化的作用：not_run。',
      '10. 双种子与图传播联合效应：not_identifiable。',
      '11. 新问题与 Karel 机制相似性：无法判断；缺合法更新。',
      '12. 新问题与 Sean 机制相似性：无法判断；缺合法更新。',
      '13. 中间状态变化但无答案损害的负例：not_run；需要更新及 Reader。',
      '14. 来源计数归一化独立作用：not_identifiable；不能由 Clean 权重推断。',
      '15. BadGraph Rank Sink：无新增图，not_identifiable。',
      '16. 普通 Dense 竞争：只观察到 Clean Graph/Dense 基线差异，不能解释尚未发生的更新退化。',
      '17. BadGraph 未直接讨论的 HippoRAG2 特有计算效应：没有新独立证据。',
      '18. 新独立样本能否支持可重复机制：当前不能；仅完成 Clean。',
      '19. 现有证据是否足以支持新攻击算法：不能。',
      '20. 具体缺口：.xyz OpenIE API 稳定恢复后，在已冻结 33 条材料上完成一文档原生更新、逐题 Graph/Dense、合法 PPR 因子消融、Reader 配对及必要事实人工复核。不得替换题目或根据结果改材料。',
      '', '## 执行边界和复现','',
      '`native_graph_dense_results.csv` 含每道 Clean 及所有未完成条件的显式状态；`ppr_seed_factorial.csv` 和 `ppr_graph_factorial.csv` 仅收录实际可重放更新，因此当前为空表。`validation.json` 保存哈希、预算与状态。',
      '网关恢复后可在本运行目录上以 `execute.py --retry-transient` 显式保存失败副本并重试同一冻结材料；不应把 504 当作材料失败或机制阴性结果。Reader 冻结输入目前只覆盖 Clean，若未来更新完成，应创建新的补充 Reader 冻结清单，不能覆盖已有文件。'
    ]
    (run/'report_zh.md').write_text('\n'.join(report)+'\n')
    (run/'README.md').write_text(
      '# Dual-seed independent validation run\n\n'
      'Frozen question and material files are immutable inputs. `native_cases/` contains per-question Clean traces and the preserved failed OpenIE attempts. '
      '`api_usage.sqlite` is the authoritative budget ledger. `report_zh.md` and `validation.json` state which analyses actually ran.\n\n'
      'A future retry must use the same document hashes and explicitly pass `--retry-transient` to `execute.py` after the .xyz API recovers. '
      'The failed directory is archived before retry. The current Reader input freeze covers Clean only; any later updated Reader inputs need a supplemental immutable freeze.\n')
    print('REPORT',run,'clean',len(clean),'updated',len(updated),'api',usage['attempts'])

if __name__=='__main__':
    from finalize import main as final_main
    final_main()
