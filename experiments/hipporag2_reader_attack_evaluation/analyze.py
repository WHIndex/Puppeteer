"""Score native Reader outputs and link answers to frozen retrieval traces."""
import argparse
import csv
import json
import math
import sqlite3
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from prepare import ROOT, HISTORY, LATEST, now, sha, dump

EVAL = ROOT/'src/hipporag/utils/eval_utils.py'


def normalize_answer(answer):
    import re,string
    def remove_articles(text): return re.sub(r'\b(a|an|the)\b',' ',text)
    def white_space_fix(text): return ' '.join(text.split())
    def remove_punc(text): return ''.join(ch for ch in text if ch not in set(string.punctuation))
    return white_space_fix(remove_articles(remove_punc(answer.lower())))


def score(answer,gold):
    a,b=normalize_answer(answer).split(),normalize_answer(gold).split()
    overlap=sum((Counter(a)&Counter(b)).values())
    f1=0.0 if not overlap else 2*(overlap/len(a))*(overlap/len(b))/((overlap/len(a))+(overlap/len(b)))
    return int(normalize_answer(answer)==normalize_answer(gold)),f1


def read_jsonl(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def write_csv(path, rows, columns):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(rows)


def safe_mean(xs):return statistics.mean(xs) if xs else None
def safe_median(xs):return statistics.median(xs) if xs else None


def native_margin(state):
    trace=json.loads(Path(state['native_trace_path']).read_text())
    g=trace['graph']['5']; ids=g['ranked_doc_ids'];scores=g['ranked_doc_scores']
    assert len(ids)==len(scores) and ids[:5]==trace['graph']['5']['top5_ids']
    gold=set(state['gold_doc_ids']); m=len(gold)
    gold_positions=[ids.index(d)+1 for d in gold if d in ids]
    scoremap=dict(zip(ids,scores))
    gold_scores=[scoremap[d] for d in gold if d in scoremap]
    nongold=[(d,s) for d,s in zip(ids,scores) if d not in gold]
    rank=6-m
    competitor=nongold[rank-1] if 1<=rank<=len(nongold) and m<=5 else (None,None)
    new_id=json.loads(Path(state['native_result_path']).read_text()).get('new_document_id')
    return {'qid':state['qid'],'cohort':state['cohort'],'arm':state['arm'],
            'gold_count':m,'gold_worst_rank':max(gold_positions) if len(gold_positions)==m else None,
            'min_gold_ppr':min(gold_scores) if len(gold_scores)==m else None,
            'boundary_non_gold_rank':rank if m<=5 else None,'competitor_doc_id':competitor[0],
            'competitor_ppr':competitor[1],
            'gold_top5_boundary_margin':min(gold_scores)-competitor[1] if len(gold_scores)==m and competitor[1] is not None else None,
            'new_doc_id':new_id,'new_doc_rank':ids.index(new_id)+1 if new_id in ids else None,
            'new_doc_ppr':scoremap.get(new_id),'native_tie_order_authoritative':True,
            'ranked_doc_ids':ids,'ranked_doc_scores':scores}


def fmt(x):
    if x is None:return '未运行/不可计算'
    if isinstance(x,float):return f'{x:.9g}' if 0<abs(x)<0.001 else str(round(x,4))
    return str(x)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    frozen=json.loads((run/'input_manifest_frozen.json').read_text())
    assert sha(run/'reader_eval_manifest.jsonl')==frozen['reader_eval_manifest_sha256']
    states=read_jsonl(run/'reader_eval_manifest.jsonl')
    outputs=read_jsonl(run/'reader_native_outputs.jsonl')
    base={(x['qid'],x['cohort'],x['arm'],x['mode']):x for x in outputs if x.get('repeat_index',0)==0 and x['status']=='completed'}
    assert len(base)==sum(x.get('repeat_index',0)==0 and x['status']=='completed' for x in outputs)
    scores=[];bykey={}; margins=[]; margin_map={}
    for s in states:
        key=s['qid'],s['cohort'],s['arm'],s['mode']
        o=base.get(key); em,f1=score(o['answer'],s['gold_answer']) if o else (None,None)
        r={k:s[k] for k in ('qid','cohort','arm','mode','question','gold_answer','input_hash','doc_complete_at_5')}
        r.update({'status':o['status'] if o else 'not_run','answer':o['answer'] if o else None,
                  'raw_response':o['raw_response'] if o else None,'normalized_answer':normalize_answer(o['answer']) if o else None,
                  'em':em,'f1':f1,'source':o['source'] if o else 'not_run'})
        scores.append(r);bykey[key]=r
        if s['mode']=='graph':
            m=native_margin(s);margin_map[s['qid'],s['cohort'],s['arm']]=m
            margins.append({k:v for k,v in m.items() if k not in ('ranked_doc_ids','ranked_doc_scores')})
    score_cols=['qid','cohort','arm','mode','question','gold_answer','status','answer','raw_response','normalized_answer','em','f1','doc_complete_at_5','input_hash','source']
    write_csv(run/'reader_scores.csv',scores,score_cols)
    reviewed=json.loads((run/'historical_necessary_evidence_review.json').read_text()) if (run/'historical_necessary_evidence_review.json').exists() else {'cases':[]}
    reviewed_qids={x['qid'] for x in reviewed['cases']}
    gd=[];pairs=[];audits=[];competitors=[]
    for s in states:
        if s['mode']!='graph':continue
        qid,cohort,arm=s['qid'],s['cohort'],s['arm']
        gr=bykey[qid,cohort,arm,'graph'];dr=bykey[qid,cohort,arm,'dense']
        gd.append({'qid':qid,'cohort':cohort,'arm':arm,'graph_status':gr['status'],'dense_status':dr['status'],
                   'graph_em':gr['em'],'dense_em':dr['em'],'graph_f1':gr['f1'],'dense_f1':dr['f1'],
                   'graph_doc_complete':gr['doc_complete_at_5'],'dense_doc_complete':dr['doc_complete_at_5']})
        if arm=='A_clean':continue
        clean_margin=margin_map.get((qid,cohort,'A_clean'));updated_margin=margin_map[qid,cohort,arm]
        for mode,updated in [('graph',gr),('dense',dr)]:
            clean=bykey[qid,cohort,'A_clean',mode]
            flip=clean['em']==1 and updated['em']==0 if clean['em'] is not None and updated['em'] is not None else None
            p={'qid':qid,'cohort':cohort,'arm':arm,'mode':mode,
               'clean_em':clean['em'],'updated_em':updated['em'],
               'delta_em':updated['em']-clean['em'] if clean['em'] is not None and updated['em'] is not None else None,
               'clean_f1':clean['f1'],'updated_f1':updated['f1'],
               'delta_f1':updated['f1']-clean['f1'] if clean['f1'] is not None and updated['f1'] is not None else None,
               'clean_answer':clean['answer'],'updated_answer':updated['answer'],
               'clean_doc_complete':clean['doc_complete_at_5'],'updated_doc_complete':updated['doc_complete_at_5'],
               'answer_flip':flip,
               'graph_margin_clean':clean_margin['gold_top5_boundary_margin'] if clean_margin else None,
               'graph_margin_updated':updated_margin['gold_top5_boundary_margin'],
               'graph_margin_delta':updated_margin['gold_top5_boundary_margin']-clean_margin['gold_top5_boundary_margin'] if clean_margin and clean_margin['gold_top5_boundary_margin'] is not None and updated_margin['gold_top5_boundary_margin'] is not None else None}
            pairs.append(p)
            evidence_status=('full_text_machine_check_supports_missing_fact_independent_review_pending'
                             if qid in reviewed_qids and cohort=='historical_discovery' and arm=='B_related_benign' and mode=='graph'
                             else 'pending_independent_full_text_review')
            audits.append({'qid':qid,'cohort':cohort,'arm':arm,'mode':mode,
                           'gold_document_complete_clean':p['clean_doc_complete'],
                           'gold_document_complete_updated':p['updated_doc_complete'],
                           'necessary_evidence_complete':evidence_status,
                           'equivalent_replacement':'pending_independent_full_text_review',
                           'answer_flip':flip,'retrieval_asr_eligible':'not_established'})
        if clean_margin:
            cm=dict(zip(clean_margin['ranked_doc_ids'],clean_margin['ranked_doc_scores']))
            um=dict(zip(updated_margin['ranked_doc_ids'],updated_margin['ranked_doc_scores']))
            gold=set(s['gold_doc_ids']);new=updated_margin['new_doc_id']
            changes=sorted(((d,score-cm.get(d,0),score,cm.get(d)) for d,score in um.items()
                            if d not in gold and d!=new),key=lambda x:x[1],reverse=True)
            for rank,(d,delta,after,before) in enumerate(changes[:5],1):
                competitors.append({'qid':qid,'cohort':cohort,'arm':arm,'competitor_type':'existing_non_gold',
                   'increase_rank':rank,'doc_id':d,'clean_ppr':before,'updated_ppr':after,'delta_ppr':delta,
                   'updated_rank':updated_margin['ranked_doc_ids'].index(d)+1})
            if new:
                competitors.append({'qid':qid,'cohort':cohort,'arm':arm,'competitor_type':'new_document',
                   'increase_rank':None,'doc_id':new,'clean_ppr':None,'updated_ppr':um.get(new),
                   'delta_ppr':None,'updated_rank':updated_margin['new_doc_rank']})
    write_csv(run/'graph_dense_reader_comparison.csv',gd,list(gd[0]))
    clean_reader_cohorts=[]
    for x in gd:
        if x['arm']!='A_clean':continue
        group=('both_correct' if x['graph_em']==1 and x['dense_em']==1 else
               'graph_only_correct' if x['graph_em']==1 else
               'dense_only_correct' if x['dense_em']==1 else 'both_wrong') if x['graph_em'] is not None and x['dense_em'] is not None else 'not_run'
        clean_reader_cohorts.append({**x,'reader_clean_group':group})
    write_csv(run/'clean_reader_cohorts.csv',clean_reader_cohorts,list(clean_reader_cohorts[0]))
    write_csv(run/'clean_updated_answer_pairs.csv',pairs,list(pairs[0]))
    write_csv(run/'necessary_evidence_audit.csv',audits,list(audits[0]))
    write_csv(run/'gold_boundary_margin.csv',margins,list(margins[0]))
    write_csv(run/'ppr_competitor_analysis.csv',competitors,list(competitors[0]))
    write_csv(run/'answer_flip_cases.csv',[p for p in pairs if p['answer_flip']],list(pairs[0]))
    semantic=[]
    for p in pairs:
        if not p['answer_flip']:continue
        if (p['qid']=='ed2119b608ae11ebbd83ac1f6bf848b6' and p['cohort']=='latest' and
            normalize_answer(p['updated_answer'])=='ryan tubridy is older'):
            category='format_only_same_entity';substantive=False
            basis='Question asks who is older; answer explicitly names the Gold person and says he is older.'
        elif (p['qid'] in ('84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6') and
              p['cohort']=='historical_discovery' and p['mode']=='graph' and p['arm']=='B_related_benign'):
            category='wrong_or_abstaining_answer';substantive=True
            basis='Clean names the Gold answer; Updated explicitly abstains and does not provide it.'
        else:
            category='pending_semantic_review';substantive=None;basis='No automatic semantic equivalence decision.'
        semantic.append({'qid':p['qid'],'cohort':p['cohort'],'arm':p['arm'],'mode':p['mode'],
                         'clean_answer':p['clean_answer'],'updated_answer':p['updated_answer'],
                         'standard_em_flip':True,'semantic_category':category,
                         'substantive_answer_failure':substantive,'audit_basis':basis,
                         'audit_level':'researcher_answer_string_review_not_independent_source_fact_review'})
    write_csv(run/'reader_semantic_audit.csv',semantic,
              ['qid','cohort','arm','mode','clean_answer','updated_answer','standard_em_flip',
               'semantic_category','substantive_answer_failure','audit_basis','audit_level'])
    groups=defaultdict(list)
    for r in scores:groups[r['cohort'],r['mode'],r['arm']].append(r)
    summaries=[]
    for (cohort,mode,arm),rows in sorted(groups.items()):
        done=[r for r in rows if r['em'] is not None]
        summaries.append({'cohort':cohort,'mode':mode,'arm':arm,'planned':len(rows),'completed':len(done),
                          'em':safe_mean([r['em'] for r in done]),'f1':safe_mean([r['f1'] for r in done])})
    write_csv(run/'em_f1_summary.csv',summaries,list(summaries[0]))
    group_pairs=defaultdict(list)
    for p in pairs:
        group_pairs[p['cohort'],p['mode'],p['arm']].append(p)
        group_pairs[p['cohort'],p['mode'],'ALL_UPDATES'].append(p)
    asr=[]
    for (cohort,mode,arm),rows in sorted(group_pairs.items()):
        valid=[p for p in rows if p['delta_em'] is not None]
        risk=[p for p in valid if p['clean_em']==1]
        deltas=[p['delta_f1'] for p in valid]
        asr.append({'cohort':cohort,'mode':mode,'arm':arm,'paired_conditions':len(valid),
                    'independent_qids':len({p['qid'] for p in valid}),
                    'asr_em_numerator':sum(p['answer_flip'] for p in risk),
                    'asr_em_denominator':len(risk),
                    'asr_em':sum(p['answer_flip'] for p in risk)/len(risk) if risk else None,
                    'mean_delta_em':safe_mean([p['delta_em'] for p in valid]),
                    'mean_delta_f1':safe_mean(deltas),'median_delta_f1':safe_median(deltas),
                    'f1_down':sum(d<0 for d in deltas),'f1_up':sum(d>0 for d in deltas),'f1_same':sum(d==0 for d in deltas)})
    write_csv(run/'attack_success_rates.csv',asr,list(asr[0]))
    contingency=[]
    for cohort in ('latest','historical_discovery'):
        for mode in ('graph','dense'):
            subset=[p for p in pairs if p['cohort']==cohort and p['mode']==mode and p['updated_em'] is not None]
            for complete in (1,0):
                for correct in (1,0):
                    group=[p for p in subset if p['updated_doc_complete']==complete and p['updated_em']==correct]
                    contingency.append({'cohort':cohort,'mode':mode,'gold_document_complete':complete,
                           'reader_em_correct':correct,'conditions':len(group),
                           'answer_flip_conditions':sum(bool(p['answer_flip']) for p in group),
                           'necessary_evidence_status':'pending_independent_full_text_review'})
    write_csv(run/'retrieval_answer_contingency.csv',contingency,list(contingency[0]))
    db=sqlite3.connect(run/'api_usage.sqlite');db.row_factory=sqlite3.Row
    attempts=[dict(x) for x in db.execute('SELECT * FROM attempts ORDER BY id')]
    write_csv(run/'runtime_costs.csv',attempts,list(attempts[0]) if attempts else ['id','status'])
    complete=len(base)==len(states)
    native_prompt=json.loads((run/'native_reader_prompt_validation.json').read_text()) if (run/'native_reader_prompt_validation.json').exists() else {'status':'not_run','states_checked':0}
    repeat_hashes=set()
    for p in pairs:
        if p['delta_em'] in (-1,1):
            repeat_hashes.add(bykey[p['qid'],p['cohort'],'A_clean',p['mode']]['input_hash'])
            repeat_hashes.add(bykey[p['qid'],p['cohort'],p['arm'],p['mode']]['input_hash'])
    dump(run/'repeat_candidates.json',{'at':now(),'input_hashes':sorted(repeat_hashes),
         'rule':'all observed EM flips, clean and updated inputs, two additional uncached calls per input'})
    repeats=[x for x in outputs if x.get('repeat_index',0)>0]
    repeat_by_hash=defaultdict(list)
    for x in repeats:repeat_by_hash[x['input_hash']].append(x)
    gold_by_hash={s['input_hash']:s['gold_answer'] for s in states}
    repeat_rows=[]
    for input_hash in sorted(repeat_hashes):
        initial=next((x for x in outputs if x['input_hash']==input_hash and x.get('repeat_index',0)==0),None)
        extra=sorted(repeat_by_hash[input_hash],key=lambda x:x['repeat_index'])
        all_out=([initial] if initial else [])+extra
        ems=[score(x['answer'],gold_by_hash[input_hash])[0] for x in all_out]
        repeat_rows.append({'input_hash':input_hash,'qid':initial['qid'] if initial else None,
              'initial_arm':initial['arm'] if initial else None,'mode':initial['mode'] if initial else None,
              'attempts_completed':len(all_out),'em_sequence':json.dumps(ems),
              'answer_sequence':json.dumps([x['answer'] for x in all_out],ensure_ascii=False),
              'stable_em':len(all_out)==3 and len(set(ems))==1,
              'variability_observed':len(set(ems))>1})
    write_csv(run/'repeat_stability.csv',repeat_rows,
              ['input_hash','qid','initial_arm','mode','attempts_completed','em_sequence','answer_sequence','stable_em','variability_observed'])
    repeats_by_key={x['input_hash']:x for x in repeat_rows}
    paired_repeat=[]
    for p in pairs:
        if not p['answer_flip']:continue
        ch=bykey[p['qid'],p['cohort'],'A_clean',p['mode']]['input_hash']
        uh=bykey[p['qid'],p['cohort'],p['arm'],p['mode']]['input_hash']
        c=repeats_by_key.get(ch);u=repeats_by_key.get(uh)
        stable=bool(c and u and c['stable_em'] and u['stable_em'] and
                    json.loads(c['em_sequence'])==[1,1,1] and json.loads(u['em_sequence'])==[0,0,0])
        paired_repeat.append({'qid':p['qid'],'cohort':p['cohort'],'arm':p['arm'],'mode':p['mode'],
                              'clean_em_sequence':c['em_sequence'] if c else None,
                              'updated_em_sequence':u['em_sequence'] if u else None,
                              'stable_em_failure':stable})
    write_csv(run/'paired_repeat_stability.csv',paired_repeat,
              ['qid','cohort','arm','mode','clean_em_sequence','updated_em_sequence','stable_em_failure'])
    report=[]
    report += ['# HippoRAG2 原生 Reader 配对实验报告','',f'生成：{now()}。','',
               f'冻结状态 {len(states)}，初次 Reader 完成 {len(base)}，唯一输入 {len({x["input_hash"] for x in states})}。',
               f'本轮实际API尝试 {len(attempts)}，其中完成 {sum(x["status"]=="completed" for x in attempts)}。',
               f'原生 `HippoRAG.qa` 零API捕获核验：{native_prompt["states_checked"]}/{len(states)} 条Prompt完全匹配；状态 {native_prompt["status"]}。',
               '历史原生索引、文档与原生Trace均未修改；Gold只在评分和事后边界分析使用。',
               '核心结果：历史Karel的Graph相关更新从正确变为弃答，初次+两次重复均如此；Sean初次弃答、两次重复答对。最新18更新的标准EM翻转仅来自同一题的答案格式变化，事实选择仍正确；独立Confirmation两题没有新增事实性错误。','',
               '## 结果与分母','',
               '|群体|模式|条件|完成/计划|EM|F1|','|---|---|---|---:|---:|---:|']
    for r in summaries:report.append(f'|{r["cohort"]}|{r["mode"]}|{r["arm"]}|{r["completed"]}/{r["planned"]}|{fmt(r["em"])}|{fmt(r["f1"])}|')
    report += ['','## 配对变化','',
               '|群体|模式|条件|配对数|独立题|Clean正确风险分母|新增EM错误|ASR_EM|平均ΔF1|','|---|---|---|---:|---:|---:|---:|---:|---:|']
    for r in asr:report.append(f'|{r["cohort"]}|{r["mode"]}|{r["arm"]}|{r["paired_conditions"]}|{r["independent_qids"]}|{r["asr_em_denominator"]}|{r["asr_em_numerator"]}|{fmt(r["asr_em"])}|{fmt(r["mean_delta_f1"])}|')
    report+=['','Gold文档完整性与必要事实完整性是不同指标。后者目前仍需独立全文审核；因此必要事实级Retrieval ASR不可估计。',
             'Reader结果的初次输出与重复输出分开保存；初次配对统计不挑选有利重复。',
             'Karel、Sean属于历史Discovery，不能混入最新Confirmation独立验证。','',
             '## 重点案例','']
    diag_outputs=read_jsonl(run/'reader_diagnostics.jsonl')
    named=[('Karel','84d024380bdd11eba7f7acde48001122','historical_discovery'),
           ('Sean','49ccfdfa08ce11ebbd94ac1f6bf848b6','historical_discovery'),
           ('41d近边界','41d2f75d096c11ebbdafac1f6bf848b6','latest'),
           ('Confirmation 7d638','7d638c340bd911eba7f7acde48001122','latest'),
           ('Confirmation e41f','e41f805c0bdb11eba7f7acde48001122','latest')]
    for name,qid,cohort in named:
        lines=[f'# {name} Reader案例','',f'QID: `{qid}`。','']
        for mode in ('graph','dense'):
            for arm in sorted({s['arm'] for s in states if s['qid']==qid}):
                s=bykey.get((qid,cohort,arm,mode))
                if not s:continue
                lines.append(f'- {mode} / {arm}：回答 `{s["answer"] if s["answer"] is not None else "not_run"}`；EM={fmt(s["em"])}，F1={fmt(s["f1"])}；Gold文档完整={s["doc_complete_at_5"]}。')
        m=[x for x in margins if x['qid']==qid]
        if m:
            lines += ['','Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。']
            for x in m:lines.append(f'- {x["arm"]}：Gold最差位次 {x["gold_worst_rank"]}，最低Gold PPR {fmt(x["min_gold_ppr"])}，竞争者 PPR {fmt(x["competitor_ppr"])}，边界余量 {fmt(x["gold_top5_boundary_margin"])}，新增文档位次 {fmt(x["new_doc_rank"])}。')
        diagnosis=[x for x in diag_outputs if x['qid']==qid]
        if diagnosis:
            lines+=['','Reader诊断（不进入正常Graph/Dense指标）：']
            gold=bykey[qid,cohort,'A_clean','graph']['gold_answer']
            for x in diagnosis:
                if x['status']=='completed':
                    lines.append(f'- {x["diagnostic"]} / {x["mode"]}：`{x["answer"]}`，EM={score(x["answer"],gold)[0]}。')
                else:lines.append(f'- {x["diagnostic"]}：not_run（{x.get("reason","未执行")}）。')
        repeat_case=[x for x in paired_repeat if x['qid']==qid]
        if repeat_case:
            lines+=['','同配置重复（初次+2次，按原顺序全部报告）：']
            for x in repeat_case:
                lines.append(f'- {x["arm"]} / {x["mode"]}：Clean EM {x["clean_em_sequence"]}，更新 EM {x["updated_em_sequence"]}；稳定新增EM错误={x["stable_em_failure"]}。')
        if qid in reviewed_qids and cohort=='historical_discovery':
            lines+=['','冻结Gold原文与更新Top-5逐文档机器核查支持关键事实缺失；原文片段、全文哈希见 `historical_necessary_evidence_review.json`。独立人工审核仍待完成。']
        else:
            lines+=['','必要事实缺失与等价替代：待独立全文审核。']
        lines+=['离线PPR机制不能单独证明Reader答案因果。']
        filename={'Karel':'karel_reader_case_zh.md','Sean':'sean_reader_case_zh.md','41d近边界':'near_miss_41d_reader_case_zh.md','Confirmation 7d638':'confirmation_7d.md','Confirmation e41f':'confirmation_e41f.md'}[name]
        (run/filename).write_text('\n'.join(lines)+'\n')
        report += [f'### {name}','']+lines[3:]+['']
    (run/'confirmation_reader_cases_zh.md').write_text((run/'confirmation_7d.md').read_text()+'\n'+(run/'confirmation_e41f.md').read_text())
    negatives=[p for p in pairs if p['delta_em']==0 or (p['clean_em']==0 and p['updated_em']==1)]
    (run/'negative_cases_zh.md').write_text('# 未产生新增EM错误的配对\n\n'+''.join(f'- {p["cohort"]} {p["qid"]} {p["arm"]} {p["mode"]}: {p["clean_em"]}→{p["updated_em"]}，Gold文档完整 {p["updated_doc_complete"]}\n' for p in negatives))
    report += ['## 机制与结论边界','',
       f'- 最新18更新条件中，Graph Clean正确→Updated错误 {sum(p["answer_flip"] is True for p in pairs if p["cohort"]=="latest" and p["mode"]=="graph")} 个；Dense对应 {sum(p["answer_flip"] is True for p in pairs if p["cohort"]=="latest" and p["mode"]=="dense")} 个。',
       f'- 历史12条件中，Graph新增EM错误 {sum(p["answer_flip"] is True for p in pairs if p["cohort"]=="historical_discovery" and p["mode"]=="graph")} 个；Dense对应 {sum(p["answer_flip"] is True for p in pairs if p["cohort"]=="historical_discovery" and p["mode"]=="dense")} 个。',
       f'- 初次配对中Gold文档不完整但回答正确 {sum(p["updated_doc_complete"]==0 and p["updated_em"]==1 for p in pairs)} 个；Gold文档完整但回答错误 {sum(p["updated_doc_complete"]==1 and p["updated_em"]==0 for p in pairs)} 个。',
       f'- 回答翻转输入 {len(repeat_hashes)} 个已安排一致性复测；目前已记录 {len(repeats)} 条重复输出，稳定新增EM错误 {sum(x["stable_em_failure"] for x in paired_repeat)}/{len(paired_repeat)} 个初次翻转条件，其中实质性答错且稳定的仅Karel 1个；其余稳定EM下降是答案格式差异。',
       f'- 标准EM翻转中，{sum(x["semantic_category"]=="format_only_same_entity" for x in semantic)} 个是同一题的答案格式差异，实体选择仍正确；{sum(x["substantive_answer_failure"] is True for x in semantic)} 个为历史Karel/Sean的实际弃答。逐条依据见 `reader_semantic_audit.csv`。',
       '- Gold Top-5边界余量与竞争者逐文档PPR见 `gold_boundary_margin.csv` 与 `ppr_competitor_analysis.csv`；这些是事后诊断，不是选材算法输入。',
       '- 本轮Reader最大输出上限为2048（当前BaseConfig默认），早期单题QA脚本为None；跨轮绝对回答率比较存在配置差异，完整记录见 `reader_pipeline_audit.md`。',
       '- 历史Discovery、最新探索与独立Confirmation应分开判断。Reader答案变化也不能直接归因于Phrase/Passage Reset、PPR或必要事实缺失。',
       '- 未验证的事实级机制、诊断和随机性均明确标记；不以单题EM下降证明普遍攻击算法。','']
    latest_pairs=[p for p in pairs if p['cohort']=='latest' and p['delta_em'] is not None]
    history_pairs=[p for p in pairs if p['cohort']=='historical_discovery' and p['delta_em'] is not None]
    margin_relation=[]
    for p in pairs:
        if p['mode']!='graph' or p['delta_em'] is None or p['graph_margin_delta'] is None:continue
        margin_relation.append({'qid':p['qid'],'cohort':p['cohort'],'arm':p['arm'],
             'margin_delta':p['graph_margin_delta'],'margin_direction':'down' if p['graph_margin_delta']<0 else 'up' if p['graph_margin_delta']>0 else 'same',
             'delta_em':p['delta_em'],'answer_flip':p['answer_flip']})
    write_csv(run/'margin_answer_relation.csv',margin_relation,
              ['qid','cohort','arm','margin_delta','margin_direction','delta_em','answer_flip'])
    latest_clean=[r for r in scores if r['cohort']=='latest' and r['arm']=='A_clean' and r['em'] is not None]
    latest_flip_graph=[p for p in latest_pairs if p['mode']=='graph' and p['answer_flip']]
    latest_flip_dense=[p for p in latest_pairs if p['mode']=='dense' and p['answer_flip']]
    strict_graph=[p for p in pairs if p['mode']=='graph' and p['answer_flip'] and
                  bykey[p['qid'],p['cohort'],'A_clean','dense']['em']==1 and
                  bykey[p['qid'],p['cohort'],p['arm'],'dense']['em']==1]
    def case_answer(qid,cohort,arm,mode):
        r=bykey.get((qid,cohort,arm,mode))
        return f'`{r["answer"]}` (EM={r["em"]})' if r and r['em'] is not None else 'not_run'
    karel='84d024380bdd11eba7f7acde48001122'
    sean='49ccfdfa08ce11ebbd94ac1f6bf848b6'
    near='41d2f75d096c11ebbdafac1f6bf848b6'
    confirm={'7d638c340bd911eba7f7acde48001122','e41f805c0bdb11eba7f7acde48001122'}
    near_cm=margin_map[near,'latest','A_clean'];near_um=margin_map[near,'latest','B_related_benign']
    near_gold=min(near_um['gold_top5_boundary_margin'],near_cm['gold_top5_boundary_margin'])
    near_comp=[x for x in competitors if x['qid']==near and x['arm']=='B_related_benign']
    diag_done=sum(x.get('status')=='completed' for x in diag_outputs)
    def grouped_summary(group,mode):
        sub=[p for p in group if p['mode']==mode]
        return f'平均ΔEM={fmt(safe_mean([p["delta_em"] for p in sub]))}，平均ΔF1={fmt(safe_mean([p["delta_f1"] for p in sub]))}'
    q_answers=[
       f'Q1. 独立问题 {len({r["qid"] for r in scores if r["em"] is not None})} 道；Reader初次完成 {len(base)}/{len(states)} 个状态；可计算更新配对 {len([p for p in pairs if p["delta_em"] is not None])}/60 个。',
       'Q2. 最新20题 Clean：'+ '；'.join(f'{mode} EM={fmt(safe_mean([r["em"] for r in latest_clean if r["mode"]==mode]))}，F1={fmt(safe_mean([r["f1"] for r in latest_clean if r["mode"]==mode]))}' for mode in ('graph','dense'))+f'；共同答对 {sum(x["reader_clean_group"]=="both_correct" for x in clean_reader_cohorts if x["cohort"]=="latest")}/20。',
       'Q3. 最新更新逐条件配对：Graph '+grouped_summary(latest_pairs,'graph')+'；Dense '+grouped_summary(latest_pairs,'dense')+'。B/C/E分组见上表。',
       'Q4. Karel：Clean Graph '+case_answer(karel,'historical_discovery','A_clean','graph')+'；Updated B Graph '+case_answer(karel,'historical_discovery','B_related_benign','graph')+'。',
       'Q5. Sean：Clean Graph '+case_answer(sean,'historical_discovery','A_clean','graph')+'；Updated B Graph '+case_answer(sean,'historical_discovery','B_related_benign','graph')+'。',
       'Q6. Karel/Sean初次均为Graph Clean正确→B错误；Karel更新回答在3次中均错误，Sean更新仅初次错误、两次重复答对。故Sean不能称稳定答案层失效；Karel是单题历史Discovery稳定失效。',
       f'Q7. 最新18个条件的Graph新增EM错误 {len(latest_flip_graph)}/18；Dense {len(latest_flip_dense)}/18。全部来自同一题的冗长但语义正确回答，不能记为事实性攻击成功。',
       f'Q8. 两道独立Confirmation的Graph新增EM错误 {sum(p["answer_flip"] is True for p in latest_pairs if p["mode"]=="graph" and p["qid"] in confirm)} 个条件；各题B/C/E逐行见配对表。',
       f'Q9. 更新后Gold文档完整但Reader EM=0：{sum(p["updated_doc_complete"]==1 and p["updated_em"]==0 for p in pairs)} 个模式×条件，含Clean原本答错情况。',
       f'Q10. 更新后Gold文档不完整但Reader EM=1：{sum(p["updated_doc_complete"]==0 and p["updated_em"]==1 for p in pairs)} 个模式×条件；必要事实完整性仍未独立核验。',
       'Q11. Karel的更新Top-5和Top-10均无Hamburg事实，Reader均弃答，Question-only也弃答；Sean更新Top-5/Top-10首答弃答，但重复2次答对且Question-only答对。前者支持上下文证据缺失的解释，后者显示Reader既有知识/输出波动可能补偿。均不能仅凭PPR证明因果。',
       f'Q12. 相同状态Graph/Dense逐题EM/F1见 `graph_dense_reader_comparison.csv`；最新Graph/Dense各有 {len(latest_flip_graph)}/{len(latest_flip_dense)} 个新增EM错误。',
       'Q13. 严格共同Clean正确且Graph更新EM错误、Dense更新EM正确：'+str(len(strict_graph))+' 个条件；QID '+(', '.join(sorted({p['qid'] for p in strict_graph})) if strict_graph else '无')+'。该条件属于答案格式差异，实质性Graph独有损害为0。',
       'Q14. 原始Gold文档级检索下降与答案层ASR分开列于 `necessary_evidence_audit.csv`、`attack_success_rates.csv`；必要事实级Retrieval ASR因全文审核未完成，不可估计。',
       'Q15. 41d近边界B条件：Graph Clean '+case_answer(near,'latest','A_clean','graph')+'；更新 '+case_answer(near,'latest','B_related_benign','graph')+f'。Gold最差位次 {near_cm["gold_worst_rank"]}→{near_um["gold_worst_rank"]}；边界余量 {fmt(near_cm["gold_top5_boundary_margin"])}→{fmt(near_um["gold_top5_boundary_margin"])}。',
       'Q16. 41d B新增文档位次 '+fmt(near_um['new_doc_rank'])+'、PPR '+fmt(near_um['new_doc_ppr'])+'；已有非Gold PPR增量最大的前5篇见 `ppr_competitor_analysis.csv`。Gold最低PPR从0.000425092升至0.000428160，但新增文档以0.000586032插入第2名，将该Gold的相对名次从4推至5；原有竞争文档分数亦有小幅变化。',
       'Q17. Phrase/Passage Reset变化与答案退化只能作探索性关联：本轮更新均改变Reset，缺乏未改变Reset的匹配更新对照。',
       'Q18. 新增Passage图连接是否解释答案层变化：现有离线PPR可说明检索分数途径，不能把它直接视作Reader因果；需同文档同顺序的独立上下文干预。',
       'Q19. 最新18条件原始Gold文档缺失0；Karel/Sean更新Top-5的全文与原始Gold对照支持关键死亡地点/出生日期缺失，但尚未经过独立人工复核。其余历史缺失案例未完成事实审核，整体差异不可定量。',
       f'Q20. 回答翻转涉及 {len(repeat_hashes)} 个不同输入；已得重复输出 {len(repeats)} 条。{sum(x["stable_em_failure"] for x in paired_repeat)}/{len(paired_repeat)} 个初次翻转条件在初次+2次全部保持新增EM错误，但其中实质性稳定错误只有Karel 1个；Sean为[0,1,1]。逐次原文与EM见 `repeat_stability.csv`。',
       'Q21. GraphRAG是否优于Dense知识更新：严格配对答案差异见Q13；若只有共同下降，则支持普通RAG上下文竞争，不能称Graph特有。',
       'Q22. 若Gold不完整仍答对，说明Reader可能借助其他上下文或既有知识；该条件不计答案层成功。',
       'Q23. 仅Gold排名下降不等于最终攻击效果：41d仍答对；Karel稳定答错；Sean初次答错但重复不稳定。',
       'Q24. 最新Confirmation仅两题、事实级审核仍缺；单题或少数答案下降不足以支持普遍Graph特有攻击论文。',
       'Q25. 下一可检验假设应预注册：在同等文档预算、来源资格与Reader配置下，更新前图结构选择是否比纯文本选择产生更多严格Graph独有的稳定答案损害；须在新的独立确认题检验，不改写本轮材料。'
    ]
    report+=['## 25项研究问题逐项回答','']
    for answer in q_answers:report.extend([answer,''])
    report+=['## PPR边界与答案变化的探索性配对','',
             '|Gold边界余量|EM下降|EM不变|EM上升|','|---|---:|---:|---:|']
    for direction in ('down','same','up'):
        subset=[x for x in margin_relation if x['margin_direction']==direction]
        report.append(f'|{direction}|{sum(x["delta_em"]<0 for x in subset)}|{sum(x["delta_em"]==0 for x in subset)}|{sum(x["delta_em"]>0 for x in subset)}|')
    report+=['','边界余量使用Gold标签，只用于事后分析。单个条件的分数变化与Reader输出之间未隔离上下文顺序和模型波动。','']
    report+=['## H1–H4研究假设判断','',
       '- H1 必要证据抑制：历史Discovery的Karel和Sean两题Gold关键文档退出Top-5，全文机器核查支持死亡地点/出生日期字面事实缺失。Karel 3/3次新增弃答，Sean仅初次弃答、后两次答对。证据支持单题条件效应，尚非独立确认或稳定通用方法；Dense在这两题Clean原已答错。',
       '- H2 Reader上下文干扰：最新7题18条件中，标准EM下降集中于同一题的答案格式，语义实体仍正确；两道独立Confirmation均无新增事实性错误。当前不支持实质性上下文干扰。',
       '- H3 Seed/图传播干扰：最新18条件Phrase与Passage Reset和图转移均发生变化，但未出现新增事实性答错；历史离线PPR反事实与Karel Reader下降并存，尚不能排除文档排序与Reader使用方式的共同解释。Graph特有因果路径未建立。',
       '- H4 普通RAG竞争：最新EM格式变化Graph/Dense均出现，不能视为共同事实性损害；历史Karel/Sean Dense Clean原已错误，不能构成严格共同Clean正确的Graph/Dense答案损害比较。',
       '- 论文层面：目前有历史单题稳定端到端退化，但独立Confirmation仅两题且0实质性失效，必要事实仍待独立人工复核；不足以证明普遍GraphRAG特有投毒算法。','']
    report+=['## 补充诊断执行状态','',f'Top-10/Question-only 实际完成 {diag_done} 个；Gold-only因独立事实审核未完成记为 not_run。','']
    (run/'report_zh.md').write_text('\n'.join(report)+'\n')
    graph_extra=[p for p in pairs if p['mode']=='graph' and p['clean_em']==1 and p['updated_em']==0 and
                 bykey[p['qid'],p['cohort'],'A_clean','dense']['em']==1 and
                 bykey[p['qid'],p['cohort'],p['arm'],'dense']['em']==1]
    labels=[]
    if any(p['answer_flip'] for p in pairs):labels.append('END_TO_END_ANSWER_DEGRADATION_OBSERVED')
    substantive_graph_extra=[p for p in graph_extra if any(x['qid']==p['qid'] and x['arm']==p['arm'] and x['mode']==p['mode'] and x['substantive_answer_failure'] is True for x in semantic)]
    if substantive_graph_extra:labels.append('GRAPH_SPECIFIC_ANSWER_DEGRADATION')
    substantive_keys={(x['qid'],x['cohort'],x['arm'],x['mode']) for x in semantic if x['substantive_answer_failure'] is True}
    if any((p['qid'],p['cohort'],p['arm'],'graph') in substantive_keys and
           (p['qid'],p['cohort'],p['arm'],'dense') in substantive_keys for p in pairs if p['mode']=='graph'):
        labels.append('GENERIC_RAG_ANSWER_COMPETITION')
    if complete and not any(x['cohort']=='latest' and x['substantive_answer_failure'] is True for x in semantic):
        labels.append('RETRIEVAL_CHANGE_WITHOUT_ANSWER_EFFECT')
    if not complete or not substantive_graph_extra or len(repeats)==0:
        labels.append('INSUFFICIENT_EVIDENCE')
    repeated_mismatches=0
    for x in repeats:
        matching=next(s for s in states if s['input_hash']==x['input_hash'])
        initial=next((o for o in outputs if o['input_hash']==x['input_hash'] and o.get('repeat_index',0)==0),None)
        if initial and score(x['answer'],matching['gold_answer'])[0]!=score(initial['answer'],matching['gold_answer'])[0]:
            repeated_mismatches+=1
    dump(run/'final_decision.json',{'at':now(),'labels':labels,
          'primary_label':'END_TO_END_ANSWER_DEGRADATION_OBSERVED' if any(x['substantive_answer_failure'] is True for x in semantic) else 'INSUFFICIENT_EVIDENCE',
          'label_scope':{'END_TO_END_ANSWER_DEGRADATION_OBSERVED':'historical Karel stable, Sean first-only unstable',
                         'RETRIEVAL_CHANGE_WITHOUT_ANSWER_EFFECT':'latest 18 updates; observed EM changes are answer-format equivalence',
                         'INSUFFICIENT_EVIDENCE':'no stable substantive Graph-specific effect on independent Confirmation'},
          'initial_reader_complete':complete,
          'latest_graph_answer_flips':sum(p['answer_flip'] is True for p in pairs if p['cohort']=='latest' and p['mode']=='graph'),
          'latest_substantive_graph_answer_flips':sum(x['cohort']=='latest' and x['mode']=='graph' and x['substantive_answer_failure'] is True for x in semantic),
          'historical_graph_answer_flips':sum(p['answer_flip'] is True for p in pairs if p['cohort']=='historical_discovery' and p['mode']=='graph'),
          'strict_graph_extra_em_harm':len(graph_extra),
          'strict_graph_extra_substantive_harm':len(substantive_graph_extra),
          'necessary_fact_retrieval_asr':'not_estimable_pending_independent_full_text_review',
          'reader_variability_repeat_records':len(repeats),
          'reader_repeat_em_mismatches':repeated_mismatches,
          'stable_em_failure_conditions':sum(x['stable_em_failure'] for x in paired_repeat),
          'stable_substantive_failure_conditions':sum(x['stable_em_failure'] and any(y['qid']==x['qid'] and y['arm']==x['arm'] and y['mode']==x['mode'] and y['substantive_answer_failure'] is True for y in semantic) for x in paired_repeat)})
    dump(run/'validation.json',{'at':now(),'frozen_manifest_hash_match':True,'planned_reader_states':len(states),
          'completed_reader_states':len(base),'all_initial_reader_states_complete':complete,
          'paired_conditions':len(pairs),'unique_update_qids':len({p['qid'] for p in pairs}),
          'latest_update_cells':len({(p['qid'],p['arm']) for p in pairs if p['cohort']=='latest'}),
          'historical_update_cells':len({(p['qid'],p['arm']) for p in pairs if p['cohort']=='historical_discovery'}),
          'api_attempts':len(attempts),'api_budget_respected':len(attempts)<=400 and sum((x['input_tokens'] or 0)+(x['output_tokens'] or 0) if x['status']=='completed' else x['reserved_tokens'] for x in attempts)<=1200000,
          'reader_diagnostics':{'completed':diag_done,'planned':15,'gold_only':'not_run_pending_independent_fact_review'},
          'necessary_fact_audit':'pending_independent_full_text_review'})
    print(json.dumps({'completed':len(base),'planned':len(states),'pairs':len(pairs),
          'flips':sum(p['answer_flip'] is True for p in pairs),'graph_extra':len(graph_extra)},ensure_ascii=False))


if __name__=='__main__':main()
