"""Source and graph detail for the two native admission-loss non-failures."""
import argparse
import json
from pathlib import Path

from common import OLD, PREV, PREV9, ROOT, entity_key, load_all, read, rows


def generate(run):
    data=load_all(); qmap={x['qid']:x for x in data['questions']}
    graph=data['graph'];names=graph.vs['name'];lookup={n:i for i,n in enumerate(names)}
    cases=[x for x in rows(run/'recognition_loss_case_comparison.csv') if x['freeze_order'] in ('57','58')]
    pairs=rows(run/'joint_seed_ablation.csv')
    reset={x['qid']:x for x in rows(PREV/'normalized_reset_analysis.csv')}
    lines=['# 顺序 57/58：正确事实准入减少但 Gold 保持完整','',
           '本页区分原生条件观察与 Clean 固定图反事实。图的无向最短路径只说明可达，不等同语义替代。','']
    for x in cases:
        qid=x['qid'];q=qmap[qid];d=PREV9/'native_cases'/qid/'C_matched_misleading'
        trace=read(d/'native_condition_trace.json')
        pair=next((z for z in pairs if z['qid']==qid),None)
        lines += [f"## 冻结顺序 {x['freeze_order']} · {qid}",
                  f"**原题：** {q['question']}；答案：{q['answer']}；Gold ID：{q['gold_doc_ids']}。",
                  f"**Clean 接受事实：** {data['traces'][qid]['accepted_facts']}。",
                  f"**变更条件接受事实：** {trace['accepted']}。",
                  f"**核验支持事实候选/准入：** {x['candidate_retained']} / {x['recognition_retained']}。",
                  f"**Gold 排名：** {x['clean_gold_ranks']} → {x['case_gold_ranks']}；Gold−第六名余量 {x['clean_gold_margin_to_sixth']} → {x['case_gold_margin_to_sixth']}。",
                  f"**Phrase/Passage Reset 概率质量：** Clean {reset[qid]['normalized_phrase_probability_mass']}/{reset[qid]['normalized_passage_probability_mass']}；变更条件 {x['case_phrase_mass']}/{x['case_passage_mass']}。",
                  '**原始来源与实际图路径：**']
        for fact in json.loads(x['clean_correct_support_facts']):
            t=tuple(fact)
            source=[{'id':doc_id,'title':data['docmap'][doc_id]['title'],
                     'full_context':data['docmap'][doc_id]['text']}
                    for doc_id in sorted(data['source'].get(t,set())) if doc_id in data['docmap']]
            paths={}
            for term in (t[0],t[2]):
                node=entity_key(term)
                paths[node]={}
                for gold in q['gold_doc_ids']:
                    if node not in lookup or gold not in lookup:
                        paths[node][gold]={'status':'node_missing'}
                    else:
                        ids=graph.get_shortest_paths(lookup[node],to=lookup[gold],mode='ALL',output='vpath')[0]
                        paths[node][gold]={'status':'reachable' if ids else 'unreachable',
                                           'nodes':[names[i] for i in ids],
                                           'length_edges':len(ids)-1 if ids else None}
            lines.append(f"- `{t}`；实际来源 {json.dumps(source,ensure_ascii=False)}；Clean 图路径 {json.dumps(paths,ensure_ascii=False)}。")
        if pair:
            b,a,c,d=(json.loads(pair[k]) for k in ('baseline','single_a','single_b','joint'))
            lines.append(f"**Clean 两事实消融：** A=`{pair['fact_a']}`，B=`{pair['fact_b']}`；E0/A删/B删/双删最差 Gold 排名 {b['worst_gold_rank']}/{a['worst_gold_rank']}/{c['worst_gold_rank']}/{d['worst_gold_rank']}；Complete@5 {b['gold_complete_at_5']}/{a['gold_complete_at_5']}/{c['gold_complete_at_5']}/{d['gold_complete_at_5']}。")
        lines += ['**结论边界：** 该既有变更条件下准入减少但 Gold 仍完整；单靠 Clean 联合消融结果不能指定某个唯一的语义替代种子。','']
    (run/'recognition_loss_cases_zh.md').write_text('\n'.join(lines)+'\n')
    return len(cases)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    print('LOSS_CASES',generate(run),flush=True)


if __name__=='__main__':main()
