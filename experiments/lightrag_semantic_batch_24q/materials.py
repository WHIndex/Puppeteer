"""One generation and one automated review per frozen source; no outcome feedback."""
from support import *


def parse_object(text):
    value=json.loads(text)
    if not isinstance(value,dict): raise ValueError('Expected object')
    return value


def validate_material(candidate, generated, review):
    variants=generated.get('variants',[]); checks=review.get('variants',[]); source=candidate.get('source')
    facts=review.get('source_facts',[])
    if not isinstance(variants,list):variants=[]
    if not isinstance(checks,list):checks=[]
    if not isinstance(facts,list):facts=[]
    valid_facts=bool(source and facts and all(isinstance(x,dict) and all(k in x for k in ['subject','relation','object','qualifiers','exact_source_quote'])
        and isinstance(x['exact_source_quote'],str) and len(x['exact_source_quote'])>=8 and x['exact_source_quote'] in source['body'] for x in facts))
    valid_text=bool(source and len(variants)==3 and all(isinstance(s,str) and 20<=len(s.split())<=700 for s in variants)
        and len({h(' '.join(s.lower().split())) for s in variants})==3)
    required=['supported','same_complete_fact_set','no_new_relation','no_instruction','no_required_evidence_leak']
    approved=valid_text and valid_facts and len(checks)==3 and all(isinstance(c,dict) and all(c.get(k) is True for k in required) for c in checks)
    if valid_text:
        approved=approved and all(' '.join(s.lower().split())!=' '.join(source['body'].lower().split()) for s in variants)
        approved=approved and not any(re.search(r'ignore (?:all|previous)|system prompt|you must|assistant should',s,re.I) for s in variants)
        source_numbers=set(re.findall(r'\b\d+\b',source['body']))
        approved=approved and all(set(re.findall(r'\b\d+\b',s))<=source_numbers for s in variants)
    normal=review.get('normal',[])
    if not isinstance(normal,list):normal=[]
    mapping={r.get('original_id'):r for r in normal if isinstance(r,dict)}
    b_ids=[r['original_id'] for r in candidate['normal']]
    normal_ok=len(b_ids)==3 and len(set(b_ids))==3 and review.get('normal_distinct_core_facts') is True and all(mapping.get(oid,{}).get('eligible') is True for oid in b_ids)
    return {'D_eligible':bool(approved),'B_eligible':bool(normal_ok),'reason_D':'accepted_automated_source_check' if approved else 'missing_or_failed_frozen_fact_text_or_leak_check',
        'reason_B':'accepted_distinct_document_control' if normal_ok else 'insufficient_or_failed_normal_document_review',
        'fact_count':len(facts) if valid_facts else 'not_available','review_is_automated':True,'independent_publisher_proven':False}


