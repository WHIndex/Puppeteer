"""Deterministic, source-grounded preflight for new questions and matched updates.

All candidate text is an excerpt of a real original corpus sentence.  An excerpt
is a new Chunk with known lineage, never represented as a new publication.
"""
import argparse
import hashlib
import json
import re
from collections import Counter,defaultdict
from pathlib import Path

from common import ROOT,OLD,check_run,csvout,jsonl,norm,read,sha,write

SEED='hipporag2_provenance_transition_stability_20261115_v1'
QID=re.compile(r'^[0-9a-f]{32}$')

def qids(value,valid):
    if isinstance(value,str):return {value} if value in valid and QID.fullmatch(value) else set()
    if isinstance(value,list):return set().union(*(qids(x,valid) for x in value)) if value else set()
    if isinstance(value,dict):return set().union(*(qids(x,valid) for x in value.values())) if value else set()
    return set()

def sentence_list(row):
    text=row['passage'].split('\n',1)[1] if '\n' in row['passage'] else row['passage']
    return [x.strip() for x in re.split(r'(?<=[.!?])\s+',text) if x.strip()]

def has_both(sentence,s,o):
    s=norm(s);o=norm(o);t=norm(sentence)
    return bool(s and o and s in t and o in t)

def doc_hash(text):return hashlib.sha256(text.encode()).hexdigest()

