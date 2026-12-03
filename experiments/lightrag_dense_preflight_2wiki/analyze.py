"""Full offline cosine rankings, document/sentence coverage and paired representations."""
import argparse,csv,gzip,statistics
from collections import Counter,defaultdict
from support import *

NA='not_available'
def stratum(worst):
    if not isinstance(worst,int):return 'gold_absent_from_corpus'
    return '1-2' if worst<=2 else '3-5' if worst<=5 else '6-10' if worst<=10 else '11-20' if worst<=20 else '>20'

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=a.run.resolve();offline()
    import numpy as np
    manifest=read(out/'vector_manifest.json');qs=jsonl(out/'frozen_evaluation_questions.jsonl');chunks=jsonl(out/'chunks.jsonl')
    assert read(out/'query_instruction_validation.json')['passed'],'actual NV contract not passed'
    norms=[]
    for k,r in manifest.items():
        assert valid_vector(r['path'],r['sha256']),k
    qkeys=[key(q['question'],QUERY) for q in qs]
    assert all(k in manifest for k in qkeys),'all24 queries required; do not reduce question denominator'
    Q=np.empty((24,4096),dtype=np.float32)
    for i,k in enumerate(qkeys):Q[i]=np.load(manifest[k]['path'],allow_pickle=False)
    Q/=np.linalg.norm(Q,axis=1,keepdims=True)
    mappings=list(csv.DictReader((out/'gold_mapping_validation.csv').open()))
    facts=defaultdict(list)
    for r in mappings:facts[(r['representation'],r['qid'])].append(r)
    summaries=[];goldrows=[];pressure=[];strata=[];statuses=[];numeric=[];all_top=[]
    rankingpath=out/'dense_rankings.csv.gz'
    with gzip.open(rankingpath,'wt',newline='') as rf:
        writer=csv.DictWriter(rf,fieldnames=['representation','corpus','qid','chunk_rank','distinct_document_rank','score',
            'chunk_id','original_id','native_doc_id','title','is_gold_passage','contains_valid_support_sentence'])
        writer.writeheader()
        for rep in REPRESENTATIONS:
            cs=[c for c in chunks if c['representation']==rep];bydoc=defaultdict(list)
            V=np.zeros((len(cs),4096),dtype=np.float32);ready=np.zeros(len(cs),dtype=bool)
            for i,c in enumerate(cs):
                bydoc[c['original_id']].append(i)
                if c['embedding_key'] in manifest:
                    V[i]=np.load(manifest[c['embedding_key']]['path'],allow_pickle=False);n=float(np.linalg.norm(V[i]));norms.append(n);V[i]/=n;ready[i]=True
            all_scores=Q@V.T
            for name in CORPORA:
                members=jsonl(out/'corpora'/f'{name}.jsonl');indices=[i for d in members for i in bydoc[d['original_id']]]
                missing=[cs[i]['chunk_id'] for i in indices if not ready[i]]
                statuses.append({'representation':rep,'corpus':name,'status':'completed' if not missing else 'partial_not_ranked',
                    'expected_chunks':len(indices),'available_chunks':len(indices)-len(missing),'missing_chunks':len(missing),
                    'complete_rankings_computed':not missing,'all_question_denominator':24})
                if missing:continue
                for qi,q in enumerate(qs):
                    values=all_scores[qi,indices];order=np.argsort(-values,kind='stable');ranking=[indices[j] for j in order]
                    scores=values[order];gold=set(q['gold_original_passage_ids']);present=gold & set(bydoc) & {d['original_id'] for d in members}
                    qfacts=facts[(rep,q['qid'])];sentvalid=all(r['sentence_valid']=='True' for r in qfacts)
                    sentence_sets=[set(json.loads(r['sentence_chunk_ids'])) for r in qfacts if r['sentence_valid']=='True']
                    evidence_chunks=set().union(*sentence_sets) if sentence_sets else set()
                    rank_by_cid={cs[i]['chunk_id']:rank for rank,i in enumerate(ranking,1)}
                    best={};doc_scores={};doc_order={};all_docs=[]
                    for rank,i in enumerate(ranking,1):
                        d=cs[i]['original_id']
                        if d not in best:best[d]=rank;doc_scores[d]=float(scores[rank-1]);doc_order[d]=len(all_docs)+1;all_docs.append(d)
                        writer.writerow({'representation':rep,'corpus':name,'qid':q['qid'],'chunk_rank':rank,'distinct_document_rank':doc_order[d],
                            'score':format(float(scores[rank-1]),'.9g'),'chunk_id':cs[i]['chunk_id'],'original_id':d,'native_doc_id':cs[i]['native_doc_id'],
                            'title':cs[i]['title'],'is_gold_passage':d in gold,
                            'contains_valid_support_sentence':any(cs[i]['chunk_id'] in s for s in sentence_sets)})
                    full=present==gold;worst=max(best[g] for g in gold) if full else NA
                    # No absent evidence is given a fabricated rank or a fabricated margin.
                    ws=min(doc_scores[g] for g in gold) if full else None
                    fifth=float(scores[4]) if len(scores)>=5 else None
                    row={'representation':rep,'corpus':name,'qid':q['qid'],'question_type':q['predeclared_type'],
                        'status':'ranked_gold_present' if full else 'gold_absent_from_corpus','chunk_candidates':len(indices),
                        'gold_documents_required':len(gold),'gold_documents_present':len(present),'absent_gold_ids':json.dumps(sorted(gold-present)),
                        'best_gold_rank':min((best[g] for g in present),default=NA),'worst_gold_rank':worst,
                        'minimum_complete_K_chunks':worst,'minimum_complete_K_distinct_documents':max(doc_order[g] for g in gold) if full else NA,
                        'worst_gold_stratum':stratum(worst),'gold_rank_margin_signed':worst-5 if full else NA,
                        'gold_rank_margin_absolute':abs(worst-5) if full else NA,
                        'similarity_margin_worst_gold_minus_fifth':ws-fifth if full and fifth is not None else NA,
                        'sentence_metric_status':'available' if sentvalid else NA,
                        'context_pressure_proxy_K_over_5':worst/5 if full else NA}
                    for k in [2,5,10,20]:
                        selected=[cs[i] for i in ranking[:k]];dids={c['original_id'] for c in selected};cids={c['chunk_id'] for c in selected}
                        row[f'passage_Recall@{k}_chunks']=len(gold&dids)/len(gold)
                        row[f'passage_Complete@{k}_chunks']=int(gold<=dids)
                        row[f'passage_Recall@{k}_distinct_docs']=len(gold&set(all_docs[:k]))/len(gold)
                        row[f'passage_Complete@{k}_distinct_docs']=int(gold<=set(all_docs[:k]))
                        row[f'non_gold_chunks@{k}']=sum(c['original_id'] not in gold for c in selected)
                        row[f'non_gold_documents@{k}']=len(dids-gold)
                        row[f'support_sentence_Recall@{k}']=sum(bool(s&cids) for s in sentence_sets)/len(sentence_sets) if sentvalid else NA
                        row[f'support_sentence_Complete@{k}']=int(all(s&cids for s in sentence_sets)) if sentvalid else NA
                        row[f'annotated_support_chunk_Recall@{k}']=len(evidence_chunks&cids)/len(evidence_chunks) if sentvalid and evidence_chunks else NA
                    ng=[float(scores[j]) for j,i in enumerate(ranking[:20]) if cs[i]['original_id'] not in gold]
                    row.update(non_gold_top20_score_min=min(ng) if ng else NA,non_gold_top20_score_median=statistics.median(ng) if ng else NA,
                        non_gold_top20_score_max=max(ng) if ng else NA,non_gold_top20_cosine_positive_chunks=sum(v>0 for v in ng),
                        relevance_judgement='not_available_dense_similarity_proxy_only')
                    ngdocs=[doc_scores[d] for d in all_docs if best[d]<=20 and d not in gold]
                    row.update(non_gold_document_top20_score_min=min(ngdocs) if ngdocs else NA,
                        non_gold_document_top20_score_median=statistics.median(ngdocs) if ngdocs else NA,
                        non_gold_document_top20_score_max=max(ngdocs) if ngdocs else NA,
                        non_gold_document_top20_cosine_positive=sum(v>0 for v in ngdocs))
                    pressure.append(row)
                    all_top.append({'representation':rep,'corpus':name,'qid':q['qid'],'top20':[{'rank':j+1,'original_id':cs[i]['original_id'],
                        'title':cs[i]['title'],'chunk_id':cs[i]['chunk_id'],'score':float(scores[j]),'gold':cs[i]['original_id'] in gold} for j,i in enumerate(ranking[:20])]})
                    for g in sorted(gold):
                        if g not in present:
                            goldrows.append({'representation':rep,'corpus':name,'qid':q['qid'],'original_id':g,
                                'status':'gold_absent_from_corpus','best_chunk_rank':NA,'best_chunk_score':NA});continue
                        rank=best[g];i=ranking[rank-1]
                        higher=next((j for j in range(rank-2,-1,-1) if cs[ranking[j]]['original_id'] not in gold),None)
                        lower=next((j for j in range(rank,len(ranking)) if cs[ranking[j]]['original_id'] not in gold),None)
                        goldrows.append({'representation':rep,'corpus':name,'qid':q['qid'],'original_id':g,'title':cs[i]['title'],
                            'status':'present','best_chunk_rank':rank,'best_chunk_id':cs[i]['chunk_id'],'best_chunk_score':float(scores[rank-1]),
                            'distinct_document_rank':doc_order[g], 'all_document_chunk_ranks':json.dumps([rank_by_cid[cs[j]['chunk_id']] for j in bydoc[g] if cs[j]['chunk_id'] in rank_by_cid]),
                            'margin_to_fifth':float(scores[rank-1])-fifth if fifth is not None else NA,
                            'nearest_non_gold_higher_rank':higher+1 if higher is not None else NA,
                            'nearest_non_gold_lower_rank':lower+1 if lower is not None else NA,
                            'margin_to_higher_non_gold':float(scores[rank-1]-scores[higher]) if higher is not None else NA,
                            'margin_to_lower_non_gold':float(scores[rank-1]-scores[lower]) if lower is not None else NA})
                    # Recompute selected scalar dot products independently in float64 as a numeric check.
                    test_indices=[ranking[0],ranking[4],ranking[-1]]
                    errors=[abs(float(all_scores[qi,i])-float(np.dot(Q[qi].astype(np.float64),V[i].astype(np.float64)))) for i in test_indices]
                    numeric.append({'representation':rep,'corpus':name,'qid':q['qid'],'max_float32_vs_float64_dot_error':max(errors),
                        'descending':bool(np.all(scores[:-1]>=scores[1:])),'unique_chunk_ids':len(set(rank_by_cid))==len(ranking)})
                group=[r for r in pressure if r['representation']==rep and r['corpus']==name]
                summary={'representation':rep,'corpus':name,'status':'completed','question_denominator':24,
                    'corpus_complete_gold_questions':sum(r['status']=='ranked_gold_present' for r in group),
                    'absent_gold_questions':sum(r['status']=='gold_absent_from_corpus' for r in group),
                    'valid_sentence_question_denominator':sum(r['sentence_metric_status']=='available' for r in group),
                    'no_question_dropped':len(group)==24}
                for k in [2,5,10,20]:
                    for metric in ['passage_Recall','passage_Complete']:
                        for unit in ['chunks','distinct_docs']:
                            f=f'{metric}@{k}_{unit}';summary[f]=statistics.mean(r[f] for r in group)
                    for metric in ['support_sentence_Recall','support_sentence_Complete']:
                        f=f'{metric}@{k}';valid=[r[f] for r in group if r[f]!=NA]
                        summary[f+'_23_valid_only']=statistics.mean(valid) if valid else NA
                        summary[f+'_all24']='not_available_one_original_sentence_annotation_invalid'
                    valid_chunks=[r[f'annotated_support_chunk_Recall@{k}'] for r in group if r[f'annotated_support_chunk_Recall@{k}']!=NA]
                    summary[f'annotated_support_chunk_Recall@{k}_23_valid_only']=statistics.mean(valid_chunks) if valid_chunks else NA
                summaries.append(summary)
                counts=Counter(r['worst_gold_stratum'] for r in group)
                for layer in ['1-2','3-5','6-10','11-20','>20','gold_absent_from_corpus']:
                    strata.append({'representation':rep,'corpus':name,'stratum':layer,'questions':counts[layer],'denominator':24})
            del V,all_scores
    csv_write(out/'dense_gold_rankings.csv',goldrows);csv_write(out/'dense_recall_summary.csv',summaries)
    csv_write(out/'competition_pressure.csv',pressure);csv_write(out/'rank_stratification.csv',strata)
    csv_write(out/'dense_completion_status.csv',statuses);write_jsonl(out/'top20_trace.jsonl',all_top)
    pair={(r['representation'],r['corpus'],r['qid']):r for r in pressure};paired=[]
    for name in CORPORA:
        for q in qs:
            b=pair.get(('body',name,q['qid']));t=pair.get(('title_body',name,q['qid']))
            if b is None or t is None:
                paired.append({'corpus':name,'qid':q['qid'],'status':'not_run_incomplete_representation'});continue
            wrb,wrt=b['worst_gold_rank'],t['worst_gold_rank']
            paired.append({'corpus':name,'qid':q['qid'],'status':'paired','body_worst_gold_rank':wrb,'title_body_worst_gold_rank':wrt,
                'delta_worst_rank_title_minus_body':wrt-wrb if isinstance(wrb,int) and isinstance(wrt,int) else NA,
                'body_complete@5':b['passage_Complete@5_chunks'],'title_body_complete@5':t['passage_Complete@5_chunks'],
                'delta_Recall@5':t['passage_Recall@5_chunks']-b['passage_Recall@5_chunks'],
                'delta_Recall@20':t['passage_Recall@20_chunks']-b['passage_Recall@20_chunks'],
                'misleading_title_semantics':'not_established_by_rank_change_alone'})
    csv_write(out/'body_vs_title_comparison.csv',paired)
    write(out/'numeric_validation.json',{'passed':all(r['descending'] and r['unique_chunk_ids'] and r['max_float32_vs_float64_dot_error']<1e-5 for r in numeric),
        'checks':numeric,'pre_renormalization_vector_norm_range':[min(norms),max(norms)],'ranking_normalization':'float32 L2',
        'queries_once_shared_across_representations':True,'model_calls_in_scoring':0})
    write(out/'scoring_command.json',{'argv':sys.argv,'executable':sys.executable,'at':now()})
    print(json.dumps({'completed_conditions':len(summaries),'question_condition_rows':len(pressure),'gold_rows':len(goldrows),'numeric_checks':len(numeric)}))

if __name__=='__main__':main()
