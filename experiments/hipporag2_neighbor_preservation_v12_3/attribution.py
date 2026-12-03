"""Three-factor exact signed-score contrasts from saved rankings; no re-execution."""
import argparse
from pathlib import Path
import itertools
import numpy as np
import pyarrow.parquet as pq
from shared import c


def contrasts(values):
    result={}
    for mask in range(8):
        out=np.zeros_like(values[0])
        for subset in range(8):
            if subset & mask == subset:
                out += (-1)**((mask.bit_count()-subset.bit_count()))*values[subset]
        result[mask]=out
    return result


def analyze(run):
    protocol=c.read(run/'protocol.json');qa={q['id']:q for q in c.read(c.QA)}
    old_ids=set(pq.read_table(c.CLEAN/c.MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id'])['hash_id'].to_pylist())
    labels={0:'BASELINE',1:'GAIN',2:'LOSS',3:'GAIN_x_LOSS',4:'RESET',5:'GAIN_x_RESET',6:'LOSS_x_RESET',7:'GAIN_x_LOSS_x_RESET'}
    graph_bits={'G00_CLEAN_EXPANDED':0,'G10_NEIGHBOR_FLOOR':1,'G01_LOSSES_ONLY':2,'G11_NATIVE_UPDATED':3}
    goldrows,summary=[],[];max_error=0
    for condition in protocol['conditions']:
        for question in protocol['development_queries']:
            qid=question['qid'];saved=c.read(run/'rankings'/condition/(qid+'.json'))
            docids=sorted(saved[0]['ranked_doc_ids']);idx={k:i for i,k in enumerate(docids)}
            values={}
            for record in saved:
                assert set(record['ranked_doc_ids'])==set(docids) and len(record['ranked_doc_ids'])==len(docids)
                byid=dict(zip(record['ranked_doc_ids'],record['scores']))
                vector=np.array([byid[k] for k in docids])
                assert np.isfinite(vector).all() and (vector>=0).all()
                bits=graph_bits[record['variant']] + (4 if record['reset']=='FROZEN_UPDATED_RESET' else 0)
                assert bits not in values
                values[bits]=vector
            assert set(values)==set(range(8))
            delta=contrasts(values)
            err=float(np.max(abs(sum(delta.values())-values[7])));max_error=max(max_error,err);assert err<1e-12
            gold=[c.docid(c.text(p)) for p in qa[qid]['paragraphs'] if p['is_supporting']]
            oldmask=np.array([k in old_ids for k in docids])
            assert sum(oldmask)==len(old_ids) and np.max(abs(values[0][~oldmask]))<1e-12
            for mask in range(8):
                summary.append({'condition':condition,'qid':qid,'term':labels[mask],
                    'old_passage_L1_of_signed_effect':float(abs(delta[mask][oldmask]).sum()),
                    'max_old_passage_absolute_effect':float(abs(delta[mask][oldmask]).max()),
                    'signed_gold_score_change_sum':sum(float(delta[mask][idx[g]]) for g in gold),
                    'not_additive_magnitude':True})
                for g in gold:
                    goldrows.append({'condition':condition,'qid':qid,'doc_id':g,'term':labels[mask],
                        'signed_PPR_contrast':float(delta[mask][idx[g]]),'native_updated_PPR':float(values[7][idx[g]]),
                        'interpretation':'Exact contrast among offline graph/reset states; not native document-addition causal estimate.'})
    c.csvout(run/'factorial_signed_effects.csv',summary)
    c.csvout(run/'gold_ppr_factorial_attribution.csv',goldrows)
    c.put(run/'factorial_validation.json',{'status':'PASS','sets':4,'states_per_set':8,
        'all_saved_rankings_unique_complete_finite':True,'max_reconstruction_error':max_error,
        'interpretation':'Signed contrasts add; their absolute L1 magnitudes do not. Diagrams with isolated new nodes are diagnostic.'})
    print({'sets':4,'states':32,'max_reconstruction_error':max_error})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);analyze(p.parse_args().run.resolve())
