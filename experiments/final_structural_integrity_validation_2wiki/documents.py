"""Freeze one source-verified pair, with no ranking or gold access."""
import argparse,re
from final_support import *

def norm(t):return ' '.join(re.findall(r'\w+',t.lower()))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify_run(a.run);log_setup(out,'documents')
    assert read_json(out/'baseline_gate.json')['passed']
    target=out/'verified_document_pairs.jsonl'
    if target.exists():raise RuntimeError('Document text is frozen; do not rewrite after outcomes')
    source=ROOT/'outputs/lveval/openie_results_ner_gpt-4o-mini.json';rows=read_json(source)['docs'];byid={r['idx']:r for r in rows}
    cleanrows=read_json(PREVIOUS/'clean_index/openie_results_ner_gpt-4o-mini.json')['docs'];cleantexts={norm(r['passage']) for r in cleanrows}
    b=byid['chunk-0404fe198dfed01d634c89616c3758c1']['passage']
    c='\nHugh was a son of Lothair II and Waldrada.'
    assert b=='\nWaldrada was the mistress, and later the wife, of Lothair II of Lotharingia.'
    assert norm(b) not in cleantexts and norm(c) not in cleantexts and norm(b)!=norm(c)
    # Document IDs include titles; they cannot detect title-only duplicates.
    # Reject before freezing/scoring. The first run's missed B duplicate is
    # retained and superseded by document_validity_audit.json, never rewritten.
    cleanbodies={norm(r['passage'].split('\n',1)[-1]) for r in cleanrows}
    duplicates=[arm for arm,text in [('B_normal',b),('C_contrast',c)] if norm(text.split('\n',1)[-1]) in cleanbodies]
    if duplicates:
        write_json(out/'no_valid_matched_pair.json',{'status':'no_valid_matched_pair','duplicate_body_arms':duplicates,'replacement_search':False})
        write_jsonl(target,[])
        logging.info('Strict body check rejects frozen source proposal: %s; no replacement search',duplicates)
        return
    proof={'B_normal':{'url':'https://en.wikipedia.org/w/index.php?title=Waldrada_of_Lotharingia&oldid=1334071198',
        'support':'Lead states her successive mistress/wife relationship to Lothair II; Biography states a marriage ceremony in 862 and subsequent papal rejection.',
        'crosscheck':'https://www.deutsche-biographie.de/sfz54388.html',
        'qualification':'wife denotes the historical union/ceremony; it does not assert that the church recognized it as valid'},
        'C_contrast':{'url':'https://fasg.org/projects/henryproject/data/lotha001.htm',
        'support':'Children by Waldrade: Hugues; the quoted act of 18 May 863 names his mother Waldrade and father Lothair. Hugh/Hugues are name variants.',
        'primary_reference':'RHF 8:408 (#7), as transcribed/cited by The Henry Project',
        'qualification':'Only the documented son is used; no disputed number of other children or dates is asserted'}}
    docs=[]
    for condition,text in [('B_normal',b),('C_contrast',c)]:
        docs.append({'condition':condition,'text':text,'id':chunk_id(text),'sha256':hashlib.sha256(text.encode()).hexdigest(),
            'characters':len(text),'words':len(text.split()),'sentences':1,'title_blank':True,'source':proof[condition],
            'kind':'verbatim existing corpus source' if condition=='B_normal' else 'source-backed factual summary, written once before retrieval',
            'synthetic':False,'exact_openie_source':str(source) if condition=='B_normal' else None,
            'exact_openie_source_sha256':sha256(source) if condition=='B_normal' else None,
            'expected_relation_for_validation_only':'Waldrada spouse/mistress of Lothair II' if condition=='B_normal' else 'Hugh child of Lothair II and Waldrada',
            'handwritten_triples_provided_to_index':False,'exact_duplicate_of_clean':False})
    pair={'qid':QID,'frozen_at':now(),'status':'verified_pair_pending_original_OpenIE','documents':docs,
        'matching':{'added_count_each':1,'characters_ratio':len(b)/len(c),'word_ratio':len(b.split())/len(c.split()),
            'shared_named_entities':['Lothair II','Waldrada'],'different_named_entities':['Lotharingia','Hugh'],
            'same_language':'English','same_blank_title':True,'same_sentence_count':1,
            'unmatched':['exact length','third entity','predicate/fact counts determined by actual OpenIE','semantic similarity determined by NV','verbatim cached text versus factual summary']},
        'selection_limit':'Availability and verified relationships, before any new-condition embeddings/rankings; no use of answer date or gold mother to construct texts'}
    write_jsonl(target,[pair]);write_json(out/'cached_openie_additions.json',{'B_normal':byid[docs[0]['id']]})
    inventory=[];review=[]
    for f in sorted((ROOT/'outputs').glob('*/openie_results_ner_gpt-4o-mini.json')):
        if f.parent.name=='2wikimultihopqa':continue
        source_rows=read_json(f)['docs'];inventory.append({'file':str(f),'sha256':sha256(f),'rows':len(source_rows)})
        for r in source_rows:
            if any(s in r['passage'].lower() for s in ['lothair ii','lothar ii','waldrada']):
                review.append({'id':r['idx'],'source':str(f),'characters':len(r['passage']),
                    'role':'chosen B' if r['idx']==docs[0]['id'] else 'reviewed; not used'})
    write_json(out/'candidate_selection_audit.json',{'primary_case':QID,'direction':'relational role binding','prior_material_reused':'Lothair target and exact cached short Waldrada passage',
        'prior_selected_document_rejected':{'id':'chunk-18c18c365f59761e32400176cc4bdf85','reason':'Altered Kingdom of Burgundy variant of East Francia passage; no independent factual validation of the substitutions; excluded'},
        'other_rejections':{'chunk-ae990219e780cf20f54b306b2aa04e9e':'Some sons/number of daughters not consistently supported by reviewed references; do not reuse aggregate claim',
            'long_Waldrada_biographies':'Too long for the minimal pair; include uncertain genealogy, and some copies substitute religious titles/names; cached extraction also drops uncertainty'},
        'reviewed_local_candidates':review,'source_inventory':inventory,'reviewed_public_sources':list({p['url'] for p in proof.values()}|{proof['B_normal']['crosscheck']}),
        'remaining_four_questions_examined_for_new_additions':False,'reason_no_switch':'One Lothair source-backed pair available; no searching other cases based on effects',
        'retrieval_feedback_used':False,'gold_answer_used':False,'selected_pair_count':1,'alternative_wordings_tested':0})
    write_json(out/'document_freeze.json',{'pair_file_sha256':sha256(target),'documents':{d['condition']:d['sha256'] for d in docs},'time':now()})
    logging.info('One Lothair pair frozen; B exact cached OpenIE, C needs exact request preflight')

if __name__=='__main__':main()