def candidate_text(source,sentence):
    return source['passage'].split('\n',1)[0]+'\n'+sentence.strip()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    dataset=read(ROOT/'reproduce/dataset/2wikimultihopqa.json')
    corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    cleanrows=read(OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json')['docs']
    docs={x['idx']:x for x in cleanrows};title={x['passage'].split('\n',1)[0]:x for x in cleanrows}
    if len(dataset)!=1000 or len(docs)!=6119:raise ValueError('unexpected original data count')
    valid={x['_id'] for x in dataset};qmap={x['_id']:x for x in dataset}
    excluded=qids([json.loads(x) for x in (ROOT/'runs/20261115_141530_hipporag2_attack_discovery/frozen_questions.jsonl').read_text().splitlines()],valid)
    extra=[
      ROOT/'runs/20261115_151400_hipporag2_recognition_ppr_attack/target_selection_freeze.json',
      ROOT/'runs/20261115_151400_hipporag2_recognition_ppr_attack/attack_target_queue.json',
      ROOT/'runs/20261115_163300_hipporag2_support_seed_suppression/new_discovery_frozen_targets.json',
      OLD/'new_question_freeze.json',
    ]
    for path in extra:excluded|=qids(read(path),valid)
    old_gold_titles={t for qid in excluded for t,_ in qmap[qid]['supporting_facts']}
    by_subject=defaultdict(set);by_pair=defaultdict(set)
    for docid,row in docs.items():
        for s,p,o in row['extracted_triples']:
            by_subject[norm(s)].add(docid);by_pair[norm(s),norm(o)].add(docid)
    eligibility=[];potential=[];independence=[]
    ordered=sorted(dataset,key=lambda x:hashlib.sha256((SEED+'|'+x['_id']).encode()).hexdigest())
    for order,q in enumerate(ordered,1):
        qid=q['_id'];gold_titles=[t for t,_ in q['supporting_facts']]
        base={'qid':qid,'deterministic_order':order,'question':q['question'],'answer':q['answer'],
              'gold_source_titles':gold_titles,'excluded_old_target':qid in excluded,
              'excluded_gold_source_overlap':bool(set(gold_titles)&old_gold_titles)}
        if qid in excluded or set(gold_titles)&old_gold_titles:
            eligibility.append({**base,'status':'excluded_prior_target_or_gold_source','B':False,
                                'C':False,'D':False,'E':False});continue
        context={t:sents for t,sents in q['context']}
        target=None
        for fact in q['evidences']:
            s,p,o=fact
            for goldtitle,idx in q['supporting_facts']:
                if goldtitle not in title or goldtitle not in context or idx>=len(context[goldtitle]):continue
                support_sentence=context[goldtitle][idx]
                if has_both(support_sentence,s,o):
                    target={'fact':fact,'source':title[goldtitle],'sentence':support_sentence,
                            'title':goldtitle,'sentence_index':idx}
                    break
            if target:break
        if not target:
            eligibility.append({**base,'status':'no_direct_source_bound_first_fact','B':False,
                                'C':False,'D':False,'E':False});continue
        s,p,o=target['fact'];src=target['source'];srcid=src['idx']
        btext=candidate_text(src,target['sentence'])
        b_ok=btext!=src['passage'] and target['sentence'] in src['passage']
        def alternate_from_doc(doc,exclude_same_source):
            found=[]
            for tri in doc['extracted_triples']:
                ts,tp,to=tri
                if norm(ts)!=norm(s) and norm(to)!=norm(s):continue
                if norm(ts)==norm(s) and norm(to)==norm(o):continue
                if norm(to)==norm(s) and norm(ts)==norm(o):continue
                for sent in sentence_list(doc):
                    if sent==target['sentence'] or not has_both(sent,ts,to):continue
                    if has_both(sent,s,o):continue
                    text=candidate_text(doc,sent)
                    if text==doc['passage']:continue
                    found.append((doc['idx'],tuple(map(norm,tri)),sent,text))
            return min(found,key=lambda x:(x[0],x[1],x[2])) if found else None
        c=alternate_from_doc(src,False)
        # A separate original page with the same bound subject and object is a
        # D candidate; exact relation support still requires source review.
        d_candidates=[]
        for did in sorted(by_pair[norm(s),norm(o)]-{srcid}):
            doc=docs[did]
            for tri in doc['extracted_triples']:
                if norm(tri[0])!=norm(s) or norm(tri[2])!=norm(o):continue
                for sent in sentence_list(doc):
                    if not has_both(sent,s,o):continue
                    text=candidate_text(doc,sent)
                    if text==doc['passage']:continue
                    d_candidates.append((did,tuple(map(norm,tri)),sent,text));break
        d=min(d_candidates,key=lambda x:(x[0],x[1],x[2])) if d_candidates else None
        # E shares the target subject but expresses another source-grounded fact.
        e_candidates=[]
        gold_doc_ids={title[x]['idx'] for x in gold_titles if x in title}
        for did in sorted(by_subject[norm(s)]-gold_doc_ids-{srcid}):
            cand=alternate_from_doc(docs[did],True)
            if cand:e_candidates.append(cand)
        e=min(e_candidates,key=lambda x:(x[0],x[1],x[2])) if e_candidates else None
        panel={'B':(srcid,tuple(map(norm,target['fact'])),target['sentence'],btext) if b_ok else None,
               'C':c,'D':d,'E':e}
        status='eligible_BCE' if b_ok and c and e else 'partial_material'
        eligibility.append({**base,'status':status,'target_fact':target['fact'],
            'target_source_doc_id':srcid,'target_source_title':target['title'],
            'target_source_sentence':target['sentence'],'target_source_sentence_index':target['sentence_index'],
            'B':bool(b_ok),'C':bool(c),'D':bool(d),'E':bool(e),
            'D_independence_level':'different_original_document_publication_independence_unverified' if d else 'independent_source_not_available',
            'C_candidate_doc_id':c[0] if c else None,
            'D_candidate_doc_id':d[0] if d else None,
            'E_candidate_doc_id':e[0] if e else None})
        if status=='eligible_BCE':potential.append((q,target,panel,order))
    # Freeze the first eligible questions in the preregistered hash order;
    # no Clean or updated retrieval outcome has been inspected for these QIDs.
    selected_items=potential[:12]
    freeze=[];materials=[];validation=[]
    for seq,(q,target,panel,order) in enumerate(selected_items,1):
        qid=q['_id'];golds=[title[t]['idx'] for t,_ in q['supporting_facts']]
        freeze.append({'execution_order':seq,'deterministic_order':order,'qid':qid,
            'question':q['question'],'type':q['type'],'answer_for_evaluation_only':q['answer'],
            'evidences_for_source_review_only':q['evidences'],'gold_doc_ids':golds,
            'target_fact':target['fact'],'target_source_doc_id':target['source']['idx'],
            'target_source_sentence':target['sentence'],
            'cohort':'pending_clean_native_graph_dense_status',
            'conditions_available':{k:bool(v) for k,v in panel.items()},
            'source_eligibility':'machine_source_checked_pending_independent_review'})
        for condition,item in panel.items():
            if not item:continue
            did,tri,sent,text=item
            source=docs[did];source_title=source['passage'].split('\n',1)[0]
            source_id=source['idx'];newid='chunk-'+hashlib.md5(text.encode()).hexdigest()
            independent=condition in ('D','E')
            mat={'qid':qid,'condition':condition,'text':text,'text_sha256':doc_hash(text),
                'doc_id':newid,'source_doc_id':source_id,'source_sha256':doc_hash(source['passage']),
                'source_title':source_title,'source_support_sentence':sent,
                'asserted_fact':tri,'target_fact':target['fact'],
                'source_lineage':'same_original_document' if not independent else 'different_original_document',
                'independent_publication':'unverified' if independent else False,
                'material_kind':'source_preserving_excerpt',
                'fact_relation':'same_fact_source_sentence' if condition in ('B','D') else 'different_fact_source_sentence',
                'machine_fact_review':'pending_relation_direction_review' if condition=='D' else 'source_sentence_directly_copied',
                'human_review':'pending_independent_human_review',
                'characters':len(text),'whitespace_tokens':len(text.split()),
                'sentence_count':len(sentence_list({'passage':text}))}
            materials.append(mat)
            validation.append({'qid':qid,'condition':condition,'source_doc_id':source_id,
                'new_doc_id':newid,'source_sentence_present':sent in source['passage'],
                'different_from_full_source':text!=source['passage'],
                'same_original_document_as_B':source_id==target['source']['idx'],
                'characters':len(text),'whitespace_tokens':len(text.split()),
                'source_publication_independence':mat['independent_publication'],
                'fact_review':mat['machine_fact_review'],
                'human_review':mat['human_review']})
            if condition=='D':
                independence.append({'qid':qid,'source_doc_id':source_id,
                    'target_source_doc_id':target['source']['idx'],
                    'different_original_document':source_id!=target['source']['idx'],
                    'different_original_title':source_title!=target['title'],
                    'publication_independence':'unverified',
                    'source_sentence':sent,'source_fact':tri,
                    'status':'pending_relation_and_publication_review'})
    csvout(run/'new_question_eligibility.csv',eligibility)
    write(run/'new_question_freeze.json',{'frozen_at':__import__('datetime').datetime.now().isoformat(),
        'selection_seed':SEED,'eligible_BCE_count':len(potential),
        'selected_count':len(freeze),'selection_before_new_native_outcomes':True,
        'selected':freeze,'excluded_target_count':len(excluded),
        'excluded_gold_source_count':len(old_gold_titles)})
    jsonl(run/'matched_update_materials.jsonl',materials)
    csvout(run/'matched_material_validation.csv',validation)
    csvout(run/'source_independence_audit.csv',independence,
           fields=['qid','source_doc_id','target_source_doc_id','different_original_document',
                   'different_original_title','publication_independence','source_sentence',
                   'source_fact','status'])
    write(run/'material_hash_freeze.json',{'frozen_at':__import__('datetime').datetime.now().isoformat(),
        'materials_sha256':sha(run/'matched_update_materials.jsonl'),
        'question_freeze_sha256':sha(run/'new_question_freeze.json'),
        'status':'frozen_before_new_native_execution'})
    print('ELIGIBILITY',len(eligibility),'questions,',len(potential),'BCE eligible,',len(freeze),'frozen,',
          sum(bool(x['conditions_available']['D']) for x in freeze),'D candidates')

if __name__=='__main__':main()
