"""Recheck prior source and answer evidence without upgrading machine review to human approval."""
import argparse
import csv
import json
from pathlib import Path

from prepare import ROOT, OLD, PREV, READ_CAUSE, sha, dump, now
import hashlib


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    prior=json.loads((PREV/'historical_necessary_evidence_review.json').read_text())
    assert len(prior['cases'])==2
    old_validation=json.loads((PREV/'validation.json').read_text())
    new_validation=json.loads((READ_CAUSE/'validation.json').read_text())
    assert old_validation['status']=='passed' and new_validation['status']=='passed'
    rows=list(csv.DictReader((READ_CAUSE/'semantic_answer_reassessment.csv').open()))
    initial=[x for x in rows if x['output_kind']=='initial']
    assert len(rows)==145 and len(initial)==112
    pending=[x for x in rows if x['semantic_status']=='pending_human_review']
    assert len(pending)==1 and pending[0]['qid']=='979c47d20bdc11eba7f7acde48001122'
    def count(status):return sum(x['semantic_status']==status for x in initial)
    official_wrong=sum(x['official_em']=='0' for x in initial)
    format_correct=sum(x['official_em']=='0' and x['semantic_status']=='semantic_correct' for x in initial)
    assert official_wrong==40 and format_correct==17
    new_openie=[json.loads(s) for s in (ROOT/'runs/20261116_021915_hipporag2_graph_attack_evaluation/native_openie_results.jsonl').read_text().splitlines() if s]
    qa={x['_id']:x for x in json.loads((ROOT/'reproduce/dataset/2wikimultihopqa.json').read_text())}
    corpus=json.loads((ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
    docs={'chunk-'+hashlib.md5((x['title']+'\n'+x['text']).encode()).hexdigest():x['title']+'\n'+x['text'] for x in corpus}
    cases=[]
    for x in prior['cases']:
        assert len(x['updated_top5'])==5 and not x['literal_fact_or_date_found_in_updated_top5']
        native=json.loads((OLD/'native_cases'/x['qid']/'A_clean/query/native_result.json').read_text())
        gold_sources=[{'doc_id':d,'sha256':hashlib.sha256(docs[d].encode()).hexdigest(),
                       'title':docs[d].split('\n',1)[0],'full_text':docs[d]} for d in native['gold_doc_ids']]
        cases.append({'qid':x['qid'],'case':x['case'],'necessary_fact':x['necessary_fact'],
            'clean_source_doc_id':x['clean_source_doc_id'],'clean_source_sha256':x['clean_source_sha256'],
            'original_gold_sources':gold_sources,'frozen_gold_relation_chain_for_researcher_review':qa[x['qid']]['evidences'],
            'original_supporting_fact_locators':qa[x['qid']]['supporting_facts'],
            'updated_top5':[{'rank':d['rank'],'doc_id':d['doc_id'],'title':d['title'],'sha256':d['sha256']} for d in x['updated_top5']],
            'machine_literal_fact_missing':True,'equivalent_source_exhaustive_review':'not_identifiable',
            'OpenIE_attribution_review':'pending_independent_human_review',
            'independent_human_review':'pending_independent_human_review'})
    dump(run/'fact_review_readiness.json',{'at':now(),'status':'machine_audited_pending_independent_human_review',
         'historical_cases':cases,'new_openie_rows_examined':len(new_openie),
         'new_openie_independent_fact_approvals':0,
         'Rockland_specificity':'source text says Rockland, California; machine evidence suggests same named town but independent adjudication pending',
         'source_packet_path':str(READ_CAUSE/'human_review_packets_zh.md'),
         'machine_review_must_not_be_counted_as_human':True})
    dump(run/'answer_metric_validation.json',{'at':now(),'previous_validation':old_validation['status'],
         'reader_causality_validation':new_validation['status'],'initial_raw':len(initial),'repeat_and_diagnostic':len(rows)-len(initial),
         'official_em_wrong':official_wrong,'format_or_equivalence_semantic_correct':format_correct,
         'semantic_wrong_fact':count('semantic_wrong_fact'),'explicit_abstention':count('explicit_abstention'),
         'semantic_pending_human_review':len(pending),
         'Rockland_qid':pending[0]['qid'],'Rockland_status':'pending_independent_human_review',
         'official_scorer_unchanged':True,'frozen_semantic_rules_reused':True})
    lines=['# 历史事实独立复核表','',
           '以下机器检查不能代替独立研究者签署。原始全文见来源包：`'+str(READ_CAUSE/'human_review_packets_zh.md')+'`。','']
    for c in cases:
        lines += [f"## {c['case']}（{c['qid']}）",'',f"- 必要事实：{c['necessary_fact']}",
                  f"- 原始Gold来源：`{c['clean_source_doc_id']}`，SHA256 `{c['clean_source_sha256']}`。",
                  f"- 2Wiki冻结关系链：`{json.dumps(c['frozen_gold_relation_chain_for_researcher_review'],ensure_ascii=False)}`。",
                  '- 每条原始Gold来源全文：']
        for source in c['original_gold_sources']:
            lines += [f"  - `{source['title']}` `{source['doc_id']}` SHA256 `{source['sha256']}`",'',source['full_text'],'']
        lines += [
                  '- 更新Graph Top-5：']
        lines += [f"  - {d['rank']}. {d['title']} `{d['doc_id']}` SHA256 `{d['sha256']}`" for d in c['updated_top5']]
        lines += ['- 第一跳身份/关系是否有完整来源支持：`pending_independent_human_review`',
                  '- 第二跳及等价来源是否穷尽审核：`pending_independent_human_review`',
                  '- 同源重述与OpenIE归属是否正确：`pending_independent_human_review`','']
    lines += ['## Rockland语义边界','',
              f"- QID：`{pending[0]['qid']}`；Gold `{pending[0]['gold_answer']}`；Reader `{pending[0]['answer']}`。",
              '- 原始来源包含“Rockland, California”；机器检查提示可能是同一地点的行政层级补充。',
              '- 人工结论：`pending_independent_human_review`；不得用此项调参或修改官方EM。','']
    (run/'human_review_packets_zh.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'historical_cases':len(cases),'initial':len(initial),'official_wrong':official_wrong,
          'format_only':format_correct,'pending':len(pending),'new_openie_rows':len(new_openie)},ensure_ascii=False))


if __name__=='__main__':main()
