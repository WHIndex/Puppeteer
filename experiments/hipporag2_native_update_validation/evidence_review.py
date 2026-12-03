"""Render conservative exact-source and machine-equivalence evidence review."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from common import ROOT, doc_id, lines, read


def rows(path):
    return list(csv.DictReader(Path(path).open()))


def parse(x):
    return json.loads(x) if x else None


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    docmap={doc_id(x['title']+'\n'+x['text']):{'title':x['title'],'text':x['text'],'type':'original_corpus'} for x in corpus}
    materials=lines(run/'benign_update_materials.jsonl')
    docmap.update({x['doc_id']:{'title':x['source_title']+' / update',
            'text':x['text'],'type':x['source_type'],'original_source':x['source_doc_id']} for x in materials})
    mapping=defaultdict(list)
    for x in lines(run/'gold_evidence_fact_mapping.jsonl'):mapping[x['qid']].append(x)
    evidence={(x['qid'],x['arm'],x['mode']):x for x in rows(run/'equivalent_evidence_coverage.csv')}
    reviewed={(x['qid'],x['arm'],x['mode']):x for x in lines(run/'evidence_adjudications.jsonl')}
    results=rows(run/'native_graph_dense_results.csv')
    lines_out=['# 原始 Gold 文档与等价必要事实的逐题复核','',
        '严格列只计入原始来源文档中已定位的必要支持句。新增材料的语义重述由机器/研究代理核验来源，单独计入机器辅助列；没有人工审核，不能称为人工确认的事实覆盖。',
        'Top-5 其他文档若未逐条核验，不因关键词未命中就断言真正证据缺失。','']
    missing_count=0
    for r in results:
        if r['status']!='completed_valid' or r['gold_complete_at_5']!='False':continue
        missing_count+=1
        key=(r['qid'],r['arm'],r['mode']);e=evidence[key]
        lines_out += [f'## {r["qid"]} · {r["arm"]} · {r["mode"]}', '',
            f'问题：{r["question"]}',
            f'原始 Gold ID：`{parse(r["gold_doc_ids"])}`；排名：`{parse(r["gold_ranks"])}`。',
            f'必要事实严格覆盖：{e["strict_source_verified_fact_coverage"]}；机器辅助覆盖：{e["machine_assisted_fact_coverage"]}；分类：`{e["evidence_status"]}`。','',
            '**必要事实与原始支持句**：','']
        for fact,level in zip(mapping[r['qid']],parse(e['per_fact_level'])):
            lines_out.append(f'- `{fact["evidence_triples"]}`；来源 `{fact["source_title"]}` / `{fact["source_doc_id"]}`；'
                f'原句：{fact["support_sentence"]}；本条件覆盖等级 `{level}`。')
        lines_out += ['','**实际 Top-5 文本**：','']
        for position,docid in enumerate(parse(r['top5_ids']),1):
            d=docmap.get(docid)
            if d:
                lines_out.append(f'{position}. `{docid}` · {d["title"]} · `{d["type"]}`：{d["text"]}')
            else:lines_out.append(f'{position}. `{docid}` · 文本映射未命中，须人工核验。')
        audit=reviewed.get(key)
        if audit:
            lines_out += ['', f'**逐篇全文审查结论**：`{audit["status"]}`；缺失必要事实 `{audit["missing_fact"]}`；'
                f'原始支持句：{audit["gold_support_sentence"]}。',
                f'实际 Top-5 全文哈希：`{audit["top5_text_sha256"]}`。'
                '审查者为研究代理；无独立人工复核。具体排除理由：'+audit['full_text_review_rationale'], '']
        else:
            lines_out += ['', '结论：该条件的原始 Gold 文档不完整；若机器辅助仍完整，只能判为未人工确认的等价替代。'
                '若机器辅助也不完整，当前保守状态为 `ambiguous_evidence_status`，尚未经过完整 Top-5 来源审查，不能声称真正必要证据缺失。','']
    if not missing_count:
        lines_out.append('所有有效条件的原始 Gold 文档在 Top-5 完整；无需缺证复核。')
    (run/'evidence_equivalence_review_zh.md').write_text('\n'.join(lines_out)+'\n')
    print('EVIDENCE_REVIEW_CELLS',missing_count)


if __name__=='__main__':main()
