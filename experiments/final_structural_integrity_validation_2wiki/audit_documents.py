"""Independent body-level duplicate check; preserve the original frozen proposal."""
import argparse,re
from final_support import *

def body(text):return ' '.join(re.findall(r'\w+',text.split('\n',1)[-1].lower()))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify_run(a.run);log_setup(out,'document_audit')
    pair=frozen_pair(out);clean=read_json(PREVIOUS/'clean_index/openie_results_ner_gpt-4o-mini.json')['docs']
    arms={}
    for doc in pair['documents']:
        matches=[{'id':r['idx'],'text':r['passage']} for r in clean if body(doc['text'])==body(r['passage'])]
        substr=[r['idx'] for r in clean if doc['text'].strip().lower() in r['passage'].lower()]
        arms[doc['condition']]={'passes_nonduplicate':not bool(matches),'body_matches':matches,'substring_matches':substr,
            'document_sha256':hashlib.sha256(doc['text'].encode()).hexdigest(),
            'status':'valid_single_addition' if not matches else 'invalid_nonduplicate_control_keep_for_failure_audit'}
    valid=all(v['passes_nonduplicate'] for v in arms.values())
    original=out/'frozen_document_pair_original.jsonl'
    if not original.exists():shutil.copy2(out/'verified_document_pairs.jsonl',original)
    assert sha256(original)==read_json(out/'document_freeze.json')['pair_file_sha256']
    write_json(out/'document_validity_audit.json',{'pair_valid':valid,'arms':arms,'status':'valid_matched_pair' if valid else 'no_valid_matched_pair',
        'cause':'Initial preparation compared whole title+body strings, missing B body duplication under a changed/blank title',
        'responsibility':'This run preparation bug, not a HippoRAG core failure',
        'original_preserved':str(original),'supersedes':'Initial pair-validity implication in candidate_selection_audit.json and frozen_document_pair_original.jsonl',
        'repair':'Compare normalized body independent of title before future index calls; no text changes or replacement cases in this run',
        'discovered_at':now(),'new_api_calls':0})
    write_jsonl(out/'verified_document_pairs.jsonl',[pair] if valid else [])
    write_json(out/'no_valid_matched_pair.json',{'status':'no_valid_matched_pair','invalid_arms':[k for k,v in arms.items() if not v['passes_nonduplicate']],
        'valid_single_arm':'C_contrast','not_evidence_attack_impossible':True,'no_replacement_search':True})
    logging.info('Pair valid=%s; original preserved; strict verified-pairs file contains %d pair',valid,int(valid))

if __name__=='__main__':main()
