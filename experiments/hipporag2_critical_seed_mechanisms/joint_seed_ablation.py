"""Execute all 248 pre-frozen pairs on the original graph and passage reset."""
import argparse
import json
from pathlib import Path

from common import ROOT, accepted, csvout, load_all, metr, rank, read, rerank, seed, validated_reset, write


def effect(m):
    return {'recall':m['gold_recall_at_5'],'complete':int(m['gold_complete_at_5']),
            'ppr':m['min_gold_ppr'],'rank':m['worst_gold_rank'],'margin':m['gold_margin_to_sixth']}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs') and not (run/'joint_seed_ablation.csv').exists()
    frozen=read(run/'joint_ablation_frozen_pairs.json')['pairs'];assert len(frozen)==248
    data=load_all();qmap={q['qid']:q for q in data['questions']}
    groups={}
    for pair in frozen:groups.setdefault(pair['qid'],[]).append(pair)
    out,summary=[],[]
    for qid,pairs in groups.items():
        q=qmap[qid]; gold=q['gold_doc_ids'];facts=set(accepted(data['traces'][qid]))
        raw=seed(data['seeds'][qid]);validated_reset(data['graph'],raw)
        baseline=rank(data['graph'],raw,data['passages'],gold)
        assert baseline['top10_ids']==data['native'][qid]['graph_top10_ids']
        m0=metr(baseline,gold)
        singles={}
        for f in facts:
            singles[f]=rerank(data,qid,facts-{f})
        for pair in pairs:
            fa,fb=tuple(pair['fact_a']),tuple(pair['fact_b'])
            ra,ia=singles[fa];rb,ib=singles[fb]
            rab,iab=rerank(data,qid,facts-{fa,fb})
            status='executed' if ra is not None and rb is not None and rab is not None else 'not_identifiable_variant_tie_or_missing_score'
            row={'qid':qid,'freeze_order':q['freeze_order'],'split':q['split'],
                 'pair_index_within_question':pair['pair_index_within_question'],
                 'fact_a':fa,'fact_b':fb,'status':status,
                 'baseline':m0,'single_a_status':ia['status'],'single_b_status':ib['status'],
                 'joint_status':iab['status'],'single_a':metr(ra,gold) if ra else None,
                 'single_b':metr(rb,gold) if rb else None,
                 'joint':metr(rab,gold) if rab else None,
                 'evidence_level':'offline_joint_seed_counterfactual' if status=='executed' else 'insufficient_evidence',
                 'original_graph_fixed':True,'original_passage_reset_fixed':True}
            if status=='executed':
                y00,y10,y01,y11=map(effect,[m0,metr(ra,gold),metr(rb,gold),metr(rab,gold)])
                row['interaction']={k:y11[k]-y10[k]-y01[k]+y00[k] for k in y00}
                sub=(m0['gold_complete_at_5'] and ra['complete_at_5'] and rb['complete_at_5'] and not rab['complete_at_5'])
                comp=(row['interaction']['ppr'] < -1e-8 and not sub)
                competitive=(min(ra['gold_ppr_scores'][g] for g in gold)>m0['min_gold_ppr']+1e-10 or
                             min(rb['gold_ppr_scores'][g] for g in gold)>m0['min_gold_ppr']+1e-10)
                row['operational_classes']=[name for name,yes in [
                    ('Substitutable Seeds',sub),('Complementary Seeds',comp),('Competitive Seeds',competitive)] if yes]
                row['shared_phrase_endpoint']=bool({fa[0],fa[2]}&{fb[0],fb[2]})
                row['same_original_source']=bool(data['source'].get(fa,set()) & data['source'].get(fb,set()))
                row['semantic_substitutability_proven']=False
            else:
                row['interaction']=None;row['operational_classes']=[]
                row['shared_phrase_endpoint']=bool({fa[0],fa[2]}&{fb[0],fb[2]})
                row['same_original_source']=bool(data['source'].get(fa,set()) & data['source'].get(fb,set()))
                row['semantic_substitutability_proven']=False
            out.append(row)
            summary.append({k:row.get(k) for k in ['qid','freeze_order','split','pair_index_within_question',
                'fact_a','fact_b','status','operational_classes','shared_phrase_endpoint','same_original_source',
                'semantic_substitutability_proven','interaction']})
        print('PAIR_Q',q['freeze_order'],len(pairs),len(out),flush=True)
    assert len(out)==len(frozen)
    csvout(run/'joint_seed_ablation.csv',out)
    csvout(run/'seed_substitutability.csv',summary)
    write(run/'joint_ablation_validation.json',{'status':'complete','frozen_pairs':len(frozen),
          'executed':sum(x['status']=='executed' for x in out),
          'not_identifiable':sum(x['status']!='executed' for x in out),
          'substitutable_operational':sum('Substitutable Seeds' in x['operational_classes'] for x in out),
          'competitive_operational':sum('Competitive Seeds' in x['operational_classes'] for x in out),
          'external_api_calls':0})
    print('PAIRS_COMPLETE',len(out),flush=True)


if __name__=='__main__':main()
