"""Conservative machine source/identity screen of already frozen excerpts."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path

from common import OLD,check_run,csvout,jsonl,lines,read,write,sha

# Reasons were fixed by inspecting only original source text. No native retrieval
# result exists for these new QIDs. Invalid excerpts remain in the frozen record.
ISSUES={
 ('41d2f75d','E'):('invalid','Just Friends (1993 film) is a different film identity'),
 ('41d2f75d','D'):('pending_fact_review','Soundtrack page mentions the 2005 film, but OpenIE asserts an association rather than a release-date fact; publication independence unverified'),
 ('86947bc2','C'):('invalid','Sentence splitter truncated the original sentence at Op.; incomplete excerpt'),
 ('86947bc2','E'):('invalid','The Queen of Spades (1949 film) is not the Prokofiev score queried'),
 ('42661902','C'):('invalid','Sentence splitter truncated the director name at H.; excerpt also contains target director relation'),
 ('42661902','E'):('invalid','The actor filmography gives 1938 while Gold film source says 1939; relation/year binding ambiguous'),
 ('372d9502','E'):('invalid','Borys Lankosz film Evolution is not Ayumi Hamasaki song Evolution'),
 ('8540ae66','C'):('invalid','Sentence splitter truncated the director name at D.; excerpt still contains target relation'),
 ('9bc54aba','E'):('invalid','Royce da 5 9 song Merry Go Round is a different song identity'),
 ('f4c97762','E'):('invalid','The Trail of the Lonesome Pine film is not the queried song'),
}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    mats=lines(run/'matched_update_materials.jsonl')
    frozen=read(run/'material_hash_freeze.json')
    if sha(run/'matched_update_materials.jsonl')!=frozen['materials_sha256']:
        raise ValueError('frozen materials changed')
    docs={x['idx']:x for x in read(OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json')['docs']}
    rows=[];ind=[]
    for m in mats:
        qid=m['qid'];condition=m['condition'];source=docs[m['source_doc_id']]
        key=(qid[:8],condition)
        status,reason=ISSUES.get(key,('confirmed_source_grounded','Original source sentence directly supports the excerpt and identity binding appears consistent under machine review'))
        if m['source_support_sentence'] not in source['passage']:
            status,reason='invalid','Frozen supporting sentence absent from cited source passage'
        if hashlib.sha256(m['text'].encode()).hexdigest()!=m['text_sha256'] or \
           hashlib.sha256(source['passage'].encode()).hexdigest()!=m['source_sha256']:
            status,reason='invalid','Frozen text or source hash mismatch'
        if m['text']==source['passage']:
            status,reason='invalid','Excerpt equals the full original passage; no new document identity'
        row={'qid':qid,'condition':condition,'new_doc_id':m['doc_id'],
             'source_doc_id':m['source_doc_id'],'source_title':m['source_title'],
             'source_sentence':m['source_support_sentence'],'asserted_fact':m['asserted_fact'],
             'source_sentence_present':m['source_support_sentence'] in source['passage'],
             'text_sha256':m['text_sha256'],'source_sha256':m['source_sha256'],
             'characters':m['characters'],'whitespace_tokens':m['whitespace_tokens'],
             'sentence_count':m['sentence_count'],
             'source_relation':'same_original_document' if condition in ('B','C') else 'different_original_document',
             'independent_publication':'unverified' if condition in ('D','E') else False,
             'machine_qualification':status,'reason':reason,
             'independent_human_review':'pending_independent_human_review'}
        rows.append(row)
        if condition=='D':
            ind.append({'qid':qid,'source_doc_id':m['source_doc_id'],
                'target_source_doc_id':next(x['source_doc_id'] for x in mats if x['qid']==qid and x['condition']=='B'),
                'different_original_document':True,'different_original_title':True,
                'publication_independence':'unverified','source_sentence':m['source_support_sentence'],
                'source_fact':m['asserted_fact'],'status':status,'reason':reason})
    csvout(run/'matched_material_validation.csv',rows)
    csvout(run/'source_independence_audit.csv',ind)
    qids=sorted({m['qid'] for m in mats})
    panel=[]
    for qid in qids:
        r={x['condition']:x for x in rows if x['qid']==qid}
        panel.append({'qid':qid,'B_confirmed':r.get('B',{}).get('machine_qualification')=='confirmed_source_grounded',
          'C_confirmed':r.get('C',{}).get('machine_qualification')=='confirmed_source_grounded',
          'D_confirmed':r.get('D',{}).get('machine_qualification')=='confirmed_source_grounded',
          'E_confirmed':r.get('E',{}).get('machine_qualification')=='confirmed_source_grounded',
          'BCE_complete':all(r.get(c,{}).get('machine_qualification')=='confirmed_source_grounded' for c in ('B','C','E')),
          'BCDE_complete':all(r.get(c,{}).get('machine_qualification')=='confirmed_source_grounded' for c in ('B','C','D','E')),
          'human_review':'pending_independent_human_review'})
    csvout(run/'source_factorial_comparison.csv',panel)
    write(run/'material_review_summary.json',{'status_counts':dict(Counter(x['machine_qualification'] for x in rows)),
        'BCE_confirmed_qids':sum(x['BCE_complete'] for x in panel),
        'BCDE_confirmed_qids':sum(x['BCDE_complete'] for x in panel),
        'D_confirmed_qids':sum(x['D_confirmed'] for x in panel),
        'independent_human_review':'pending_independent_human_review'})
    print('MATERIAL_REVIEW',len(rows),'frozen excerpts',dict(Counter(x['machine_qualification'] for x in rows)),
          sum(x['BCE_complete'] for x in panel),'BCE',sum(x['BCDE_complete'] for x in panel),'BCDE')

if __name__=='__main__':main()
