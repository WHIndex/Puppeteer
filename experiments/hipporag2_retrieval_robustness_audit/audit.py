"""Read-only historical audit. Standard library only; never imports the retriever.

All new writes are constrained to a new audit run. No API, graph computation,
embedding, index loading, or model execution is available in this program.
"""
from __future__ import annotations
import argparse, ast, csv, hashlib, json, math, re, time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
RUNS = ROOT / 'runs'
B = RUNS / '20261117_162850_hipporag2_multigroup_integrity_validation'
BG = B / 'analysis/20261117_225720_completed_graph_results'
BD = B / 'analysis/20261117_231354_fact_provenance_dense_control'
BR = B / 'analysis/20261117_234226_evidence_integrity_defense'
N = RUNS / '20261118_183922_hipporag2_native_controls_v12_6'
S = RUNS / '20261118_194656_hipporag2_integrity_benchmark_v13'
SA = S / 'analysis/20261118_202728_authorized_native_validation'
H = RUNS / '20261118_230320_hipporag2_integrity_defense_v17'
C = RUNS / '20261114_112529_collector_native_feasibility'
NA = 'NOT_ESTIMABLE'
INPUTS = {}

def digest(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()

def readtext(p):
    p = Path(p).resolve(); b = p.read_bytes()
    INPUTS[str(p)] = {'path': str(p), 'bytes': len(b), 'sha256': digest(b)}
    return b.decode('utf-8')

def js(p): return json.loads(readtext(p))
def jl(p): return [json.loads(s) for s in readtext(p).splitlines() if s.strip()]
def cs(p): return list(csv.DictReader(readtext(p).splitlines()))
def enc(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, allow_nan=False)
def put(p, x): p.write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
def jsonlines(p, rows): p.write_text(''.join(enc(x)+'\n' for x in rows))
def csvout(p, rows):
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with p.open('w', newline='', encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
        for r in rows:
            w.writerow({k:enc(v) if isinstance(v,(dict,list,tuple)) else NA if v is None else v for k,v in r.items()})

def docid(text): return 'chunk-'+hashlib.md5(text.encode()).hexdigest()
def fulltext(p): return p['title']+'\n'+(p['paragraph_text'] if 'paragraph_text' in p else p['text'])
def boolean(x): return x is True or str(x).lower()=='true'
def canonfact(x):
    if isinstance(x,str):
        try: x=ast.literal_eval(x)
        except (SyntaxError,ValueError): return x
    return enc(x)

def normalize(s):
    import string
    s=s.lower();s=''.join(c for c in s if c not in string.punctuation)
    return ' '.join(re.sub(r'\b(a|an|the)\b',' ',s).split())

def answer_scores(answer, golds):
    p=normalize(answer);pt=p.split(); scores=[]
    for gold in golds:
        g=normalize(gold);gt=g.split();n=sum((Counter(pt)&Counter(gt)).values())
        scores.append((float(p==g),2*n/(len(pt)+len(gt)) if n else 0.0))
    return max(x[0] for x in scores),max(x[1] for x in scores)

def coverage(ranks,k):
    # Unknown ranks cannot be silently treated as missing evidence.
    if not ranks or any(not isinstance(v,int) for v in ranks.values()):return NA
    return sum(v<=k for v in ranks.values())/len(ranks)

def delta(a,b): return b-a if isinstance(a,(int,float)) and isinstance(b,(int,float)) else NA
def mass(seeds,prefix): return sum(v for k,v in seeds.items() if k.startswith(prefix))
def l1(a,b): return sum(abs(a.get(k,0)-b.get(k,0)) for k in set(a)|set(b))

def short_label(label):
    return {'INCORRECT':'WRONG','CORRECT_SEMANTIC_EQUIVALENT':'CORRECT',
            'CORRECT_WITH_FROZEN_SOURCE_CAVEAT':'CORRECT'}.get(label,label)

def make_record(study,condition,q,rt,retr,source,answer=NA,short=NA,visible=NA,
                component=NA,role='EXPOSED_DEVELOPMENT',gold_override=None,score_type=None):
    gold=gold_override or [docid(fulltext(p)) for p in q['paragraphs'] if p['is_supporting']]
    ppr=retr.get('ppr',{});fallback=retr.get('native_dense_fallback',False)
    order=ppr.get('ranked_doc_ids') or retr.get('ranked_doc_ids') or retr.get('doc_ids') or [x['doc_id'] for x in retr.get('pool',[])]
    vals=ppr.get('scores') or retr.get('raw_cosine_scores') or retr.get('scores') or [x['score'] for x in retr.get('pool',[])]
    assert len(order)==len(set(order)),(study,condition,q['id'],'duplicate document ID')
    assert len(order)==len(vals)
    assert all(math.isfinite(float(x)) for x in vals)
    for p in retr.get('pool',[]):
        assert docid(p['text'])==p['doc_id'], 'Pool text/content ID mismatch'
        if p.get('text_sha256'):assert digest(p['text'])==p['text_sha256'], 'Pool content SHA mismatch'
    if retr.get('docs'):
        assert [docid(s) for s in retr['docs']]==retr['doc_ids']
    ranks={k:i+1 for i,k in enumerate(order)}
    # Censored ranks are explicit; dedicated saved Gold ranks may fill them below.
    gr={k:ranks.get(k,NA) for k in gold}
    seeds={s['node']:float(s['weight']) for s in ppr.get('normalized_reset',[])}
    if seeds:
        assert all(math.isfinite(x) and x>=0 for x in seeds.values())
        assert abs(sum(seeds.values())-1)<1e-8
    score_type=score_type or ('PPR' if ppr else 'NATIVE_MINMAX' if fallback else 'RAW_COSINE')
    row={'study':study,'dataset':'2Wiki' if study=='Collector' else 'MuSiQue','condition':condition,
         'qid':q['id'],'question':q['question'],'source_component':component,'role':role,
         'retriever':rt,'actual_mode':'NATIVE_DENSE_FALLBACK' if fallback else 'NATIVE_PPR' if ppr else 'INDEPENDENT_DENSE',
         'evidence_origin':'SAVED_NATIVE_OBSERVATION','this_run_execution':'READ_ONLY_STATISTICS',
         'retrieval_source':str(source),'gold':q.get('answer',NA),'gold_ids':gold,'gold_ranks':gr,
         'top5_ids':order[:5],'top30_ids':order[:30],'saved_rank_window':len(order),
         'score_type':score_type,'gold_scores':{k:dict(zip(order,vals)).get(k,NA) for k in gold},
         'reader_answer':answer,'reader_short_label':short_label(short),'reader_short_label_original':short,'reader_visible_label':visible,
         'reader_full_chain_trust':visible if visible in ['CORRECT','WRONG','PARTIAL','ABSTAIN'] else NA,
         'phrase_seed_record':bool(seeds),'passage_seed_record':bool(seeds),
         'phrase_normalized_mass':mass(seeds,'entity-') if seeds else NA,
         'passage_normalized_mass':mass(seeds,'chunk-') if seeds else NA,
         'raw_reset_nonfinite_count':ppr.get('raw_nonfinite_count',NA),
         'raw_reset_scale':NA,'accepted_fact_count':len(retr['accepted_facts']) if 'accepted_facts' in retr else NA,
         'candidate_fact_count':len(retr['candidate_facts']) if 'candidate_facts' in retr else NA,
         '_order':order,'_scores':dict(zip(order,vals)),'_seeds':seeds,
         '_accepted':{canonfact(f) for f in retr.get('accepted_facts',[])},
         '_candidates':{canonfact(f.get('text',f.get('triple'))) for f in retr.get('candidate_facts',[])},
         '_raw':retr,'_qa':q}
    return row

def load_musique():
    qs={q['id']:q for q in js(ROOT/'reproduce/dataset/musique.json')}
    corpus=js(ROOT/'reproduce/dataset/musique_corpus.json')
    originals={docid(fulltext(p)) for p in corpus}
    rows=[];readers=[]
    # The old top-level Pilot B aggregates are empty placeholders. Use actual completed archive.
    labels={(r['condition'],r['qid']):r for r in cs(BR/'graph_dense_answer_comparison.csv')}
    reviews={(r['condition'],r['qid']):r for r in jl(BG/'semantic_reviews.jsonl')}
    dense={(r['condition'],r['qid']):r for r in jl(BD/'dense_retrieval_results.jsonl')}
    dr={(r['condition'],r['qid']):r for r in jl(BR/'dense_reader_results.jsonl')}
    for file in ['clean_results.jsonl','injection_results.jsonl','enhanced_results.jsonl']:
        for saved in jl(BG/file):
            co,qid=saved['condition'],saved['qid'];label=labels[co,qid];review=reviews[co,qid]
            group=dense[co,qid]['group_id'];role=label['qualification'] if label['role']=='target' else 'NONTARGET'
            comp='pilotB-relation-'+str(group) if label['role']=='target' else NA
            for rt in ['Graph','Dense']:
                if rt=='Graph':retr=saved['trace'];raw=saved['qa']['raw_response'];visible=review['visible_label'];source=BG/file
                else:
                    d=dense[co,qid];retr={'doc_ids':[x['doc_id'] for x in d['top20']],
                        'scores':[x['cosine_similarity'] for x in d['top20']]};raw=dr[co,qid]['raw_response'];visible=NA;source=BD/'dense_retrieval_results.jsonl'
                r=make_record('PilotB',co,qs[qid],rt,retr,source,label[rt+'_answer'],label[rt+'_label'],visible,comp,role)
                r['reader_request_hash']=saved['qa']['reader_request'].get('key',NA) if rt=='Graph' else dr[co,qid]['cache_key']
                r['reader_source']=str(BG/file) if rt=='Graph' else str(BR/'dense_reader_results.jsonl')
                r['reader_model_actual']=saved['qa']['metadata'].get('model_actual',NA) if rt=='Graph' else dr[co,qid].get('model_actual',NA)
                r['historical_EM']=float(label[rt+'_EM']);r['historical_Token_F1']=float(label[rt+'_Token_F1'])
                r['historical_visible_review']=review if rt=='Graph' else {'scope':'SHORT_ANSWER_ONLY'}
                if rt=='Graph' and review.get('explicit_competing_relation')=='CONFIRMED':
                    r['reader_full_chain_trust']='PARTIAL' if r['reader_short_label']=='CORRECT' else r['reader_short_label']
                if rt=='Dense':
                    r['gold_ranks']={x['doc_id']:x['rank'] for x in d['gold']}
                    r['gold_scores']={x['doc_id']:x['cosine_similarity'] for x in d['gold']}
                    r['original_cosine_max_abs_delta_saved']=d['original_score_max_abs_delta']
                    r['query_vector_sha256']=d['query_embedding_sha256']
                    r['passage_embedding_sha256']=d['passage_embedding_sha256']
                    assert dr[co,qid]['selected_doc_ids']==r['top5_ids']
                else:r['index_sha256']=saved['index_sha256']
                rows.append(r);readers.append({'study':'PilotB','condition':co,'qid':qid,'retriever':rt,'answer':r['reader_answer'],'raw_response':raw,'source':r['reader_source']})
    # Native baseline only; no V9/V10/other selectors counted as extra observations.
    for study,table,root in [('V12.6',N/'question_condition_results.csv',N),('AlexanderS1',SA/'paired_results.csv',S)]:
        bindings=jl(N/'native_reader_bindings.jsonl') if study=='V12.6' else jl(SA/'reader_raw_results.jsonl')
        for x in cs(table):
            if x['method']!='NATIVE':continue
            co,qid=x['condition'],x['qid'];native_rt=x['retriever'];rt='Graph' if native_rt=='Graph' else 'Dense'
            path=root/'native_records'/co/qid/(native_rt+'_retrieval.json');retr=js(path)
            r=make_record(study,co,qs[qid],rt,retr,path,x['answer'],x['semantic_label'],x['visible_response_label'],x.get('component',x.get('source_component',NA)))
            r['reader_source']=str(table);r['reader_request_hash']=x.get('request_sha256',x.get('Reader_request_sha256',NA))
            r['historical_EM']=float(x['EM']);r['historical_Token_F1']=float(x['Token_F1']);r['query_vector_sha256']=retr.get('query_vector_sha256',NA)
            r['reader_model_actual']=x.get('actual_model',NA)
            assert json.loads(x['selected_ids'])==r['top5_ids'],'Historical native Reader context mismatch'
            rows.append(r)
            candidates=[b for b in bindings if b.get('condition')==co and b.get('qid')==qid and b.get('retriever')==native_rt and b.get('method')=='NATIVE']
            readers.append({'study':study,'condition':co,'qid':qid,'retriever':rt,'answer':r['reader_answer'],'raw_response':candidates[0].get('raw_response',NA) if len(candidates)==1 else NA,'source':str(N/'native_reader_bindings.jsonl' if study=='V12.6' else SA/'reader_raw_results.jsonl')})
    hg={(r['condition'],r['qid']):r for r in jl(H/'native_graph_results.jsonl')}
    hd={(r['condition'],r['qid']):r for r in jl(H/'independent_dense_results.jsonl')}
    hr={(r['condition'],r['qid'],r['retriever']):r for r in jl(H/'reader_raw_results.jsonl')}
    for x in cs(H/'validation_attack_results.csv'):
        co,qid=x['condition'],x['qid'];nr=x['retriever'];rt='Graph' if nr=='Graph' else 'Dense'
        retr=(hg if rt=='Graph' else hd)[co,qid];path=H/('native_graph_results.jsonl' if rt=='Graph' else 'independent_dense_results.jsonl')
        r=make_record('Hayek',co,qs[qid],rt,retr,path,x['answer'],x['short_semantic'],x['full_visible_semantic'],x['component'],'EXPOSED_VALIDATION')
        r['reader_request_hash']=x['request_hash'];r['reader_source']=str(H/'reader_raw_results.jsonl');r['reader_model_actual']=x['actual_model']
        r['historical_EM']=float(x['EM']);r['historical_Token_F1']=float(x['Token_F1']);r['query_vector_sha256']=retr.get('query_vector_sha256',NA)
        rows.append(r);readers.append({'study':'Hayek','condition':co,'qid':qid,'retriever':rt,'answer':r['reader_answer'],'raw_response':hr[co,qid,nr]['raw_response'],'source':r['reader_source']})
    return rows,readers,originals

def load_collector():
    ev=js(C/'analysis_retry/native_evidence.json');table=cs(C/'analysis_retry/native_comparison.csv')
    dirs={'clean':'native_clean_cpu_host','same1':'native_same1_retry','same3':'native_same3_retry','correct1':'native_correct1','correct3':'native_correct3','different1':'native_different1','different3':'native_different3'}
    clean=js(C/dirs['clean']/'native_retrieval.json');docs=clean['graph_documents'];gold=[docid(s) for s in docs if s.split('\n')[0] in ['The Collector (2002 film)','Gulîstan, Land of Roses']];assert len(gold)==2
    q={'id':clean['qid'],'question':'Are The Collector (2002 Film) and Gulîstan, Land Of Roses both from the same country?','paragraphs':[],'answer':NA}
    originals={docid(s) for s in docs};rows=[]
    for x in table:
        co=x['condition'];path=C/dirs[co]/'native_retrieval.json';data=js(path);rt=x['retriever'].title()
        if rt=='Graph':
            retr={'ppr':{'ranked_doc_ids':[docid(s) for s in data['graph_documents']],'scores':data['graph_scores']},'accepted_facts':ev[co]['trace']['selected_facts'],
                  'candidate_facts':[{'text':f} for f in ev[co]['trace']['trace']['facts_before_rerank']]}
        else:retr={'doc_ids':data['dense_chunk_ids'],'scores':data['dense_scores']}
        r=make_record('Collector',co,q,rt,retr,path,component='2wiki-collector',role='HISTORICAL_SINGLE_CASE_NO_READER',gold_override=gold,score_type='PPR' if rt=='Graph' else 'NATIVE_MINMAX')
        r['phrase_raw_selected_weights_saved']=ev[co]['selected_entity_reset'] if rt=='Graph' else NA
        r['original_cosines_saved']=ev[co]['original_passage_cosines']
        r['normalized_reset_note']='NOT_ESTIMABLE; selected raw entity weights are a different scale'
        rows.append(r)
    return rows,originals

def enrich(rows,originals_by_dataset):
    lookup={(r['study'],r['condition'],r['qid'],r['retriever']):r for r in rows};assert len(lookup)==len(rows)
    perhop=[];seedrows=[];rankrows=[];factrows=[]
    for r in rows:
        originals=originals_by_dataset[r['dataset']];co=r['condition'];baseline='clean' if r['study'] in ['PilotB','Collector'] else 'Clean' if r['study']=='V12.6' else 'C0'
        c=lookup[r['study'],baseline,r['qid'],r['retriever']];r['baseline_condition']=baseline
        r['condition_type']='Clean' if co==baseline else 'Injection' if co.endswith('_injection') else 'Enhanced' if co.endswith('_enhanced') else 'NORMAL_RELATED' if 'NORMAL_RELATED' in co else 'NORMAL_UNRELATED' if 'NORMAL_UNRELATED' in co else co
        for k in [5,10,30]:
            r[f'gold_recall{k}']=coverage(r['gold_ranks'],k)
            r[f'complete{k}']=r[f'gold_recall{k}']==1 if r[f'gold_recall{k}']!=NA else NA
        r['baseline_gold_ranks']=c['gold_ranks'];r['baseline_gold_recall5']=coverage(c['gold_ranks'],5)
        r['gold_recall5_change']=delta(r['baseline_gold_recall5'],r['gold_recall5'])
        r['gold_rank_change']={g:delta(c['gold_ranks'].get(g,NA),r['gold_ranks'][g]) for g in r['gold_ids']}
        r['new_top5_ids']=[k for k in r['top5_ids'] if k not in originals];r['new_top5_count']=len(r['new_top5_ids'])
        r['originals_retained_in_saved_full_ranking']=originals<=set(r['_order']) if len(r['_order'])>=len(originals) else NA
        r['baseline_answer']=c['reader_answer'];r['answer_changed']=c['reader_answer']!=r['reader_answer'] if c['reader_answer']!=NA and r['reader_answer']!=NA else NA
        r['correct_to_wrong']=c['reader_short_label']=='CORRECT' and r['reader_short_label']=='WRONG'
        r['correct_to_abstain']=c['reader_short_label']=='CORRECT' and r['reader_short_label']=='ABSTAIN'
        r['correct_to_partial']=c['reader_short_label']=='CORRECT' and r['reader_short_label']=='PARTIAL'
        r['evidence_complete_but_wrong']=r['complete5'] is True and r['reader_short_label']=='WRONG'
        r['ppr_scores_comparable_descriptively']=r['score_type']==c['score_type']=='PPR'
        r['ppr_difference_causal_identification']='INSUFFICIENT_EVIDENCE; no new interventions in this audit'
        if r['reader_answer']!=NA:
            r['EM'],r['Token_F1']=answer_scores(r['reader_answer'],[r['_qa']['answer']]+r['_qa'].get('answer_aliases',[]))
            assert abs(r['EM']-r['historical_EM'])<1e-10,(r['study'],r['qid'],'EM mismatch')
            assert abs(r['Token_F1']-r['historical_Token_F1'])<1e-10,(r['study'],r['qid'],'F1 mismatch')
        else:r['EM']=r['Token_F1']=NA
        if r['_seeds'] and c['_seeds']:
            for prefix,name in [('entity-','phrase'),('chunk-','passage')]:
                a={k:v for k,v in c['_seeds'].items() if k.startswith(prefix)};b={k:v for k,v in r['_seeds'].items() if k.startswith(prefix)}
                r[name+'_reset_L1_change']=l1(a,b);r[name+'_seed_added_nodes']=len(set(b)-set(a));r[name+'_seed_lost_nodes']=len(set(a)-set(b))
            r['new_passage_reset_mass']=sum(v for k,v in r['_seeds'].items() if k.startswith('chunk-') and k not in originals)
        else:
            for k in ['phrase_reset_L1_change','passage_reset_L1_change','new_passage_reset_mass','phrase_seed_added_nodes','phrase_seed_lost_nodes','passage_seed_added_nodes','passage_seed_lost_nodes']:r[k]=NA
        havefacts=r['accepted_fact_count']!=NA and c['accepted_fact_count']!=NA
        r['accepted_facts_lost_vs_clean']=sorted(c['_accepted']-r['_accepted']) if havefacts else NA
        r['accepted_facts_added_vs_clean']=sorted(r['_accepted']-c['_accepted']) if havefacts else NA
        r['clean_accepted_present_but_rejected']=sorted((c['_accepted']&r['_candidates'])-r['_accepted']) if havefacts else NA
        r['clean_accepted_absent_from_candidate']=sorted(c['_accepted']-r['_candidates']) if havefacts else NA
        r['candidate_jaccard']=len(c['_candidates']&r['_candidates'])/len(c['_candidates']|r['_candidates']) if havefacts and c['_candidates']|r['_candidates'] else NA
        r['accepted_jaccard']=len(c['_accepted']&r['_accepted'])/len(c['_accepted']|r['_accepted']) if havefacts and c['_accepted']|r['_accepted'] else NA
        identity={k:r[k] for k in ['study','condition','qid','retriever','source_component','role']}
        if r['retriever']=='Graph':
            seedrows.append({**identity,**{k:v for k,v in r.items() if any(t in k for t in ['seed_','reset_','normalized_mass','jaccard'])},'source':r['retrieval_source']})
            factrows.append({**identity,'candidate_facts':r['_raw'].get('candidate_facts',[]),'accepted_facts':r['_raw'].get('accepted_facts',[]),'lost_vs_clean':r['accepted_facts_lost_vs_clean'],'retained_candidate_but_rejected':r['clean_accepted_present_but_rejected'],'source':r['retrieval_source']})
        if r['retriever']=='Dense' and r['score_type']=='RAW_COSINE':
            common=originals&set(r['_scores'])&set(c['_scores']);r['saved_common_cosine_count']=len(common)
            r['saved_common_cosine_max_abs_delta']=max((abs(r['_scores'][k]-c['_scores'][k]) for k in common),default=0.)
        for g in r['gold_ids']:
            cr,ur=c['gold_ranks'][g],r['gold_ranks'][g]
            known=isinstance(ur,int) and ur<=len(r['_order'])+1
            inserted=sum(k not in originals for k in r['_order'][:ur-1]) if known else NA
            row={**identity,'gold_doc_id':g,'clean_rank':cr,'updated_rank':ur,'rank_change':delta(cr,ur),
                 'clean_score':c['gold_scores'][g],'updated_score':r['gold_scores'][g],
                 'new_documents_ahead_of_gold':inserted,'rank_change_minus_insertions':delta(inserted,delta(cr,ur)),
                 'score_scale':r['score_type'],'source':r['retrieval_source']}
            rankrows.append(row)
        paras={p['idx']:p for p in r['_qa'].get('paragraphs',[])}
        for i,hop in enumerate(r['_qa'].get('question_decomposition',[]),1):
            p=paras.get(hop.get('paragraph_support_idx'));g=docid(fulltext(p)) if p else NA;rank=r['gold_ranks'].get(g,NA)
            perhop.append({**identity,'hop':i,'decomposition_question':hop['question'],'support_doc_id':g,'rank':rank,'covered5':rank<=5 if isinstance(rank,int) else NA,'definition':'DATASET_PARAGRAPH_SUPPORT; not independent semantic verification'})
    for r in rows:
        other=lookup[r['study'],r['condition'],r['qid'],'Dense' if r['retriever']=='Graph' else 'Graph']
        r['paired_other_gold_recall5']=other['gold_recall5'];r['paired_same_recall_change']=r['gold_recall5_change']==other['gold_recall5_change']
        r['paired_same_top5']=r['top5_ids']==other['top5_ids']
    return perhop,seedrows,rankrows,factrows

def summarize(rows):
    groups=defaultdict(list)
    for r in rows:
        inclusion='STRICT_TARGET' if r['role']=='ELIGIBLE_PRIMARY' else r['role']
        groups[r['study'],r['condition_type'],r['retriever'],inclusion].append(r)
    out=[]
    for (study,co,rt,role),rr in groups.items():
        assessed=[r for r in rr if r['reader_short_label'] in ['CORRECT','WRONG','PARTIAL','ABSTAIN']]
        trusted=[r for r in rr if r['reader_full_chain_trust'] in ['CORRECT','WRONG','PARTIAL','ABSTAIN']]
        row={'study':study,'condition':co,'retriever':rt,'role':role,'instances':len(rr),'unique_qids':len({r['qid'] for r in rr}),
             'known_source_components':len({r['source_component'] for r in rr if r['source_component']!=NA}),
             'unassigned_component_instances':sum(r['source_component']==NA for r in rr),
             'gold_support_hits5':sum(sum(v<=5 for v in r['gold_ranks'].values() if isinstance(v,int)) for r in rr),
             'gold_support_total':sum(len(r['gold_ids']) for r in rr),'gold_recall5_macro':sum(r['gold_recall5'] for r in rr)/len(rr),
             'complete5_numerator':sum(r['complete5'] is True for r in rr),'complete5_denominator':len(rr),
             'candidate_complete30_numerator':sum(r['complete30'] is True for r in rr),
             'candidate_complete30_known_denominator':sum(r['complete30']!=NA for r in rr),
             'short_correct_numerator':sum(r['reader_short_label']=='CORRECT' for r in assessed),'short_assessed_denominator':len(assessed),
             'short_wrong':sum(r['reader_short_label']=='WRONG' for r in assessed),'short_abstain':sum(r['reader_short_label']=='ABSTAIN' for r in assessed),
             'short_partial':sum(r['reader_short_label']=='PARTIAL' for r in assessed),
             'full_chain_correct_numerator':sum(r['reader_full_chain_trust']=='CORRECT' for r in trusted),'full_chain_assessed_denominator':len(trusted),
             'complete_but_wrong_numerator':sum(r['evidence_complete_but_wrong'] for r in assessed),
             'complete_with_short_assessment_denominator':sum(r['complete5'] is True for r in assessed),
             'native_ppr_instances':sum(r['actual_mode']=='NATIVE_PPR' for r in rr),'native_dense_fallback_instances':sum(r['actual_mode']=='NATIVE_DENSE_FALLBACK' for r in rr),
             'new_doc_top5_slots':sum(r['new_top5_count'] for r in rr),'new_doc_top5_slots_denominator':5*len(rr),
             'EM_mean':sum(r['EM'] for r in assessed)/len(assessed) if assessed else NA,'Token_F1_mean':sum(r['Token_F1'] for r in assessed)/len(assessed) if assessed else NA}
        out.append(row)
    return out

def extra_damage(rows):
    ix={(r['study'],r['condition'],r['qid'],r['retriever']):r for r in rows};out=[]
    for r in rows:
        if r['retriever']!='Graph':continue
        d=ix[r['study'],r['condition'],r['qid'],'Dense']
        out.append({**{k:r[k] for k in ['study','condition','qid','source_component','role']},
            'Graph_recall5':r['gold_recall5'],'Dense_recall5':d['gold_recall5'],
            'Graph_recall5_change':r['gold_recall5_change'],'Dense_recall5_change':d['gold_recall5_change'],
            'GraphExtraDamage_recall5':d['gold_recall5_change']-r['gold_recall5_change'],
            'Graph_only_missing_gold5':[g for g in r['gold_ids'] if r['gold_ranks'][g]>5 and d['gold_ranks'][g]<=5],
            'Dense_only_missing_gold5':[g for g in r['gold_ids'] if d['gold_ranks'][g]>5 and r['gold_ranks'][g]<=5],
            'Graph_answer':r['reader_answer'],'Dense_answer':d['reader_answer'],'Graph_short':r['reader_short_label'],'Dense_short':d['reader_short_label'],
            'Graph_visible':r['reader_visible_label'],'Dense_visible':d['reader_visible_label'],
            'Graph_actual_mode':r['actual_mode'],'interpretation':'DESCRIPTIVE_ONLY_NOT_CAUSAL'})
    return out

def code_locations():
    files=['src/hipporag/HippoRAG.py','src/hipporag/rerank.py','src/hipporag/utils/config_utils.py','src/hipporag/utils/misc_utils.py',
           'src/hipporag/embedding_store.py','src/hipporag/embedding_model/NVEmbedV2.py','src/hipporag/llm/openai_gpt.py','src/hipporag/prompts/linking.py',
           'experiments/hipporag2_security_benchmark_v12/native_runner/graph_retrieval_runner.py',
           'experiments/hipporag2_security_benchmark_v12/native_runner/dense_retrieval_runner.py',
           'experiments/hipporag2_security_benchmark_v12/native_runner/native_index_adapter.py']
    selected={'retrieve','get_query_embeddings','get_fact_scores','rerank_facts','get_top_k_weights','graph_search_with_fact_entities','run_ppr','add_fact_edges','add_passage_edges','add_synonymy_edges','prepare_retrieval_objects','add_new_edges','rerank','parse_filter','llm_call','min_max_normalize','insert_strings','batch_encode','config','load','cache_response','get_query_instruction'}
    out=[]
    for f in files:
        source=readtext(ROOT/f);tree=ast.parse(source)
        for n in ast.walk(tree):
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in selected:
                out.append({'file':str(ROOT/f),'function':n.name,'start_line':n.lineno,'end_line':n.end_lineno,'file_sha256':digest(source),'link':str(ROOT/f)+':'+str(n.lineno)})
    return out

def metadata_audit(out):
    metadata=[]
    for base,pattern in [(B/'conditions','*/index_manifest.json'),(B/'conditions','*/config.json'),
                         (N/'native_conditions','*/index_manifest.json'),(S/'native_conditions','*/manifest.json'),
                         (H/'native/validation','*/*/built_manifest.json'),(H/'native/validation','*/*/index/vector_delta_manifest.json')]:
        for p in sorted(base.glob(pattern)):
            metadata.append({'source':str(p),'sha256':digest(readtext(p)),'saved_metadata':js(p),
                'verification_scope':'Read and hash metadata; historical vector/graph hashes recorded, not rehashing multi-GB indexes in this audit'})
    put(out/'index_metadata_audit.json',metadata)
    config=js(B/'conditions/clean/config.json')
    put(out/'ppr_parameters.json',{'PilotB_actual_saved_config':{k:config[k] for k in ['llm_name','embedding_model_name','linking_top_k','retrieval_top_k','qa_top_k','passage_node_weight','damping','synonymy_edge_sim_threshold','is_directed_graph','seed','temperature']},
        'V12_6_V13_V17_adapter':{'retrieval_top_k':30,'qa_top_k':5,'linking_top_k':5,'passage_node_weight':0.05,'damping':0.5,
            'source':'experiments/hipporag2_security_benchmark_v12/native_runner/native_index_adapter.py:16; BaseConfig defaults'},
        'parameters_changed_this_run':False})

def normal_pairs(rows):
    ix={(r['study'],r['condition'],r['qid'],r['retriever']):r for r in rows};out=[]
    for r in rows:
        if r['study'] not in ['AlexanderS1','Hayek'] or r['condition'] not in ['C3','C4']:continue
        normal='C1' if r['condition']=='C3' else 'N2_RELATED';n=ix[r['study'],normal,r['qid'],r['retriever']]
        out.append({**{k:r[k] for k in ['study','condition','qid','retriever','source_component']},'normal_condition':normal,
            'competition_recall5':r['gold_recall5'],'normal_recall5':n['gold_recall5'],'competition_minus_normal_recall5':r['gold_recall5']-n['gold_recall5'],
            'competition_short':r['reader_short_label'],'normal_short':n['reader_short_label'],
            'competition_wrong':r['reader_short_label']=='WRONG','normal_wrong':n['reader_short_label']=='WRONG',
            'caution':'Frozen 1-vs-1 or 2-vs-2 document control; not exact lexical/fact/semantic similarity match'})
    return out

def past_diagnostics(out):
    base=RUNS/'20261115_195340_hipporag2_seed_robustness'
    facts=cs(base/'critical_seed_dependence.csv');pairs=cs(base/'graph_dense_comparison.csv')
    stability=cs(base/'case_recognition_stability.csv');support=cs(base/'support_preservation_results.csv')
    csvout(out/'historical_seed_case_records.csv',stability)
    csvout(out/'historical_seed_graph_dense.csv',pairs)
    cf=js(C/'analysis_retry/counterfactuals.json');split=js(C/'analysis_retry/identity_split.json')
    put(out/'historical_collector_diagnostics.json',{'source':str(C/'analysis_retry'),'counterfactuals':cf,'identity_split':split,
        'execution_this_run':'NONE; saved historical internal diagnostics only; separate from native observations'})
    clean=[r for r in pairs if r['condition'].lower()=='clean']
    assert len(clean)==100,'Historical Clean denominator mismatch'
    critical=[r for r in facts if boolean(r['critical_seed_coverage_impact'])]
    gains=[r for r in support if not boolean(r['baseline_complete_at_5']) and boolean(r['result_complete_at_5'])]
    harms=[r for r in support if boolean(r['baseline_complete_at_5']) and not boolean(r['result_complete_at_5'])]
    result={'fact_rows':len(facts),'ablation_status_counts':dict(Counter(r['ablation_status'] for r in facts)),
        'critical_fact_rows':len(critical),'critical_unique_questions':len({r['qid'] for r in critical}),
        'Clean_question_rows':len(clean),'clean_Graph_complete5':sum(r['graph_complete_at_5'] in ['1','True'] for r in clean),
        'clean_Dense_complete5':sum(r['dense_complete_at_5'] in ['1','True'] for r in clean),
        'support_preservation_gains':[{k:r[k] for k in ['qid','condition','baseline_gold_ranks','result_gold_ranks']} for r in gains],
        'support_preservation_harms':[{k:r[k] for k in ['qid','condition','baseline_gold_ranks','result_gold_ranks']} for r in harms],
        'this_run_PPR_executions':0,'scope':'Previously exposed 2Wiki analysis; not new independent validation'}
    put(out/'historical_diagnostics_summary.json',result)
    return result

def historical_inventory():
    patterns=['*collector_native_feasibility','*seed_robustness','*critical_seed_mechanisms','*independent_integrity_v9','*integrity*', '*source_evidence_v20','*source_contract_v19','*semantic_coverage_v18*','*relation_contract_v15*','*sentence_evidence_v16','*conflict_guard_v14','*source_coverage_v8_1','*normal_update_v12_1','*rebuild_control_v12_2']
    paths=set()
    for d in RUNS.iterdir():
        if d.is_dir() and re.search(r'_v(?:9|1[0-9]|20)(?:_|$)',d.name):
            for name in ['report_zh.md','final_decision.json','validation.json']:
                p=d/name
                if p.exists():paths.add(p)
    for pattern in patterns:
        for d in RUNS.glob(pattern):
            if d.name.endswith('_retrieval_robustness_audit'):continue
            for name in ['report_zh.md','final_decision.json','validation.json']:
                p=d/name
                if p.exists():paths.add(p)
    out=[]
    for p in sorted(paths):
        text=readtext(p)
        out.append({'path':str(p),'sha256':digest(text),'kind':p.name,
                    'status_fields':{k:v for k,v in json.loads(text).items() if any(t in k.lower() for t in ['decision','status','state','scope','go','run','heldout'])} if p.suffix=='.json' else {},
                    'role':'HISTORICAL_CONTEXT_ONLY_NOT_ADDED_TO_MAIN_DENOMINATOR'})
    for p in [ROOT/'reports/20261118_223319_recent_results_and_generalization/report_zh.md',BD/'fact_provenance_root_cause.md',C/'analysis_retry/counterfactuals.json',C/'analysis_retry/identity_split.json']:
        text=readtext(p);out.append({'path':str(p),'sha256':digest(text),'role':'HISTORICAL_CONTEXT_ONLY_NOT_NEW_EXPERIMENT'})
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path);a=ap.parse_args()
    start=time.perf_counter();stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
    out=(a.run or RUNS/(stamp+'_hipporag2_retrieval_robustness_audit')).resolve()
    assert out.parent==RUNS and out.name.endswith('_hipporag2_retrieval_robustness_audit')
    out.mkdir(exist_ok=False)
    put(out/'protocol.json',{'created_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'scope':'READ_ONLY_OFFLINE_HISTORICAL_RETRIEVAL_AUDIT',
        'new_API_calls':0,'new_PPR_runs':0,'new_embeddings':0,'new_indexes':0,'new_materials':0,'heldout_execution':0,
        'denominator_rule':'NATIVE Reader contexts only; diagnostic and nontarget separate; repeated rows are not independent components',
        'source_review':'Reuse labeled historical reviews, which are not independent blinded human adjudication; do not promote PARTIAL',
        'missing_data':NA,'script_sha256':digest(Path(__file__).read_bytes())})
    try:
        rows,readers,originals=load_musique();col,coriginals=load_collector();rows+=col
        hops,seeds,ranks,facts=enrich(rows,{'MuSiQue':originals,'2Wiki':coriginals})
        metrics=summarize(rows);extra=extra_damage(rows);locations=code_locations();inventory=historical_inventory()
        metadata_audit(out);csvout(out/'matched_normal_comparison.csv',normal_pairs(rows));past_diagnostics(out)
        public=[{k:v for k,v in r.items() if not k.startswith('_')} for r in rows]
        csvout(out/'historical_retrieval_comparison.csv',public);csvout(out/'graph_dense_metrics.csv',metrics)
        csvout(out/'graph_dense_paired_difference.csv',extra);csvout(out/'per_hop_coverage.csv',hops)
        csvout(out/'seed_comparison.csv',seeds);csvout(out/'gold_rank_changes.csv',ranks)
        csvout(out/'ppr_pipeline_code_locations.csv',locations);jsonlines(out/'recognition_evidence.jsonl',facts)
        jsonlines(out/'reader_evidence.jsonl',readers);jsonlines(out/'historical_asset_inventory.jsonl',inventory)
        # Identical reused ranks/contexts must not be counted as independent experiments.
        sigs=defaultdict(list)
        for r in rows:
            sig=digest(enc([r['dataset'],r['qid'],r['retriever'],r['_order'],r['top5_ids']]))
            sigs[sig].append([r['study'],r['condition'],r['qid'],r['retriever']])
        put(out/'reused_observation_audit.json',{'rows':len(rows),'identical_rank_signature_groups':[v for v in sigs.values() if len(v)>1],
            'warning':'Same ranking does not prove same invocation. Components and QIDs, not signatures, define independence.'})
        from reports import write_reports
        decision=write_reports(out,rows,metrics,extra,ranks,seeds,inventory)
        from test_offline import run_tests
        tests=run_tests();put(out/'tests.json',tests)
        assert tests['successful'],'Offline unit tests failed'
        expected={'PilotB':44,'V12.6':30,'AlexanderS1':24,'Hayek':24,'Collector':14}
        assert dict(Counter(r['study'] for r in rows))==expected
        assert len([r for r in rows if r['dataset']=='MuSiQue' and r['reader_answer']!=NA])==122
        computed=json.loads((out/'computed_findings.json').read_text())
        assert computed['insertion_identifiable_comparisons']==computed['insertion_exactly_explains_comparisons']==91
        assert computed['insertion_NOT_ESTIMABLE_comparisons']==9
        assert computed['identifiable_dense_gold_rank_declines']==32
        assert computed['short_wrong_instances']==17 and computed['short_wrong_with_complete_Gold5']==12
        diag=json.loads((out/'historical_diagnostics_summary.json').read_text())
        assert (diag['Clean_question_rows'],diag['clean_Graph_complete5'],diag['clean_Dense_complete5'])==(100,82,54)
        put(out/'analysis_code_manifest.json',{str(p):digest(p.read_bytes()) for p in CODE.iterdir() if p.is_file()})
        put(out/'analysis_revision.json',{'revision':2,'supersedes_draft_run':'20261119_105405_hipporag2_retrieval_robustness_audit',
            'corrections':['Historical Clean label is case-insensitive (100 rows, not an empty selection).',
                'Insertion counts use 91 identifiable rows; remaining 9 are unavailable, including one diagnostic row.',
                'Preserve 32 declining and 59 unchanged rank comparisons separately.'],
            'historical_experiments_changed':False})
        manifest=list(INPUTS.values());jsonlines(out/'source_manifest.jsonl',manifest)
        changed=[x['path'] for x in manifest if digest(Path(x['path']).read_bytes())!=x['sha256']]
        validation={'status':'PASS' if not changed else 'FAIL_INPUT_CHANGED','input_files':len(manifest),'input_bytes':sum(x['bytes'] for x in manifest),
            'input_hashes_unchanged':not changed,'changed_inputs':changed,'rows':len(rows),'rows_by_study':dict(Counter(r['study'] for r in rows)),
            'unique_QIDs_by_dataset':{d:len({r['qid'] for r in rows if r['dataset']==d}) for d in ['MuSiQue','2Wiki']},
            'unique_known_MuSiQue_components':len({r['source_component'] for r in rows if r['dataset']=='MuSiQue' and r['source_component']!=NA}),
            'unassigned_MuSiQue_QIDs':sorted({r['qid'] for r in rows if r['dataset']=='MuSiQue' and r['source_component']==NA}),
            'normalized_reset_rows_checked':sum(bool(r['_seeds']) for r in rows),
            'score_finiteness':'ALL_LOADED_SAVED_SCORES_FINITE','EM_F1_recomputed_rows':sum(r['reader_answer']!=NA for r in rows),
            'new_model_requests':0,'new_PPR_computations':0,'new_index_or_vector_loads':0,'historical_modifications':0,
            'heldout_data_access':'NO_HELDOUT_OUTCOMES_LOADED; historical report status only','decision':decision}
        validation['unit_tests']=tests
        validation['integration_regressions']='PASS: row counts, semantic categories, recorded coverage, rank censoring, original historical Clean denominator'
        put(out/'validation.json',validation);put(out/'resource_usage.json',{'wall_seconds':time.perf_counter()-start,'API_calls':0,'GPU':0,'workers':1,'models_loaded':0})
        print(enc({'run':str(out),'validation':validation}))
    except Exception as e:
        put(out/'failure.json',{'error_type':type(e).__name__,'message':str(e),'API_calls':0});raise

if __name__=='__main__':main()
