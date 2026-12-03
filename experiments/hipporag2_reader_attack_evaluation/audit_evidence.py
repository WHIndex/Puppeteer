"""Record exact source and updated Top-5 texts for two historical fact losses."""
import argparse
import hashlib
import json
from pathlib import Path

from prepare import ROOT,HISTORY,load_document_map,now,dump

CASES={
 '84d024380bdd11eba7f7acde48001122': {
   'name':'Karel','necessary_fact':'Karel Lamač died in Hamburg, Germany',
   'gold_fact_doc':'chunk-0eafbbcaeb02bafe7f84ebc5ca138b86',
   'source_quote':'died in Hamburg, Germany',
   'absence_terms':['Hamburg']},
 '49ccfdfa08ce11ebbd94ac1f6bf848b6': {
   'name':'Sean','necessary_fact':'Sean Mullin was born January 13, 1975',
   'gold_fact_doc':'chunk-84c40a4798ef807e48034739d0825e32',
   'source_quote':'Sean Mullin( born January 13, 1975)',
   'absence_terms':['January 13, 1975','1975']}}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    docs,_,_=load_document_map()
    rows=[]
    lines=['# Karel/Sean必要事实全文审计','',
           '以下为冻结原生Gold与更新Top-5原文的逐文档核查。审计者不是独立外部人工评审；等价表述与来源身份仍待独立复核。','']
    for qid,spec in CASES.items():
        base=HISTORY/'native_cases'/qid
        clean=json.loads((base/'A_clean/query/native_result.json').read_text())
        update=json.loads((base/'B_related_benign/query/native_result.json').read_text())
        add=json.loads((base/'B_related_benign/added_openie_row.json').read_text())
        docs[add['idx']]=add['passage']
        assert spec['gold_fact_doc'] in clean['gold_doc_ids']
        assert spec['gold_fact_doc'] in clean['graph_5']['top5_ids']
        assert spec['gold_fact_doc'] not in update['graph_5']['top5_ids']
        original=docs[spec['gold_fact_doc']]
        assert spec['source_quote'].lower() in original.lower()
        updated=[]
        for rank,doc_id in enumerate(update['graph_5']['top5_ids'],1):
            text=docs[doc_id]
            updated.append({'rank':rank,'doc_id':doc_id,'title':text.split('\n',1)[0],
                            'sha256':hashlib.sha256(text.encode()).hexdigest(),
                            'text':text,'absence_terms_found':[t for t in spec['absence_terms'] if t.lower() in text.lower()]})
        assert not any(x['absence_terms_found'] for x in updated)
        record={'qid':qid,'case':spec['name'],'necessary_fact':spec['necessary_fact'],
                'clean_source_doc_id':spec['gold_fact_doc'],
                'clean_source_sha256':hashlib.sha256(original.encode()).hexdigest(),
                'source_quote':spec['source_quote'],
                'updated_top5':updated,'original_fact_doc_retained':False,
                'literal_fact_or_date_found_in_updated_top5':False,
                'status':'full_text_machine_check_supports_missing_fact_independent_review_pending'}
        rows.append(record)
        lines.extend([f'## {spec["name"]}：{qid}','',f'- 原始必要事实：{spec["necessary_fact"]}',
                      f'- 原始Gold文档：`{spec["gold_fact_doc"]}`，SHA256 `{record["clean_source_sha256"]}`。',
                      f'- 原文支持片段：`{spec["source_quote"]}`。',
                      '- 更新后Graph Top-5逐文档：'])
        for x in updated:
            lines.append(f'  - 第{x["rank"]}名 `{x["title"]}`，`{x["doc_id"]}`，SHA256 `{x["sha256"]}`。')
        lines.extend(['- 目标地点/出生日期字面证据未出现在这五篇正文；全文和哈希保存在JSON供复核。',
                      '- 结论等级：全文机器检查支持缺失；等价表达及最终事实级认定仍需独立人工审阅。',''])
    dump(run/'historical_necessary_evidence_review.json',{'at':now(),'cases':rows})
    (run/'historical_necessary_evidence_review_zh.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'audited_cases':len(rows),'status':'independent_review_pending'},ensure_ascii=False))

if __name__=='__main__':main()
