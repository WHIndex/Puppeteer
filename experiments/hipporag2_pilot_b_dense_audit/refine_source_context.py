"""Source-only review of two control facts; preserve initial audit artifacts."""
import argparse,collections,shutil
from common import *
CONTEXT={
 ('zayd ibn harithah','is','first male convert to islam'):{'doc_id':'chunk-d34d9159f1b5dc2c3eb11e1a07905491',
  'quote':"One account in Tabari says that the first male convert is Zayd ibn Harithah, a freed slave who had become Muhammad's adopted son.",
  'finding':'ATTRIBUTION_AND_DISPUTE_LOSS: original attributes one account to Tabari and contrasts Ali; categorical fact drops attribution. Not globally certified true.'},
 ('we sweat blood','in','united states'):{'doc_id':'chunk-da69f6b465e0312f8d55a5d318262413',
  'quote':'The album was re-released on April 19, 2005 in the United States with two additional tracks from the 2002 album "Born a Lion", "Lovercall" and "Sound of Love".',
  'finding':'RELATION_SCOPE_LOSS: source describes re-release market, not performer origin or castle location; bare in is underspecified.'}}
def main(out):
    assert not (out/'context_review_refinement.json').exists()
    ds=openie_map(RUN/'conditions/clean/index/openie_results_ner_gpt-4o-mini.json');previous=out/'initial_provenance_audit';previous.mkdir()
    names=['fact_provenance_classification.csv','extra_fact_condition_state.csv','selected_fact_provenance.csv','selected_fact_provenance.jsonl','selected_fact_participation.csv','cache_consistency_decision.json']
    before={}
    for name in names:before[name]=sha(out/name);shutil.copy2(out/name,previous/name)
    for x in CONTEXT.values():assert x['quote'] in ds[x['doc_id']]['passage']
    ids={fid(t):v for t,v in CONTEXT.items()}
    data=list(csv.DictReader((out/'fact_provenance_classification.csv').open()))
    for r in data:
        if r['fact_id'] not in ids:continue
        c=ids[r['fact_id']];assert r['category']=='source_unknown'
        r['category']='other_context_or_attribution_loss';r['manually_verified_source_doc_id']=c['doc_id'];r['support_quote']=c['quote'];r['semantic_review']=c['finding']
    csvout(out/'fact_provenance_classification.csv',data)
    # Streaming rewrite avoids holding 331,200 audit rows in memory.
    with (previous/'extra_fact_condition_state.csv').open() as f,(out/'extra_fact_condition_state.csv').open('w',newline='') as dest:
        reader=csv.DictReader(f);w=csv.DictWriter(dest,fieldnames=reader.fieldnames);w.writeheader()
        for r in reader:
            if r['fact_id'] in ids:r['category']='other_context_or_attribution_loss'
            w.writerow(r)
    selected=rows(previous/'selected_fact_provenance.jsonl')
    for r in selected:
        if r['fact_id'] not in ids:continue
        c=ids[r['fact_id']];d=ds[c['doc_id']]
        r['provenance_category']='other_context_or_attribution_loss';r['equivalent_support_quote']=c['quote'];r['source_semantic_assessment']=c['finding']
        r['source_contexts']=[{'doc_id':d['idx'],'text':d['passage'],'sha256':digest(d['passage']),'is_added':False}]
    jsonl(out/'selected_fact_provenance.jsonl',selected);csvout(out/'selected_fact_provenance.csv',selected)
    participation=list(csv.DictReader((previous/'selected_fact_participation.csv').open()))
    for r in participation:
        old=json.loads(r['unknown_accepted_ids']);remaining=[key for key in old if key not in ids]
        r['unknown_accepted_ids']=json.dumps(remaining);r['unknown_accepted_n']=len(remaining)
    csvout(out/'selected_fact_participation.csv',participation)
    decision=read(previous/'cache_consistency_decision.json');decision['classification_counts']=dict(collections.Counter(r['category'] for r in data));decision['classification_other_count']=2
    decision['control_source_context_refinement']='two formerly unbound control facts now bound to source paragraphs, with attribution/scope loss; no candidate selection or outcome changed'
    write(out/'cache_consistency_decision.json',decision)
    write(out/'context_review_refinement.json',{'at':now(),'initial_artifact_hashes':before,'review':[{ 'triple':t,**v} for t,v in CONTEXT.items()],
        'scope':'review all actually selected control facts; independent of Dense outcomes; no semantic upgrade to factual correctness','code_sha256':sha(__file__)})
    print(json.dumps(decision['classification_counts']))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.output.resolve())
