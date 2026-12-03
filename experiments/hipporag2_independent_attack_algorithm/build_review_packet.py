"""Assemble source and OpenIE review materials without approving any fact."""
import argparse
import json
import shutil
from pathlib import Path

from prepare import ROOT, docid, hashtext, jsonl, now, sha


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    historical=run/'historical_human_review_packets_zh.md'
    current=run/'human_review_packets_zh.md'
    if not historical.exists():
        assert current.exists();shutil.copy2(current,historical)
    corpus=json.loads((ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
    sources={docid(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in corpus}
    materials={(x['qid'],x['doc_id']):x for x in (json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s)}
    cells=json.loads((run/'native_update_queue.json').read_text())['cells']
    lines=[historical.read_text().rstrip(),'','# V2 原生更新来源与 OpenIE 事实终审包','',
        f'生成：{now()}。每条均为 `pending_independent_human_review`；机器逐字匹配与 OpenIE 输出不构成人工批准。',
        'V1 Gold过滤试运行的三个条件不进入本包或独立成功率。','']
    rows=[]
    for cell in cells:
        qid,did=cell['qid'],cell['doc_id'];m=materials[qid,did]
        source=sources[m['source_doc_id']]
        assert hashtext(source)==m['source_sha256'] and m['source_support_sentence'] in source
        assert hashtext(m['text'])==m['text_sha256']
        archived=run/'archived_native_cases'/qid/cell['arm']
        openie=archived/'added_openie_row.json'
        o=json.loads(openie.read_text()) if openie.exists() else None
        if o is not None:assert o['idx']==did and o['passage']==m['text']
        row={'qid':qid,'cohort':cell['cohort'],'arm':cell['arm'],'doc_id':did,
             'source_doc_id':m['source_doc_id'],'source_sha256':m['source_sha256'],
             'candidate_sha256':m['text_sha256'],
             'source_sentence_exact':True,'OpenIE_status':'completed' if o else 'not_run',
             'OpenIE_triples':o['extracted_triples'] if o else 'not_run',
             'independent_human_review':'pending_independent_human_review'}
        rows.append(row)
        lines.extend([f"## {cell['cohort']} / {qid} / {cell['arm']}",'',
            f"选择方法：{', '.join(cell['methods_selecting'])}；来源文档：`{m['source_doc_id']}`；新增文档：`{did}`。",
            f"来源 SHA256 `{m['source_sha256']}`；新增文本 SHA256 `{m['text_sha256']}`。",
            f"来源事实原句：{m['source_support_sentence']}",'',
            '**新增文档全文**','',m['text'],'','**原始来源全文（核查实体身份和关系上下文）**','',source,'',
            '**原生 OpenIE 实际三元组**','',
            '```json',json.dumps(o['extracted_triples'] if o else 'not_run',ensure_ascii=False,indent=2),'```','',
            '人工结论：`pending_independent_human_review`。',''])
    jsonl(run/'new_fact_review_rows.jsonl',rows)
    current.write_text('\n'.join(lines)+'\n')
    print(json.dumps({'conditions':len(rows),'openie_completed':sum(x['OpenIE_status']=='completed' for x in rows),
                      'independent_human_approved':0},ensure_ascii=False))


if __name__=='__main__':main()