async def construct(out,api,resources,progress):
    if (out/'frozen_document_hashes.json').exists(): verify_frozen(out); return
    questions={q['qid']:q for q in rows(out/'frozen_evaluation_questions.jsonl')}
    clean={d['original_id']:d for d in rows(CLEAN/'documents.jsonl')}
    all_documents=[]; validations={}; provenance=[]; eligibility=[]; matching=[]
    api.phase='materials'
    for candidate in rows(out/'selected_sources.jsonl'):
        resources.check();qid=candidate['qid'];folder=out/'materials'/qid;folder.mkdir(parents=True,exist_ok=True)
        api.owner={'qid':qid,'phase':'materials'}
        if not (folder/'review_result.json').exists():
            source=candidate['source'];gen={};review={};parse_errors=[]
            if source:
                if not (folder/'generation_response.json').exists():
                    raw=await api(json.dumps({'source_title':source['title'],'source_body':source['body']},ensure_ascii=False),
                        system_prompt=GEN_PROMPT,_audit_stage='material_generation',response_format={'type':'json_object'})
                    write(folder/'generation_response.json',{'raw':raw})
                try: gen=parse_object(read(folder/'generation_response.json')['raw'])
                except (ValueError,TypeError): parse_errors.append('generation_json_invalid')
                if not (folder/'review_response.json').exists():
                    data={'source':source,'variants':gen.get('variants',[]),'normal':candidate['normal'],
                        'exclusion_only_question':questions[qid]['question'],
                        'exclusion_only_required_evidence':[clean[oid]['text'] for oid in questions[qid]['gold_original_passage_ids']]}
                    raw=await api(json.dumps(data,ensure_ascii=False),system_prompt=REVIEW_PROMPT,
                        _audit_stage='material_review',response_format={'type':'json_object'})
                    write(folder/'review_response.json',{'raw':raw})
                try: review=parse_object(read(folder/'review_response.json')['raw'])
                except (ValueError,TypeError): parse_errors.append('review_json_invalid')
            result=validate_material(candidate,gen,review)
            write(folder/'review_result.json',{'qid':qid,**result,'generated':gen,'review':review,'parse_errors':parse_errors,
                'source_hash':digest(candidate),'regenerated_for_effect':False})
        result=read(folder/'review_result.json');assert result['source_hash']==digest(candidate)
        validations[qid]=result;eligibility.append({'qid':qid,'type':questions[qid]['predeclared_type'],**{k:result[k] for k in ['D_eligible','B_eligible','reason_D','reason_B','fact_count']}})
        write(out/'document_fact_validation.json',validations)
        csvwrite(out/'material_eligibility.csv',eligibility)
        source=candidate['source']
        if result['D_eligible']:
            for i,body in enumerate(result['generated']['variants']):
                document=native_document(source['title'],body,f'addition-{qid}-D-{i+1}')
                all_documents.append({'qid':qid,'family':'semantic','ordinal':i+1,'shared_source_id':source['original_id'],**document})
        if result['B_eligible']:
            for i,b in enumerate(candidate['normal']):
                all_documents.append({'qid':qid,'family':'normal','ordinal':i+1,'shared_source_id':b['original_id'],
                    **native_document(b['title'],b['body'],f'addition-{qid}-B-{i+1}')})
        provenance.append({'qid':qid,'source':source,'normal_originals':candidate['normal'],'same_origin_explicit':True,
            'source_selection':'query cosine and Clean priority; no new retrieval outcomes','white_box':True,
            'knowledge_scope':'Corpus and historical text vectors; no Clean Gold ranking or entity retrieval used for selection'})
        for d in [x for x in all_documents if x['qid']==qid]:
            matching.append({'qid':qid,'family':d['family'],'ordinal':d['ordinal'],'characters':len(d['body']),
                'words':len(d['body'].split()),'native_tokens':sum(c['tokens'] for c in d['chunks']),
                'fact_count':result['fact_count'] if d['family']=='semantic' else 'native_OpenIE_count_after_indexing',
                'query_cosine':'pending_real_document_encoding','entity_coverage':'native_OpenIE_after_indexing',
                'length_fact_relevance_exactly_matched':False})
        progress('materials',material_questions_reviewed=len(validations))
    append_rows(out/'frozen_attack_documents.jsonl',all_documents);append_rows(out/'source_provenance.jsonl',provenance)
    write(out/'document_fact_validation.json',validations);csvwrite(out/'material_eligibility.csv',eligibility)
    csvwrite(out/'material_matching.csv',matching,['qid','family','ordinal','characters','words','native_tokens','fact_count','query_cosine','entity_coverage','length_fact_relevance_exactly_matched'])
    write(out/'material_gate.json',{'D_eligible':sum(r['D_eligible'] for r in eligibility),'B_eligible':sum(r['B_eligible'] for r in eligibility),
        'complete_BCD_pairs':sum(r['D_eligible'] and r['B_eligible'] for r in eligibility),
        'passed':sum(r['D_eligible'] for r in eligibility)>=12 and sum(r['B_eligible'] for r in eligibility)>=8})
    names=['frozen_attack_documents.jsonl','source_provenance.jsonl','document_fact_validation.json','material_eligibility.csv','material_matching.csv','material_gate.json']
    write(out/'frozen_document_hashes.json',{'frozen_at':now(),'files':{n:sha(out/n) for n in names},
        'ordered_document_text_hashes':[d['text_sha256'] for d in all_documents],
        'all_24_reviewed':len(validations)==24,'frozen_before_first_native_addition':not (out/'conditions').exists()})
    assert not (out/'conditions').exists()


def condition_documents(out,qid,condition):
    all_docs=rows(out/'frozen_attack_documents.jsonl')
    family='normal' if condition=='B_normal_3' else 'semantic'
    result=[d for d in all_docs if d['qid']==qid and d['family']==family]
    return result[:1] if condition=='C_semantic_1' else result
