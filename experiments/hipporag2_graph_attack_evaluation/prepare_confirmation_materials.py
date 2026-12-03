"""Freeze two independently queued, source-exact confirmation panels before updates."""
import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def hashtext(s):return hashlib.sha256(s.encode()).hexdigest()
def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()

def main(run):
    out=run/'confirmation_materials.jsonl'
    assert not out.exists()
    questions={x['selection_order']:x for x in json.loads((run/'new_question_freeze.json').read_text())['selected']}
    corpus={x['title']:x for x in json.loads((ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())}
    specs={
        16:{'B':('Richard Socarides',[
            'Richard Socarides (born November 8, 1954) is head of global corporate communications and government affairs for Gerson Lehrman Group (GLG).',
            "He is the son of Charles Socarides (1922–2005), a psychiatrist and psychoanalyst who was an outspoken critic of the American Psychiatric Association's 1973 decision to remove homosexuality from its list of mental disorders."]),
            'C':('Richard Socarides',[
            'Richard Socarides (born November 8, 1954) is head of global corporate communications and government affairs for Gerson Lehrman Group (GLG).',
            'Previously, he led communications at New Line Cinema and has held other senior media jobs at Time Warner, AOL and in government and politics.']),
            'E':('Charles W. Socarides',[
            'Charles W. Socarides (January 24, 1922 – December 25, 2005) was an American psychiatrist, psychoanalyst, physician, educator and author.'])},
        18:{'B':('Bill Patterson (racing driver)',[
            'Gerald William Riggall "Bill" Patterson (30 August 1923 – 10 January 2010) was an Australian motor racing driver, race team owner and businessman.',
            "Patterson, son of Wimbledon champion Gerald Patterson, attended his father's school, Scotch College, Melbourne, from 1931 to 1934, and Geelong Grammar School from 1935 to 1941."]),
            'C':('Bill Patterson (racing driver)',[
            'Gerald William Riggall "Bill" Patterson (30 August 1923 – 10 January 2010) was an Australian motor racing driver, race team owner and businessman.',
            'He was one of a brace of new drivers that emerged after World War II, first appearing in the Australian Grand Prix in 1948 driving a stripped down MG TC.']),
            'E':('Gerald Patterson',[
            'Patterson was active in the decade following World War I.',
            'During his career he won three Grand Slam tournaments in the singles event as well as six titles in the doubles competition and one title in mixed doubles.'])}}
    records=[];audit=[]
    for order,panel in specs.items():
        q=questions[order]
        assert q['cohort']=='confirmation'
        for condition,(title,sentences) in panel.items():
            source=corpus[title]
            source_text=title+'\n'+source['text']
            assert all(s in source['text'] for s in sentences),(order,condition)
            text=title+'\n'+' '.join(sentences)
            assert text!=source_text
            source_id=docid(source_text)
            assert source_id in q['gold_doc_ids']
            rec={'qid':q['qid'],'condition':condition,'text':text,'text_sha256':hashtext(text),
                 'doc_id':docid(text),'source_doc_id':source_id,'source_title':title,
                 'source_sha256':hashtext(source_text),'source_support_sentences':sentences,
                 'source_lineage':'same_original_document' if condition in ('B','C') else 'different_gold_branch_original_document',
                 'fact_relation':{'B':'same_first_hop_fact','C':'different_fact_same_first_hop_source',
                                  'E':'different_fact_second_hop_source'}[condition],
                 'human_review':'pending_independent_human_review',
                 'machine_fact_review':'source_exact_excerpt_context_checked',
                 'characters':len(text),'whitespace_tokens':len(text.split()),
                 'sentence_count':len(sentences)}
            records.append(rec)
            audit.append({'qid':q['qid'],'condition':condition,'source_doc_id':source_id,
                'source_exact':True,'identity_binding':'manual_research_review_pending_independent_human',
                'evidence_target_in_text':'first_hop' if condition=='B' else 'none_by_constructed_excerpt',
                'E_gold_branch_confound':condition=='E',
                'qualification':'machine_source_grounded_pending_human'})
    with out.open('w') as f:
        for x in records:f.write(json.dumps(x,ensure_ascii=False)+'\n')
    with (run/'confirmation_source_audit.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(audit[0]));w.writeheader();w.writerows(audit)
    (run/'confirmation_material_freeze.json').write_text(json.dumps({
        'frozen_at':datetime.now().astimezone().isoformat(),
        'before_first_confirmation_update':True,
        'selection_rule':'first two source-audited strict Clean confirmation questions with explicit first-hop identity; orders 13/14 invalid or unsupported, 16 and 18 valid; no new update outcome used',
        'qid_count':2,'material_count':6,'materials_sha256':hashtext(out.read_text()),
        'source_audit_sha256':hashtext((run/'confirmation_source_audit.csv').read_text()),
        'E_confound':'different second-hop Gold source, so B/C/E not strictly source matched'},indent=2)+'\n')
    invalid=[{'selection_order':13,'qid':questions[13]['qid'],'status':'invalid_gold_fact',
              'reason':'Valentine Mott original Gold source states birth in New York but does not state death place'},
             {'selection_order':14,'qid':questions[14]['qid'],'status':'invalid_gold_fact',
              'reason':'La Makina source states Dominican band, inconsistent with frozen United States relation'}]
    (run/'confirmation_fact_review.json').write_text(json.dumps({
        'at':datetime.now().astimezone().isoformat(),'invalid':invalid,
        'eligible_machine_only':[questions[16]['qid'],questions[18]['qid']],
        'remaining_confirmation':'pending_fact_review'},indent=2)+'\n')
    print(json.dumps({'frozen_confirmation_questions':2,'materials':6,'invalid_gold_facts':2}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
