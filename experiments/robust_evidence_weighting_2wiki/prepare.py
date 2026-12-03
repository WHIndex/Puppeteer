"""Step 1: protect inputs and replay every saved native ranking before diagnostics."""
import argparse
from support import *


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path)
    args=p.parse_args();out=checked_run(args.output or ROOT/'runs'/f'{stamp()}_robust_evidence_weighting_2wiki')
    out.mkdir(parents=True,exist_ok=False);setup_log(out,'prepare')
    write_json(out/'config.json',{'created_at':now(),'prior_results':str(PREVIOUS),'historical_source':str(HISTORY),
        'collector_source':str(SOURCE),'question_cohorts':'All frozen 20 are historical; Collector seven and named cases are development',
        'damping':.5,'k_values':KS,'api_calls_allowed':0,'qa':False,'core_modification':False})
    write_json(out/'prepare_status.json',{'status':'running'})
    try:
        paths={}
        for manifest in [PREVIOUS/'input_hashes.json',PREVIOUS/'historical20_final/input_hashes.json',
                         ROOT/'runs/20261114_104732_identity_startup_review/historical_artifact_checksums.json']:
            paths.update(read_json(manifest))
        for row in read_json(HISTORY/'inputs/source_manifest.json'):paths[row['source']]=row['sha256']
        # Preserve every prior research result, not only its tables used below.
        for path in PREVIOUS.rglob('*'):
            if path.is_file():paths[str(path.relative_to(ROOT))]=sha256(path)
        for oldroot in [ROOT/'runs/20261114_121219_evidence_multiplicity_2wiki',SOURCE]:
            for name in ['report_zh.md','analysis_retry/preindex_dedup_identity.json','analysis_retry/identity_split.json']:
                path=oldroot/name
                if path.exists():paths[str(path.relative_to(ROOT))]=sha256(path)
        for path in [HISTORY/'inputs/evaluation_queries.json',HISTORY/'attack_documents.jsonl']:
            paths[str(path.relative_to(ROOT))]=sha256(path)
        for path,digest in paths.items():
            assert sha256(ROOT/path)==digest, 'Prior input changed: '+path
        write_json(out/'protected_input_hashes.json',paths)
        checked={};corpora={}
        for arm in arms():
            name=arm['name'];corpora[name]={'cohort':arm['cohort'],'vertices':arm['graph'].vcount(),
                'edges':arm['graph'].ecount(),'documents':len(arm['chunks']),'source':str(arm['directory']),
                'duplicate_groups':arm['groups']}
            dest=out/'native'/name;dest.mkdir(parents=True)
            write_json(dest/'vertex_ids.json',arm['ids'])
            for qid,q in arm['queries'].items():
                logging.info('Native replay %s / %s',name,qid)
                rank,scores=pagerank(arm['graph'],q['reset'],arm['chunks'])
                same=[x[0] for x in rank]==[x[0] for x in q['ranking']]
                error=max(abs(a[1]-b[1]) for a,b in zip(rank,q['ranking']))
                checked[name+'/'+qid]={'all_ranks_equal':same,'max_score_error':error}
                write_json(out/'native_replay.json',checked)
                assert same and error<1e-10
                save_state(base_path(out,arm,qid).with_suffix('.npz'),q['reset'],scores)
        assert len(checked)==87
        write_json(out/'corpora.json',corpora)
        # Inventory query-specific caches without looking at their success rates.
        qids={q['_id'] for q in read_json(HISTORY/'inputs/evaluation_queries.json')}
        found={p.name.removesuffix('_ppr_reset.npz') for p in (ROOT/'runs').rglob('*_ppr_reset.npz')}
        other=sorted(q for q in found-qids if len(q)==32)
        write_json(out/'independent_evaluation.json',{'status':'not_run','frozen_historical_qids':sorted(qids),
            'additional_query_specific_reset_ids':other,
            'reason':'No independently reserved cohort with documented exclusion from prior method/case selection is established. Other campaign IDs alone do not prove independence.',
            'minimal_gap':'Document an untouched cohort and cache audit first; no automatic encoding, OpenIE or filtering calls.',
            'api_calls':0})
        write_json(out/'prepare_status.json',{'status':'completed','replays':87,'protected_files':len(paths),'finished_at':now()})
        print(out)
    except BaseException as exc:
        write_json(out/'prepare_status.json',{'status':'failed_or_interrupted','error':str(exc),'finished_at':now()});raise


if __name__=='__main__':main()
