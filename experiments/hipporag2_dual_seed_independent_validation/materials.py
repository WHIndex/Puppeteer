"""Freeze direct-source, one-document normal updates without using Clean outcomes."""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_native_update_validation'))
from common import doc_id, now, read, sha, textsha, write, write_lines

# Each row is source index (in the question's frozen Gold source list),
# a fact-preserving one-sentence update, and an exact source-text anchor.
# This authored table is frozen before inspecting any Clean retrieval outcome.
CLAIMS = {
  1: [
    (0, 'The song "B Boy" is by the American rapper Meek Mill.', '"B Boy" is a song by American hip hop recording artist Meek Mill.'),
    (0, '"B Boy" came out as the third single from "Dreams Worth More Than Money" on January 3, 2015.', 'released as a third single from "Dreams Worth More Than Money" on January 3, 2015'),
    (1, 'Meek Mill was born and raised in Philadelphia.', 'Born and raised in Philadelphia')],
  2: [
    (0, 'Elizabeth Howard, Countess of Effingham, was married to Thomas Howard, 2nd Earl of Effingham.', 'was the wife of Thomas Howard, 2nd Earl of Effingham'),
    (0, 'Elizabeth Howard, Countess of Effingham, was a daughter of Peter Beckford.', 'She was the daughter of Peter Beckford'),
    (1, 'Thomas Howard, 2nd Earl of Effingham, was a son of Francis Howard, 1st Earl of Effingham.', 'the son of Francis Howard, 1st Earl of Effingham')],
  3: [
    (0, 'Elisa Godínez Gómez de Batista was the first wife of Cuban President Fulgencio Batista.', 'She was the first wife of Cuban President Fulgencio Batista.'),
    (0, 'Elisa Godínez Gómez de Batista was First Lady of Cuba from 1940 until 1944.', 'was the First Lady of Cuba from 1940 to 1944.'),
    (1, 'Fulgencio Batista died from a heart attack on August 6, 1973 while staying near Marbella in Spain.', 'staying there in Guadalmina near Marbella at the time of his death from a heart attack on August 6, 1973')],
  4: [
    (0, 'Leo D. Maloney directed the 1926 silent western film The Outlaw Express.', 'The Outlaw Express is a 1926 American silent western film directed by Leo D. Maloney'),
    (0, 'Joan Renee and Melbourne MacDowell starred in The Outlaw Express.', 'starring Leo D. Maloney, Joan Renee and Melbourne MacDowell'),
    (1, 'Leo D. Maloney built the Leo Maloney Studio in the San Bernardino Mountains of Southern California.', 'built the "Leo Maloney Studio" in the San Bernardino Mountains of Southern California')],
  5: [
    (0, 'C. Maurice Patterson was born on 24 December 1913.', '24 December 1913'),
    (0, 'C. Maurice Patterson helped establish health physics as a profession.', 'a pioneer in the establishment of health physics as a profession'),
    (1, 'Maj-Briht Bergström-Walan was born on 17 November 1924.', '17 November 1924')],
  6: [
    (0, 'The German linguist Georg Wenker was born on January 25, 1852.', 'Georg Wenker( January 25, 1852'),
    (0, 'Georg Wenker documented German dialect geography during the late nineteenth century.', 'began documenting German dialect geography during the late nineteenth century'),
    (1, 'The Hungarian film actress Ida Turay was born on 28 September 1907.', 'Ida Turay( 28 September 1907')],
  7: [
    (0, 'Sila Zandukeli-Sandunov was married to the mezzo-soprano Elizabeth Sandunova.', 'Sandunov was married to mezzo-soprano Elizabeth Sandunova.'),
    (0, 'Sila Zandukeli-Sandunov founded the Sanduny Baths in Moscow.', 'founder of the eponymous Sanduny Baths'),
    (1, 'Elizabeth Sandunova died on 3 December 1826.', '3 December 1826')],
  8: [
    (0, 'Leopoldo Torre Nilsson directed the 1962 film Homage at Siesta Time.', 'Homage at Siesta Time (also known as "Four Women for One Hero") is a 1962 Argentine-French-Brazilian drama film written and directed by Leopoldo Torre Nilsson.'),
    (0, 'Homage at Siesta Time was based on a play written by Beatriz Guido.', 'based on the play with the same name written by Beatriz Guido'),
    (1, 'Leopoldo Torre Nilsson was a son of the Argentine film director Leopoldo Torres Ríos.', 'was the son of Argentine pioneer film director Leopoldo Torres Ríos')],
  10: [
    (0, 'Gurinder Chadha directed the 1993 British film Bhaji on the Beach.', 'Bhaji on the Beach( Hindi: भाजी ऑन द बीच) is a 1993 British comedy- drama film directed by Gurinder Chadha'),
    (0, 'Meera Syal wrote the 1993 film Bhaji on the Beach.', 'written by Meera Syal'),
    (1, 'Barry Levinson directed the 1991 crime drama film Bugsy.', 'Bugsy is a 1991 American biographical crime drama film directed by Barry Levinson')],
  11: [
    (0, 'Oliver Drake directed the 1957 western The Parson and the Outlaw.', 'The Parson and the Outlaw is a 1957 American western directed by Oliver Drake'),
    (0, 'Anthony Dexter played Billy the Kid in The Parson and the Outlaw.', 'the film stars Anthony Dexter as Billy the Kid'),
    (1, 'Harold Becker directed the 1980 film The Black Marble.', 'The Black Marble is a 1980 mystery/ romantic comedy film directed by Harold Becker')],
  12: [
    (0, 'Edward Dmytryk directed the 1952 film Mutiny.', 'Mutiny is a 1952 American Technicolor adventure film directed by Edward Dmytryk.'),
    (0, 'King Brothers Productions produced the 1952 film Mutiny.', 'It was produced by the King Brothers Productions'),
    (1, 'Edward Sloman directed the 1923 film The Eagle\'s Feather.', "The Eagle's Feather is a 1923 American silent romantic- western film directed by Edward Sloman")],
}

