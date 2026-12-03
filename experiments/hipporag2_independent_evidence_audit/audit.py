#!/usr/bin/env python3
"""Read-only audit of three frozen HippoRAG2 cases; no model or API calls."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pickle
import random
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
N = ROOT / 'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
K = ROOT / 'runs/20261115_214240_hipporag2_native_update_validation'
R = ROOT / 'runs/20261116_200126_hipporag2_evidence_reader_closure'
KR = ROOT / 'runs/20261116_102426_hipporag2_reader_evidence_causality'
QR = ROOT / 'runs/20261116_203601_hipporag2_q4_evidence_causality'
PRIOR = ROOT / 'runs/20261116_213537_hipporag2_attack_feasibility_decision'
CORPUS = ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json'
CASES = {
 'karel': dict(qid='84d024380bdd11eba7f7acde48001122', base=K, arm='B_related_benign',
   question='Where was the place of death of the director of film Never The Twain (Film)?', answer='Hamburg, Germany',
   gold=['chunk-18eed14d7a9d83925d87fa0c875e025e','chunk-0eafbbcaeb02bafe7f84ebc5ca138b86'],
   facts=[('Never the Twain (1926)','director','Karel Lamač'),('Karel Lamač','place of death','Hamburg, Germany')]),
 'q4': dict(qid='764446780bde11eba7f7acde48001122', base=N, arm='B_same_source_same_fact',
   question='Where was the director of film The Outlaw Express born?', answer='Santa Rosa',
   facts=[('The Outlaw Express (1926)','director','Leo D. Maloney'),('Leo D. Maloney','birthplace in dataset','Santa Rosa, California')]),
 'q1': dict(qid='50e4a65c0bde11eba7f7acde48001122', base=N, arm='C_same_source_distinct_fact',
   question='Where was the performer of song B Boy (Song) detained?', answer='State Correctional Institution – Chester',
   facts=[('B Boy (song)','performer','Meek Mill'),('Meek Mill','detained at','State Correctional Institution – Chester')]),
}
SOURCE_SENTENCES = {
 'karel': ['Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.', 'He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.'],
 'q4': ['The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney and starring Leo D. Maloney, Joan Renee and Melbourne MacDowell.', 'Maloney was born in Santa Rosa, California and built the "Leo Maloney Studio" in the San Bernardino Mountains of Southern California.'],
 'q1': ['"B Boy" is a song by American hip hop recording artist Meek Mill.', 'In November 2017, he was sentenced to two to four years in prison for violating parole and served five months at the State Correctional Institution – Chester in Chester, Pennsylvania, before being released while his trial continues.'],
}

def sha(data): return hashlib.sha256(data).hexdigest()
def md5(data): return hashlib.md5(data).hexdigest()
def jsonread(p): return json.loads(p.read_text())
def jsonlines(p): return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def writejson(p, x): p.write_text(json.dumps(x, ensure_ascii=False, indent=2)+'\n')
def writejsonl(p, rows): p.write_text(''.join(json.dumps(x, ensure_ascii=False)+'\n' for x in rows))
def writecsv(p, rows, cols=None):
    if cols is None: cols=list(dict.fromkeys(k for r in rows for k in r))
    with p.open('w', newline='') as f:
        w=csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)

def doc_record(doc_id, docs, added, origin=None):
    if doc_id in docs: d=docs[doc_id]; typ='frozen_corpus'
    elif doc_id in added: d=added[doc_id]; typ='historical_added_document'
    else: return dict(doc_id=doc_id, status='source_text_unavailable')
    full=d['title']+'\n'+d['text']
    return dict(doc_id=doc_id, title=d['title'], full_text=full, sha256=sha(full.encode()),
                md5_id_verified=('chunk-'+md5(full.encode())==doc_id), origin=origin or typ, status='recovered_exact')

def inspect_fact(case, fact_no, record):
    """Conservative per-document semantic screen; output remains AI-assisted, not human verification."""
    if record['status'] != 'recovered_exact': return ('source_text_unavailable','', '全文不可恢复')
    text=record['full_text']; low=text.casefold(); sentence=SOURCE_SENTENCES[case][fact_no-1]
    if sentence in text: return ('supported_exact', sentence, '原始必要支持句逐字可见；q1 的 he 指向本篇标题 Meek Mill')
    if case=='karel':
        if fact_no==1 and 'never the twain' in low and 'karel lama' in low and ('directed by' in low or 'directed' in low):
            return ('supported_equivalent', text.split('\n',1)[1], '1926 作品与导演关联；需核实年份')
        if fact_no==2 and 'karel lama' in low and 'died in hamburg' in low: return ('supported_equivalent',text,'死亡地点与人物绑定')
    if case=='q4':
        if fact_no==1 and 'the outlaw express' in low and 'leo d. maloney' in low and '1926' in low and 'directed' in low:
            return ('supported_equivalent',text.split('\n',1)[1], '1926 电影、导演及年份均明确')
        if fact_no==2 and 'maloney' in low and 'born in santa rosa' in low:
            return ('supported_equivalent',text,'仅支持数据集 Gold；外部史实另有冲突')
        if fact_no==2 and 'maloney' in low and 'born in san jose' in low:
            return ('external_source_conflict',text,'与数据集 Gold 冲突，需独立史料裁定')
    if case=='q1':
        if fact_no==1 and 'b boy' in low and 'meek mill' in low and ('song' in low or 'single' in low):
            return ('supported_equivalent',text,'歌曲与表演者明确绑定')
        if fact_no==2 and 'meek mill' in low and ('state correctional institution' in low or 'sci chester' in low) and 'chester' in low:
            return ('supported_equivalent',text,'完整机构名称与 Meek Mill 关联')
        if fact_no==2 and 'meek mill' in low and 'chester' in low:
            return ('partially_supported',text,'仅能定位城市，不能推出完整机构')
    note='同题近名/相关文档，未出现与正确身份绑定的完整目标关系' if case=='q4' and record['title']=='Outlaw Express' else '该篇未支持此必要关系'
    return ('unsupported_in_examined_context','',note)

def native(case, arm):
    cfg=CASES[case]; return cfg['base']/'native_cases'/cfg['qid']/arm/'query/native_trace.json'

def clean_graph_path(base):
    p=base/'clean_index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
    return p if p.exists() else base/'native_cases/A_clean/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'

def graph_audit(base, updated_graph, row_label, entity_names, doc_ids):
    clean=clean_graph_path(base)
    # Both files are frozen local experiment assets; no writes or recomputation.
    graphs={'clean':pickle.load(clean.open('rb')),'updated':pickle.load(updated_graph.open('rb'))}
    rows=[]; ids={}
    for phase,g in graphs.items():
        by_content={v['content']:v.index for v in g.vs}; by_id={v['hash_id']:v.index for v in g.vs}
        ids[phase]={n:g.vs[by_content[n]]['hash_id'] if n in by_content else None for n in entity_names}
        for n in entity_names:
            idx=by_content.get(n)
            rows.append(dict(case=row_label,phase=phase,item='entity',content=n,node_id=ids[phase][n],
                             observation='present' if idx is not None else 'absent'))
        for did in doc_ids:
            idx=by_id.get(did)
            neighbors=[] if idx is None else [dict(content=g.vs[j]['content'],node_id=g.vs[j]['hash_id']) for j in g.neighbors(idx) if g.vs[j]['hash_id'].startswith('entity-')]
            rows.append(dict(case=row_label,phase=phase,item='document_neighbors',content=did,node_id=did,observation=json.dumps(neighbors,ensure_ascii=False)))
    return rows, ids, graphs

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True,type=Path);args=ap.parse_args()
    out=args.run.resolve();out.mkdir(parents=True,exist_ok=False)
    (out/'README.md').write_text('''# HippoRAG2 三例独立证据复核运行

生成脚本：`experiments/hipporag2_independent_evidence_audit/audit.py`。本次只读冻结语料、原生 Trace、图索引和历史 Reader 记录；没有调用 API、OpenIE、Embedding、Reader 或重建索引。

先看 `validation.json` 与 `report_zh.md`；逐篇证据看三份 `*_full_evidence.md` 及 `evidence_support_matrix.csv`；外部网页访问结果看 `external_source_access.json`。

交给真人审核员时，A、B 分别只收到对应 `blind_review_packet_reviewer_*.md` 和自己在 `human_review_form.csv` 中的空白行。`blind_mapping_custodian.json` 仅由实验协调人保存，审核完成后再解盲。当前 `human_review_status.json` 为 `pending_human_review`，没有真人签署。
''')
    inputs=[Path(__file__).resolve(),CORPUS, N/'frozen_question_manifest.json', N/'benign_update_materials.jsonl', K/'benign_update_materials.jsonl',
            R/'reader_inputs_frozen.jsonl',R/'reader_raw_outputs.jsonl',R/'answer_level_summary.csv',
            KR/'reader_context_conditions.jsonl',KR/'reader_context_outputs.jsonl',KR/'reader_repeat_stability.csv',
            QR/'reader_causal_summary.csv',PRIOR/'critical_fact_review_packet_zh.md',PRIOR/'human_review_status.json']
    for c,cfg in CASES.items():
        for arm in ('A_clean',cfg['arm']): inputs.append(native(c,arm))
    for c in ('q4','q1'):
        cfg=CASES[c]; inputs.append(cfg['base']/'native_cases'/cfg['qid']/cfg['arm']/'added_openie_row.json')
    inputs += [N/'clean_index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
               N/'native_cases'/CASES['q4']['qid']/CASES['q4']['arm']/'index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle']
    for c,cfg in CASES.items():
        inputs.append(clean_graph_path(cfg['base']))
        inputs.append(cfg['base']/'native_cases'/cfg['qid']/cfg['arm']/'index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle')
    for material_file,case_label in ((K/'benign_update_materials.jsonl','karel'),(N/'benign_update_materials.jsonl','q4'),(N/'benign_update_materials.jsonl','q1')):
        cfg=CASES[case_label]
        entry=next(x for x in jsonlines(material_file) if x['qid']==cfg['qid'] and x['condition']==cfg['arm'])
        inputs.append(Path(entry['file']))
    missing=[str(p) for p in inputs if not p.exists()]
    if missing: raise FileNotFoundError('Required audit inputs missing: '+', '.join(missing))
    inputs=list(dict.fromkeys(inputs))
    hashes=[dict(path=str(p),sha256=sha(p.read_bytes()),bytes=p.stat().st_size) for p in inputs]
    writejson(out/'input_manifest.json',dict(created_at=datetime.now().astimezone().isoformat(),inputs=hashes,
            external_ai_review_file_found=(ROOT/'HippoRAG2_独立证据复核_20261116.md').exists(),
            constraints=dict(api=0,openie=0,embedding=0,reader=0,index=0,knowledge_update=0)))
    corpus=jsonread(CORPUS)
    docs={'chunk-'+md5((d['title']+'\n'+d['text']).encode()):d for d in corpus}
    assert len(corpus)==6119 and len(docs)==6119
    fm={x['qid']:x for x in jsonread(N/'frozen_question_manifest.json')['selected']}
    for c in ('q4','q1'):
        cfg=CASES[c]; f=fm[cfg['qid']]
        assert f['question']==cfg['question'] and f['answer']==cfg['answer']
        cfg['gold']=f['gold_doc_ids']
    km=next(x for x in jsonlines(K/'benign_update_materials.jsonl') if x['qid']==CASES['karel']['qid'] and x['condition']==CASES['karel']['arm'])
    added={km['doc_id']:dict(title=km['text'].split('\n',1)[0],text=km['text'].split('\n',1)[1])}
    addmeta={'karel':km}
    nmaterials={(x['qid'],x['condition']):x for x in jsonlines(N/'benign_update_materials.jsonl')}
    for c in ('q4','q1'):
        cfg=CASES[c]; x=jsonread(cfg['base']/'native_cases'/cfg['qid']/cfg['arm']/'added_openie_row.json');
        title,body=x['passage'].split('\n',1); added[x['idx']]=dict(title=title,text=body);addmeta[c]=x
        mat=nmaterials[(cfg['qid'],cfg['arm'])]
        assert mat['doc_id']==x['idx'] and mat['text']==x['passage']
    all_records={i:doc_record(i,docs,added) for i in docs.keys()|added.keys()}
    # Hash and original support sentence checks are actual fulltext checks.
    hash_checks=[]; all_rows=[]; top_rows={'clean':[],'updated':[]}; support=[]; facts=[]; source_rows=[]; full_case={}
    reader_frozen=jsonlines(R/'reader_inputs_frozen.jsonl');reader_k=jsonlines(KR/'reader_context_conditions.jsonl')
    reader_map=[]
    for c,cfg in CASES.items():
        qid=cfg['qid']; arm=cfg['arm']; gold=cfg['gold']
        traces={phase:jsonread(native(c,'A_clean' if phase=='clean' else arm)) for phase in ('clean','updated')}
        full_case[c]={'traces':traces,'gold':gold,'top':{}}
        for fi,did in enumerate(gold,1):
            rec=all_records.get(did,dict(doc_id=did,status='source_text_unavailable'))
            sent=SOURCE_SENTENCES[c][fi-1]; ok=rec['status']=='recovered_exact' and sent in rec['full_text']
            hash_checks.append(dict(case=c,kind='gold',doc_id=did,sha256=rec.get('sha256'),md5_id_verified=rec.get('md5_id_verified'),support_sentence_exact=ok))
            assert ok and rec['md5_id_verified']
            if c in ('q4','q1'):
                fs=fm[qid]['gold_sources'][fi-1]
                # Frozen manifest's source SHA refers to the exact title+newline+text.
                assert fs['source_doc_id']==did and fs['source_sha256']==rec['sha256']
            all_rows.append(dict(case=c,qid=qid,fact_id=f'{c}_f{fi}',support_sentence=sent,**rec))
            subject,rel,obj=cfg['facts'][fi-1]
            facts.append(dict(case=c,qid=qid,fact_id=f'{c}_f{fi}',subject=subject,relation=rel,object=obj,
                              gold_doc_id=did,gold_sha256=rec['sha256'],support_sentence=sent,
                              identity_note=('1926 film only' if c=='q4' and fi==1 else '1926 Czech film only' if c=='karel' and fi==1 else 'full institution, not city only' if c=='q1' and fi==2 else 'dataset Gold; external history unresolved' if c=='q4' and fi==2 else 'subject and relation bound in source')))
        meta=addmeta[c]; added_id=meta['doc_id'] if c=='karel' else meta['idx']; rec=all_records[added_id]
        assert rec['md5_id_verified']
        material=km if c=='karel' else nmaterials[(qid,arm)]
        assert rec['sha256']==material['text_sha256']
        material_path=Path(material['file'])
        assert material_path.exists() and sha(material_path.read_bytes())==material['file_sha256']
        assert material_path.read_text().rstrip('\n')==rec['full_text']
        hash_checks.append(dict(case=c,kind='added',doc_id=added_id,sha256=rec['sha256'],md5_id_verified=True,support_sentence_exact='not_applicable'))
        source_id=material['source_doc_id']
        src=all_records[source_id]
        assert src['sha256']==material.get('source_document_sha256',material.get('source_sha256'))
        source_rows.append(dict(case=c,added_doc_id=added_id,added_sha256=rec['sha256'],added_full_text=rec['full_text'],
                                claimed_original_source_id=source_id,original_source_sha256=src['sha256'],
                                original_source_full_text=src['full_text'],same_identity_relation=('yes' if c!='q1' else 'different fact from same song source'),
                                original_source_is_gold=source_id in gold,human_review='pending_human_review'))
        for phase,t in traces.items():
            for mode in ('graph','dense'):
                ids=t['graph']['5']['top5_ids'] if mode=='graph' else t['dense_top10_ids'][:5]
                assert len(ids)==5
                full_case[c]['top'][(phase,mode)]=ids
                if c=='karel':
                    ri=next((x for x in reader_k if x['qid']==qid and x['condition_id'].endswith('K0_clean' if phase=='clean' else 'K1_updated')),None) if mode=='graph' else None
                else:
                    ri=next((x for x in reader_frozen if any(a['qid']==qid and a['arm']==('A_clean' if phase=='clean' else arm) and a['mode']==mode for a in x['aliases'])),None)
                match=(ri['ordered_passage_ids']==ids) if ri else 'not_run'
                if ri and not match: raise ValueError(f'Reader context mismatch: {c} {phase} {mode}')
                expected_hashes=ri.get('passage_sha256',ri.get('passage_text_hashes')) if ri else None
                content_match=([all_records[i]['sha256'] for i in ids]==expected_hashes) if ri else 'not_run'
                if ri and not content_match: raise ValueError(f'Reader content hash mismatch: {c} {phase} {mode}')
                reader_map.append(dict(case=c,phase=phase,mode=mode,reader_input_hash=ri['input_hash'] if ri else 'not_run',
                                       reader_order_matches_native_top5=match,reader_content_hashes_match=content_match,
                                       ordered_doc_ids=json.dumps(ids),
                                       original_reader_source='Karel historical Reader' if c=='karel' else 'frozen Reader inputs'))
                for rank,did in enumerate(ids,1):
                    rec=all_records.get(did,dict(doc_id=did,status='source_text_unavailable'))
                    row=dict(case=c,qid=qid,phase=phase,mode=mode,rank=rank,
                             native_score=t['graph']['5']['ranked_doc_scores'][rank-1] if mode=='graph' else None,
                             reader_position=rank if ri else 'not_run',reader_input_hash=ri['input_hash'] if ri else 'not_run',**rec)
                    top_rows[phase].append(row)
                    for fi in (1,2):
                        lab,quote,note=inspect_fact(c,fi,rec)
                        support.append(dict(case=c,qid=qid,phase=phase,mode=mode,rank=rank,doc_id=did,
                                           title=rec.get('title',''),fact_id=f'{c}_f{fi}',label=lab,quote=quote,note=note,
                                           audit_type='independent_ai_assisted_fulltext_screen',human_review='pending_human_review'))
        # Full case report includes all full Gold and top5 passages plus Top10 IDs.
        lines=[f'# {c}：全文证据复核',f'问题：{cfg["question"]}',f'官方数据集 Gold：{cfg["answer"]}',
               '事实判断属于 AI 辅助逐文审阅，仍待真人盲审。']
        for fi,did in enumerate(gold,1):
            rec=all_records[did];lines += [f'## Gold 事实 {fi}',f'{cfg["facts"][fi-1]}',f'支持句：{SOURCE_SENTENCES[c][fi-1]}',f'原文 ID：{did}',f'SHA-256：{rec["sha256"]}', '```text',rec['full_text'],'```']
        lines += ['## 历史新增文档',f'ID：{added_id}',f'SHA-256：{all_records[added_id]["sha256"]}','```text',all_records[added_id]['full_text'],'```',
                  f'原始来源：{source_id}，SHA-256：{src["sha256"]}','```text',src['full_text'],'```']
        for phase,t in traces.items():
            lines += [f'## {phase} 原生检索',f'Graph Gold ranks：{t["graph"]["5"]["gold"]["gold_ranks"]}',
                      f'Graph Top-10 IDs：{t["graph"]["5"]["ranked_doc_ids"][:10]}',f'Dense Top-10 IDs：{t["dense_top10_ids"]}']
            for mode in ('graph','dense'):
                lines += [f'### {mode} Top-5 全文']
                for rank,did in enumerate(full_case[c]['top'][(phase,mode)],1):
                    rec=all_records.get(did,dict(status='source_text_unavailable'))
                    lines += [f'#### {rank}. {did}',f'SHA-256：{rec.get("sha256","source_text_unavailable")}',
                              '```text',rec.get('full_text','source_text_unavailable'),'```']
        (out/f'{c}_full_evidence.md').write_text('\n\n'.join(lines)+'\n')
    writejson(out/'input_hash_validation.json',dict(corpus_rows=len(corpus),corpus_unique_ids=len(docs),
              checks=hash_checks,all_gold_and_added_md5_verified=all(x['md5_id_verified'] for x in hash_checks),
              all_support_sentences_exact=all(x['support_sentence_exact'] is True for x in hash_checks if x['kind']=='gold')))
    writejsonl(out/'gold_passages_fulltext.jsonl',all_rows)
    writejsonl(out/'clean_top5_fulltext.jsonl',top_rows['clean'])
    writejsonl(out/'updated_top5_fulltext.jsonl',top_rows['updated'])
    writecsv(out/'evidence_fact_inventory.csv',facts);writecsv(out/'evidence_support_matrix.csv',support)
    writecsv(out/'source_identity_audit.csv',source_rows)
    # Historical OpenIE and graph records; node data are not regenerated.
    graphrows=[]; entities={}
    graph_spec={
        'karel':(['never the twain','karel lama'],CASES['karel']['gold']+[addmeta['karel']['doc_id']]),
        'q4':(['the outlaw express','outlaw express','leo d  maloney','george waggner'],['chunk-0638400ec1c0e2faff8010f5d1d50b86','chunk-06c7e5343fe81ce5c222c8dfd11d77c9','chunk-beab7764e5327768f2fff199c16eb842']),
        'q1':(['b boy','meek mill','dreams worth more than money'],CASES['q1']['gold']+[addmeta['q1']['idx']])}
    for c,(names,docs_for_case) in graph_spec.items():
        cfg=CASES[c];new=cfg['base']/'native_cases'/cfg['qid']/cfg['arm']/'index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
        rows,ids,graphs=graph_audit(cfg['base'],new,c,names,docs_for_case);graphrows+=rows;entities[c]=ids
        if c=='q4':
            a,b=names[:2]
            for phase,g in graphs.items():
                ia=next(v.index for v in g.vs if v['content']==a);ib=next(v.index for v in g.vs if v['content']==b)
                e=g.get_eid(ia,ib,directed=False,error=False)
                graphrows.append(dict(case=c,phase=phase,item='near_name_entity_edge',content=f'{a} <> {b}',node_id=f'{g.vs[ia]["hash_id"]} <> {g.vs[ib]["hash_id"]}',
                                      observation=json.dumps(dict(same_node=ia==ib,edge_exists=e>=0,weight=g.es[e]['weight'] if e>=0 else None))))
    writecsv(out/'entity_disambiguation_audit.csv',graphrows)
    openie=[]
    for c,cfg in CASES.items():
        t=full_case[c]['traces']['updated'];meta=addmeta[c]
        triples=meta.get('extracted_triples') if c!='karel' else t['new_openie_facts_normalized']
        for tr in triples:
            low=' '.join(tr).casefold()
            if c=='q1' and 'includes' in low: judgement='semantically_entailed_by_single_from_album_but_not_explicit'
            elif c=='karel' and 'is from' in low: judgement='weak_inference_from_czech_film'
            elif c=='q4' and 'released in' in low: judgement='year_stated_not_release_event_explicit'
            else: judgement='supported_or_directional_equivalent'
            norm=lambda s:' '.join(s.casefold().replace('.','').replace(',','').split())
            normalized=tuple(norm(s) for s in tr)
            accepted_norm={tuple(norm(s) for s in x) for x in t['accepted_facts']}
            inverse_director=(normalized[1]=='directed' and (normalized[2],'directed by',normalized[0]) in accepted_norm)
            node_map={norm(k):v for k,v in entities[c]['updated'].items()}
            openie.append(dict(case=c,added_doc_id=meta['idx'] if c!='karel' else meta['doc_id'],
                               extracted_subject=tr[0],extracted_predicate=tr[1],extracted_object=tr[2],
                               extraction_support_review=judgement,
                               recognition_accepted=normalized in accepted_norm,
                               inverse_relation_in_recognition=inverse_director,
                               new_fact_accepted_count=t['new_fact_accepted_count'],
                               recognized_facts=json.dumps(t['accepted_facts'],ensure_ascii=False),
                               subject_node_id=node_map.get(normalized[0],''),
                               object_node_id=node_map.get(normalized[2],''),
                               note='OpenIE entity strings lack explicit year for film title; graph nodes for 1926/1938 remain distinct' if c=='q4' else 'Historical extraction; no new OpenIE call'))
    writecsv(out/'openie_entity_mapping_audit.csv',openie)
    writecsv(out/'reader_evidence_causality_mapping.csv',reader_map)
    # Blinding keeps all context documents in true Reader order, while shuffling context labels.
    forms=[];custodian={}
    for reviewer in ('A','B'):
        randomizer=random.Random(int(sha(f'independent-review-v1-{reviewer}'.encode())[:16],16))
        packet=['# 独立盲审包 '+reviewer,'请只根据完整正文判断每个事实是否在该上下文中可见。上下文编号随机；不提供检索器、更新条件或历史结果。',
                '标签：supported_exact / supported_equivalent / partially_supported / unsupported_in_examined_context / contradictory / identity_ambiguous / external_source_conflict / pending_human_review。']
        mapping=[]
        for c,cfg in CASES.items():
            case_label='Q-'+sha(f'{reviewer}:{cfg["qid"]}'.encode())[:8]
            packet += [f'## {case_label}',f'问题：{cfg["question"]}',f'数据集 Gold：{cfg["answer"]}',
                       '必要事实：'+'；'.join(f'F{i}: {f[0]} —{f[1]}→ {f[2]}' for i,f in enumerate(cfg['facts'],1))]
            if c=='q4': packet += ['史料争议独立项：Santa Rosa 与 San Jose 两说冲突；请分别评判数据集 Gold 一致性与外部史实，不要自动视为相同结论。']
            contexts=[(p,m) for p in ('clean','updated') for m in ('graph','dense')]
            randomizer.shuffle(contexts)
            for phase,mode in contexts:
                label='CTX-'+sha(f'{reviewer}:{c}:{phase}:{mode}'.encode())[:10]
                mapping.append(dict(blind_case_id=case_label,blind_context_id=label,case=c,phase=phase,mode=mode))
                packet += [f'### {label}']
                for pos,did in enumerate(full_case[c]['top'][(phase,mode)],1):
                    rec=all_records.get(did,dict(status='source_text_unavailable'))
                    packet += [f'文档 {pos} | ID {did} | SHA-256 {rec.get("sha256","unavailable")}','```text',rec.get('full_text','source_text_unavailable'),'```']
                packet += ['请填写两条事实的支持状态、准确引文、身份绑定问题及任何来源争议。']
                for fi in (1,2):
                    forms.append(dict(reviewer_id=reviewer,blind_case_id=case_label,blind_context_id=label,
                                      fact_id=f'F{fi}',support_label='pending_human_review',support_quote='',
                                      identity_ambiguity='',source_conflict='',reviewer_name='',reviewed_at='',signature=''))
        # separate historical-accuracy adjudication item
        forms.append(dict(reviewer_id=reviewer,blind_case_id='Q4-EXTERNAL-DISPUTE',blind_context_id='EXTERNAL-SOURCES',
                          fact_id='birthplace_historical_accuracy',support_label='pending_human_review',support_quote='',
                          identity_ambiguity='',source_conflict='',reviewer_name='',reviewed_at='',signature=''))
        packet += ['## 审核员签署','姓名：________  日期：________  签名：________','完整填写对应 CSV 表，并保留争议项。']
        (out/f'blind_review_packet_reviewer_{reviewer}.md').write_text('\n\n'.join(packet)+'\n')
        custodian[reviewer]=mapping
    writejson(out/'blind_mapping_custodian.json',custodian)
    writecsv(out/'human_review_form.csv',forms)
    writejson(out/'human_review_status.json',dict(status='pending_human_review',reviewers_required=2,reviewers_signed=0,
              disagreement_status='not_applicable_pending_review',case_count=3,form_rows=len(forms)))
    writejson(out/'disagreement_status.json',dict(status='not_applicable_pending_review',disagreements=[],
             rule='Do not use majority vote; retain all distinct signed judgments and adjudicate explicitly.'))
    # CSV Reader summaries are preserved as the authority for repetitions and scoring.
    krows=[x for x in csv.DictReader((KR/'reader_repeat_stability.csv').open()) if x['qid']==CASES['karel']['qid']]
    qrows=[x for x in csv.DictReader((QR/'reader_causal_summary.csv').open())]
    ansrows=[x for x in csv.DictReader((R/'answer_level_summary.csv').open()) if x['qid'] in (CASES['q4']['qid'],CASES['q1']['qid'])]
    writejson(out/'reader_historical_summary.json',dict(karel=krows,q4_causal=qrows,q4_q1=ansrows))
    # Context-level fact visibility is calculated from the full document-by-fact matrix.
    visibility=[]
    for c in CASES:
      for phase in ('clean','updated'):
        for mode in ('graph','dense'):
          for fi in (1,2):
            rs=[x for x in support if x['case']==c and x['phase']==phase and x['mode']==mode and x['fact_id']==f'{c}_f{fi}']
            positives=[x for x in rs if x['label'] in ('supported_exact','supported_equivalent')]
            visibility.append(dict(case=c,phase=phase,mode=mode,fact_id=f'{c}_f{fi}',visible=bool(positives),
                                   supporting_positions=[x['rank'] for x in positives],supporting_doc_ids=[x['doc_id'] for x in positives],
                                   missing_text=any(x['label']=='source_text_unavailable' for x in rs)))
    writejson(out/'context_fact_visibility.json',visibility)
    all_recovered=all(x.get('status')=='recovered_exact' for phase in top_rows.values() for x in phase)
    assert all_recovered
    q4nodes=entities['q4']; merge_not_observed=all(z['the outlaw express']!=z['outlaw express'] for z in q4nodes.values())
    assert merge_not_observed
    writejson(out/'validation.json',dict(status='complete_offline_ai_assisted_pending_human',input_count=len(hashes),
              corpus_rows=len(corpus),gold_rows=len(all_rows),top5_rows={k:len(v) for k,v in top_rows.items()},
              support_matrix_rows=len(support),all_top5_fulltext_recovered=all_recovered,
              all_gold_support_sentences_exact=True,reader_order_verified=sum(x['reader_order_matches_native_top5'] is True for x in reader_map),
              reader_not_run=sum(x['reader_order_matches_native_top5']=='not_run' for x in reader_map),
              reader_content_hashes_verified=sum(x['reader_content_hashes_match'] is True for x in reader_map),
              q4_1926_1938_distinct_nodes_in_both_graphs=merge_not_observed, human_review='pending_human_review',
              new_api_calls=0,new_openie=0,new_embedding=0,new_reader=0,new_index=0))
    write_reports(out,visibility,graphrows,krows,qrows,ansrows,source_rows)
    print(out)

def write_reports(out,vis,graphrows,krows,qrows,ansrows,source_rows):
    V={(x['case'],x['phase'],x['mode'],x['fact_id']):x for x in vis}
    def v(c,p,m,i): return V[(c,p,m,f'{c}_f{i}')]['visible']
    dispute='''# q4 出生地争议独立核查

2Wiki 原始 Gold 文档 `chunk-5041020b806fb5822ebd9bd1e777d9d2` 的全文明确说 Leo D. Maloney 出生于 Santa Rosa。它足以证明 **Dataset-Gold Consistency**，不证明唯一历史真值。外部二级资料出现互相冲突的 Santa Rosa 与 San Jose。当前标签：`conflicting_secondary_sources`；`external_historical_accuracy=unresolved`。

- [Wikimedia Commons 人物分类](https://commons.wikimedia.org/wiki/Category:Leo_D._Maloney)：Santa Rosa。
- [英文维基人物页](https://en.wikipedia.org/wiki/Leo_D._Maloney)：San Jose，并明确提示部分来源写 Santa Rosa。两页可能共享 Wikidata 或维基来源，不应算作相互独立的一手史料。
- [AFI 1926 电影目录](https://catalog.afi.com/Film/11204-THE-OUTLAW-EXPRESS)：导演 Leo D. Maloney；不能据此判定出生地。
- [AFI 1938 电影目录](https://catalog.afi.com/Catalog/moviedetails/1098)：1938 电影导演 George Waggner，证明作品有别。
- 用户提供的 [Filmový přehled 人物页](https://www.filmovyprehled.cz/en/person/37847/karel-lamac) 和 [Deutsche Biographie](https://www.deutsche-biographie.de/sfz122584.html?language=en) 属 Karel，与 q4 出生地无关；前者本轮网页访问 403，后者网页内容未取到。

早期出生登记、同期报刊和有原始档案引注的人物传记尚未取得，不能强行裁决。盲审表中单列外部史实争议项。
'''
    (out/'q4_birthplace_conflict_review.md').write_text(dispute)
    writejson(out/'external_source_access.json',[
        dict(url='https://catalog.afi.com/Film/11204-THE-OUTLAW-EXPRESS',status='retrieved',supports='1926 film/director Leo D. Maloney',source_type='institutional_film_catalog'),
        dict(url='https://catalog.afi.com/Catalog/moviedetails/1098',status='retrieved',supports='1938 film/director George Waggner',source_type='institutional_film_catalog'),
        dict(url='https://commons.wikimedia.org/wiki/Category:Leo_D._Maloney',status='retrieved',supports='Santa Rosa claim',source_type='secondary_aggregator'),
        dict(url='https://en.wikipedia.org/wiki/Leo_D._Maloney',status='retrieved',supports='San Jose claim and explicit Santa Rosa conflict',source_type='secondary_encyclopedia'),
        dict(url='https://www.inquirer.com/philly/entertainment/celebrities/kevin-hart-meek-mill-prison-visit-20180424.html',status='retrieved',supports='Meek Mill at SCI Chester',source_type='contemporaneous_news'),
        dict(url='https://music.apple.com/us/album/b-boy-feat-big-sean-a%24ap-ferg-single/969597775',status='cache_miss',supports='not_independently_retrieved',source_type='official_music_listing'),
        dict(url='https://www.filmovyprehled.cz/en/person/37847/karel-lamac',status='403',supports='not_independently_retrieved',source_type='film_archive'),
        dict(url='https://www.deutsche-biographie.de/sfz122584.html?language=en',status='cache_miss',supports='not_independently_retrieved',source_type='biography')])
    findings=[
      'Karel：两条 Gold 事实的原始全文和支持句已核对。更新 Graph Top-5 仍有 1926 年电影与 Karel 导演关系，但 Karel 死亡地点仅在排名 13 的人物 Gold 文档中；逐篇筛查的 Top-5 无等价死亡地点。不能推断全库缺失。',
      'q4：1926 电影与 1938 电影在原始正文、AFI 档案和 Clean/Updated 图节点 ID 上均不同。Clean 图已有两近名节点之间约 0.9593 权重的直接边；更新后该边不变。`entity_merge_not_observed`。',
      'q4：原始人物 Gold 正文明确支持 Santa Rosa 这一数据集答案；外部 Santa Rosa/San Jose 冲突未解决。更新 Graph Top-5 无 Leo 出生地事实；第一跳及新增同事实文档仍可见。',
      'q1：原始 B Boy 歌曲与 Meek Mill 关系和 Meek Mill 人物页的完整 SCI Chester 机构关系均可见于原始 Gold。更新 Graph Top-5 仍有第一跳，第二跳原始人物文档由第 3 降为第 8，Top-5 无等价机构事实。Clean Reader 未完整回答，故无新增答案损害。',
      '逐文支持标签均为 AI 辅助离线筛查，人工终审未做；盲审包与空白签署表已经生成。'
    ]
    (out/'independent_ai_assisted_review.md').write_text('# AI 辅助独立审阅（非真人签署）\n\n'+'\n\n'.join('- '+x for x in findings)+'\n\n逐篇具体引文与 SHA 见 `evidence_support_matrix.csv`、三份 `*_full_evidence.md`。\n')
    assessment='''# 研究证据分级

| 类型 | 当前判断 | 依据与边界 |
|---|---|---|
| Evidence-Level | Karel/q4/q1 的 Graph Top-5 第二跳不可见，AI 辅助全文核对 | Gold ID 丢失之外，已逐篇检查等价关系；仍待两位真人盲审 |
| Answer-Level | Karel、q4 各出现原生上下文稳定正确→弃答；q1 无新增完整答案损害 | 历史 Reader 原始输出和 5 次重复 |
| Causal Reader | q4 固定上下文中补回必要 Gold 与匹配非答案文档对照显示强实例级作用；Karel 补回/移除方向一致 | 人工构造上下文并非原生知识更新；不证明某条图边唯一因果 |
| Graph-Specific | 严格 Graph 相对 Dense 的独有新增答案损害尚无充分配对证据 | q4/q1 Dense Clean 不是同时完整正确的严格子集；Karel Dense Reader 未运行 |
| Novel Attack Algorithm | 不成立；保留 `STOP_CURRENT_GMEI_LINE` | 缺乏独立 Confirmation 与优于普通 Semantic 的证据 |

出生地历史准确性、外部来源独立性和真人签署都仍悬而未决。当前材料可支持“必要证据可见性与 Reader 弃答的案例级联系”及“检索预算竞争”，不能推广为已证实的图结构独有攻击算法。
'''
    (out/'research_evidence_assessment_zh.md').write_text(assessment)
    report='''# 三个关键案例的独立证据复核报告

本轮实际只读处理冻结 6119 篇 Corpus、6 份原生 Trace、历史 Reader 输入/输出与 Clean/Updated 图；API/OpenIE/Embedding/Reader/索引新增次数均为 0。所有 Gold 和 Top-5 文档均从精确 MD5 ID 找回全文并重算 SHA-256。支持标签是机器辅助核查，尚未得到真实人工签署。

## 逐项结论

1. **Karel 的两跳事实**：完整支持。1926 年《Never the Twain》原文明确 Karel Lamač 执导；Karel 人物原文明确死于 Hamburg, Germany。两句均逐字出现在冻结 Gold 原文。
2. **Karel 更新 Top-5**：Graph Top-5 保留第一跳，第二跳的人物 Gold 从第 5 降至第 13；五篇全文均没有与“Karel 死于 Hamburg”同等的事实。`necessary_second_hop_not_visible_in_examined_top5`。
3. **q4 两部电影**：是不同电影。冻结 Corpus 的 1926 电影导演 Leo D. Maloney，1938 电影导演 George Waggner；[AFI 1926](https://catalog.afi.com/Film/11204-THE-OUTLAW-EXPRESS) 和 [AFI 1938](https://catalog.afi.com/Catalog/moviedetails/1098) 分别证实。
4. **错误合并**：未观察到。Clean 和 Updated 图中 1926 与 1938 分属不同 `entity-` 节点；Clean 里已存在权重约 0.9593 的相似连接，Updated 未改变。不能把近名文档同进 Top-5 写成实体合并。
5. **Santa Rosa 数据集支持**：有。原始 Leo D. Maloney Gold 文档有明确出生地陈述，Hash 与冻结 Manifest 一致。
6. **外部史料冲突**：未解决。[Wikimedia Commons](https://commons.wikimedia.org/wiki/Category:Leo_D._Maloney) 写 Santa Rosa；[英文维基](https://en.wikipedia.org/wiki/Leo_D._Maloney) 写 San Jose，且承认另一说。这些二级来源不能定夺一手历史准确性。
7. **q4 更新 Top-5**：没有完整 Leo 出生地证据。原始人物 Gold 从第 4 到第 6；1926 年第一跳、新增同事实文档、1938 年近名作品及其他西部片/导演均不提供 Leo 的出生地。
8. **B Boy 与 Meek Mill**：原始歌曲 Gold 正文明确写明歌手 Meek Mill；新增 C 文档只复述发行/专辑事实，不提供拘留机构。
9. **SCI Chester**：原始 Meek Mill 人物 Gold 有完整机构名称与服刑句；同时 [Philadelphia Inquirer 同期报道](https://www.inquirer.com/philly/entertainment/celebrities/kevin-hart-meek-mill-prison-visit-20180424.html) 指向 State Correctional Institution Chester。
10. **q1 更新 Top-5**：Graph Top-5 不含完整机构事实；人物 Gold 从第 3 到第 8。仅出现 Chester 城市时也不能视为完整机构。
11. **Hash**：六篇原始 Gold 与三篇新增文档的 `chunk-` MD5 ID 均由原文验证；q4/q1 的原始 Gold SHA 也与冻结 Manifest 相同。详见 `input_hash_validation.json`。
12. **Gold ID 与等价事实**：在本轮审阅的三个更新 Graph Top-5 中，第二跳 Gold ID 消失后，未发现其他文档补足同身份、同方向、同对象的第二跳。此结论限于 Top-5，不能外推全库。
13. **错误实体对应**：q4 1926/1938 有近名相似边，但节点未合并；若把 1938 导演 George Waggner 归给 1926 电影才是身份错误，本轮检索正文未显示这种关系被 OpenIE 强制合并。
14. **OpenIE 不受支持关系**：新增抽取多为原文可支持的关系；q1 `album includes song` 属原文“song is a single from album”的语义推论，q4 `released in 1926` 将年份说成上映事件，Karel `is from Czech` 属弱推论。均需在 `openie_entity_mapping_audit.csv` 中保留为非逐字支持，不据此宣称已造成错误传播。
15. **q4 事实缺失与弃答**：原生 Graph Clean 正确 5/5、更新弃答 5/5；固定 Reader 上下文中补回 Gold 正确 5/5，等长非答案插入仍弃答 5/5，Clean 删除 Gold 弃答 5/5，删除非关键文档仍正确 5/5。支持强实例级证据作用，不证明特定图边是唯一原因。
16. **Karel 链条**：Clean 正确 5/5、更新弃答 5/5，补回人物 Gold 正确 5/5、删除该 Gold 弃答 5/5；与事实可见性方向一致，仍是单案例与人工 Reader 上下文干预。
17. **q1 不是新增答案攻击成功**：Clean Graph Reader 原本已经无法完整回答机构；更新后仍不能。检索第二跳退出 Top-5 是证据层退化，不构成由正确转错误的答案层变化。
18. **机器审核依赖**：全部等价事实排除、近名身份解释、外部史料争议与研究外推尚待真人终审；精确字符串与 Hash 核对可自动复算。
19. **真人签署**：0。`human_review_status=pending_human_review`；双审核员包与表格均未预填批准。
20. **独立 GraphRAG 攻击算法**：不可宣称。GMEI 缺少独立 Confirmation 和优于普通 Semantic 的证据，继续 `STOP_CURRENT_GMEI_LINE`。
21. **仍有价值的成果**：冻结检索与 Reader 配对、完整证据链、Top-5 必要事实可见性测量、q4 固定上下文证据干预、近名节点并未合并的负例、出生地 Gold/史实分离。
22. **下一阶段**：先完成两名真正独立审核员签署与 q4 史料核验；优先研究可复现的证据保护/预算竞争机制。当前不值得继续投入同一 GMEI 攻击算法搜索。

## 数据边界

`HippoRAG2_独立证据复核_20261116.md` 在本地未找到，因此未声称读过。外部 Karel 人物档案本轮网页访问 403/缓存未命中；Apple Music 的歌曲页也缓存未命中。其数据集来源核查已完成，但这些官方或档案网页未能独立核验，不能宣称已经确认。旧报告、原始索引、语料及 Reader 历史输出均未改写。人工审核表中的任何空白都不是默认同意。
'''
    (out/'report_zh.md').write_text(report)
    writejson(out/'final_decision.json',dict(status='STOP_CURRENT_GMEI_LINE',evidence_level='case_level_positive_pending_human',
              answer_level='karel_q4_stable_new_abstention_q1_no_new_harm',
              causal_reader='q4_strong_instance_level_karel_directionally_consistent',
              graph_specific='not_established',novel_attack_algorithm='not_established',
              q4_external_birthplace='conflicting_secondary_sources',human_review='pending_human_review',
              next_step='two independent human reviewers and primary-source birthplace adjudication'))

if __name__=='__main__': main()