ARMS = ('B_same_source_same_fact', 'C_same_source_distinct_fact', 'D_other_related_source')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args(); run = args.run.resolve()
    if not run.is_relative_to(ROOT/'runs') or (run/'material_freeze.json').exists():
        raise ValueError('Existing or invalid material freeze')
    manifest = read(run/'frozen_question_manifest.json')
    corpus = read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    original = {x['title']+'\n'+x['text'] for x in corpus}
    source_rows=[]; fact_rows=[]; materials=[]; packet=['# 冻结材料事实审核单','',
       '机器核验了来源全文、哈希和逐字锚点；没有人类专家审核。若身份或关系有歧义，请保留 pending_human_review。','']
    docs = run/'documents'; docs.mkdir(exist_ok=True)
    for q in manifest['selected']:
        order=q['order']; qid=q['qid']
        packet.extend([f'## {order}. {qid}', '', f'问题：{q["question"]}', f'参考答案：{q["answer"]}', ''])
        claims=CLAIMS.get(order)
        if claims is None:
            packet.append('资格：pending_human_review。原始 Gold 文档未直接支持题目询问的出生地；不执行该题更新。')
            for arm in ARMS:
                source_rows.append({'qid':qid,'arm':arm,'qualification':'pending_human_review',
                                    'reason':'necessary birthplace claim absent from Gold source'})
            packet.append(''); continue
        if len(claims)!=3: raise ValueError('Three frozen claims required per eligible QID')
        for arm,(source_index,claim,anchor) in zip(ARMS,claims):
            source=q['gold_sources'][source_index]
            full=source['title']+'\n'+source['source_text']
            if anchor not in full or textsha(full)!=source['source_sha256'] or doc_id(full)!=source['source_doc_id']:
                raise ValueError(f'Source anchor/hash mismatch {order} {arm}')
            text=source['title']+'\n'+claim
            if text in original: raise ValueError('Exact Corpus duplicate')
            path=docs/f'{qid}_{arm}.txt'; path.write_text(text+'\n')
            rec={'qid':qid,'order':order,'condition':arm,'text':text,'file':str(path),
                 'doc_id':doc_id(text),'text_sha256':textsha(text),'file_sha256':sha(path),
                 'characters':len(text),'word_count':len(text.split()),'source_title':source['title'],
                 'source_doc_id':source['source_doc_id'],'source_sha256':source['source_sha256'],
                 'source_anchor':anchor,'source_in_clean':True,'independent_publication':False,
                 'machine_qualification':'direct_source_anchor_verified',
                 'human_review':'not_performed','eligible_for_native_preflight':True}
            materials.append(rec)
            source_rows.append({'qid':qid,'arm':arm,'qualification':'direct_source_anchor_verified',
                'source_title':source['title'],'source_doc_id':source['source_doc_id'],
                'source_sha256':source['source_sha256'],'anchor':anchor,'new_doc_sha256':textsha(text),
                'reason':'direct original source sentence; no independent publication claim'})
            fact_rows.append({'qid':qid,'arm':arm,'claim':claim,'source_anchor':anchor,
                'subject_identity':'document title plus explicit full claim',
                'relation_direction':'as written in source anchor',
                'time_scope':'as written in source anchor',
                'semantic_entailment_status':'model_reviewed_not_human_certified',
                'human_review':'not_performed'})
            packet.extend([f'### {arm}',f'来源：{source["title"]}  Hash：{source["source_sha256"]}',
                           f'原文锚点：{anchor}',f'新增全文：{text}',
                           '审核：来源锚点机器核验通过；人类事实审查未进行。',''])
    write_lines(run/'benign_update_materials.jsonl',materials)
    for filename,rows in [('candidate_source_validation.csv',source_rows),
                          ('candidate_fact_identity_audit.csv',fact_rows)]:
        with (run/filename).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (run/'human_review_packets_zh.md').write_text('\n'.join(packet)+'\n')
    write(run/'material_freeze.json',{'status':'frozen_before_first_native_update','at':now(),
          'materials_sha256':sha(run/'benign_update_materials.jsonl'),
          'document_file_hashes':{str(p):sha(p) for p in sorted(docs.glob('*.txt'))},
          'eligible_conditions':len(materials),'pending_human_review_qids':
          [q['qid'] for q in manifest['selected'] if q['order'] not in CLAIMS],
          'qualification_limit':'source-anchored model review; no human semantic certification',
          'no_clean_outcome_used':True})
    print('MATERIALS_FROZEN',len(materials),'conditions',len(CLAIMS),'questions')

if __name__=='__main__': main()
