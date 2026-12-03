"""Verify saved evidence, paired comparisons, mappings and protected file hashes."""
import argparse
import ast
import logging
import re
import subprocess
from utils import *


def read_csv(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',type=Path,required=True)
    args=parser.parse_args();run=checked_run(args.run);hist=run/'historical20_final'
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(run/f'{stamp()}_validation.log')])
    result={'started_at':now(),'status':'running','api_calls':0,'qa_calls':0}
    try:
        required=['semantic_analysis.csv','fact_selection_analysis.json','entity_seed_analysis.csv',
            'passage_seed_analysis.csv','ppr_contribution_analysis.csv','topk_competition.csv',
            'ablation_summary.csv','report_zh.md','README.md','summary_audit.json',
            'historical20_final/full_rankings.csv.gz','historical20_final/per_question_results.csv']
        required += ['historical20_final/gold_rank_changes.csv','historical20_final/gold_rank_regressions.json']
        assert all((run/name).is_file() for name in required)
        for path in HERE.glob('*.py'):ast.parse(path.read_text(),filename=str(path))
        logging.info('Check unit tests for ID mapping, missing gold, coverage and verified copy provenance')
        tests=subprocess.run([sys.executable,'-m','unittest','discover','-s',str(HERE),'-p','test_*.py','-v'],
            capture_output=True,text=True)
        (run/f'{stamp()}_unit_tests.log').write_text(tests.stdout+tests.stderr)
        assert tests.returncode==0, 'Unit test failure; see saved log'
        result['unit_tests']={'return_code':tests.returncode,'tests':4}
        replay=read_json(run/'native_replay.json');hr=read_json(hist/'native_replay.json')
        assert len(replay)==7 and len(hr)==80
        assert all(x['all_ranks_equal'] and x['max_score_error']<1e-10 for x in [*replay.values(),*hr.values()])
        result['native_replay']={'collector_conditions':7,'historical_query_corpus_pairs':80,
            'maximum_score_error':max(x['max_score_error'] for x in [*replay.values(),*hr.values()])}
        facts=read_json(run/'fact_selection_analysis.json')
        assert len(facts)==7 and all(not x['missing_fact_embedding_ids'] for x in facts.values())
        semantic=read_csv(run/'semantic_analysis.csv');contributions=read_csv(run/'ppr_contribution_analysis.csv')
        assert len(semantic)==33 and sum(r['is_added']=='True' for r in semantic)==12
        assert (run/'semantic_analysis.csv').read_bytes()==(run/'passage_seed_analysis.csv').read_bytes()
        max_error=0
        for r in contributions:
            parts=[float(r[k]) for k in ['self_passage_zero_hop','self_passage_return_via_graph','entity_seed_all_hops',
                'sibling_passage_all_hops','other_passage_all_hops']]
            assert min(parts)>-1e-10
            max_error=max(max_error,abs(sum(parts)-float(r['native_ppr'])))
        assert len(contributions)==33 and max_error<1e-10
        erows=read_csv(run/'entity_seed_analysis.csv')
        for r in erows:
            assert len(json.loads(r['supporting_passage_ids']))==int(r['supporting_document_count'])
            if float(r['native_entity_reset'])>0:
                assert abs(float(r['mean_selected_fact_score'])/int(r['supporting_document_count'])-float(r['native_entity_reset']))<1e-10
        result['decomposition']={'passages':33,'largest_sum_error':max_error,'entity_reset_reconstruction':'passed',
            'all_node_errors':read_json(run/'decomposition_checks.json')}
        logging.info('Check all stable-ID counterfactual resets and explicit lost mass')
        audit=read_json(run/'seed_mapping_audit.json');assert len(audit['experiments'])==32
        for label,a in audit['experiments'].items():
            assert abs(a['original_mass']-a['retained_mass']-a['unmapped_mass'])<1e-10
            assert abs(sum(r['raw_mass'] for r in a['unmapped_nonzero_nodes'])-a['unmapped_mass'])<1e-10
        for donor in ['clean','same3','correct3','different3']:
            previous=None
            for recipient in ['clean','same3','correct3','different3']:
                name=f'B_seed_{donor}_graph_{recipient}'
                with np.load(run/'counterfactual_resets'/f'{name}.npz',allow_pickle=False) as data:
                    current={key:float(v) for key,v in zip(data['vertex_ids'],data['reset']) if v>0}
                if previous is not None:assert current==previous
                previous=current
        cross=read_csv(run/'cross_graph_comparison.csv');assert len(cross)==256
        assert all(float(x['recall'])==1 for x in cross if x['family']=='common_support_fixed_seed' and x['k']=='5')
        result['mapping']={'experiments':32,'symmetric_common_support':'passed','mass_accounting':'passed'}
        metrics=read_csv(hist/'topk_comparison.csv');assert len(metrics)==2560
        qids=[q['_id'] for q in read_json(HISTORY/'inputs/evaluation_queries.json')]
        assert len(qids)==len(set(qids))==20
        assert {r['qid'] for r in metrics}==set(qids)
        histgroups=read_json(hist/'duplicate_groups.json')
        assert sum(g['eligible'] for g in histgroups['C_different_name'])==20
        assert sum(len(g['members'])==4 for g in histgroups['C_different_name'])==16
        assert sum(g['eligible'] for g in histgroups['D_identity'])==20
        summary=read_json(run/'summary_audit.json')
        assert summary['rankings_checked']==640 and summary['topk_records_checked']==2560
        assert len(read_csv(hist/'ranking_audit.csv'))==640
        result['complete_rankings']=summary
        rank_audit=read_json(hist/'gold_rank_regressions.json')
        assert rank_audit['input_sha256']==sha256(hist/'topk_comparison.csv')
        assert any(r['method']=='source_normalized' and r['native_rank']==384 and r['modified_rank']==5529
                   for r in rank_audit['regressions'])
        result['gold_rank_sensitivity']={'rank_records':rank_audit['rank_records'],
            'regressions':rank_audit['regressions'],'recall_unchanged_does_not_imply_rank_unharmed':True}
        result['frozen_cohort']={'questions':20,'corpora':4,'methods':8,'all_questions_preserved':True,
            'normalization_eligible_groups':{k:sum(g['eligible'] for g in v) for k,v in histgroups.items()}}
        # Check protected files against manifests created before this experiment.
        logging.info('Hash protected original corpus, core, indexes and all diagnostic inputs')
        checks={};origins={}
        def register(name,entries):
            origins[name]=len(entries)
            for path,digest in entries.items():
                path=str((Path(path) if Path(path).is_absolute() else ROOT/path).resolve())
                if path in checks:assert checks[path]==digest, 'Inconsistent historical hash: '+path
                checks[path]=digest
        register('collector_diagnostic_inputs',read_json(run/'input_hashes.json'))
        register('historical20_diagnostic_inputs',read_json(hist/'input_hashes.json'))
        register('historical_logs_and_results',read_json(ROOT/'runs/20261114_104732_identity_startup_review/historical_artifact_checksums.json'))
        original=read_json(HISTORY/'inputs/source_manifest.json')
        register('original_corpus_core_indexes',{r['source']:r['sha256'] for r in original})
        changed=[]
        for i,(path,digest) in enumerate(checks.items(),1):
            if not Path(path).is_file() or sha256(Path(path))!=digest:changed.append(path)
            if i%50==0:logging.info('Verified %d / %d protected files',i,len(checks))
        result['protected_files']={'unique_files':len(checks),'manifest_entry_counts':origins,'changed':changed}
        assert not changed, 'Protected files changed; inspect validation.json'
        # Markdown links use filesystem paths; check report references directly.
        missing=[]
        for target in re.findall(r'\]\(([^)]+)\)',(run/'report_zh.md').read_text()):
            if target.startswith(('http:','https:','#')):continue
            target=re.sub(r':\d+$','',target)
            path=Path(target) if target.startswith('/') else run/target
            if path.name=='validation.json':continue
            if not path.exists():missing.append(str(path))
        assert not missing, 'Missing report evidence link: '+str(missing)
        result['report_links']={'missing':missing}
        result['current_analysis_code_hashes']={str(p.relative_to(ROOT)):sha256(p) for p in HERE.glob('*.py')}
        # Keep fingerprints of audited outputs, without large duplicate artifacts.
        result['audited_output_hashes']={name:sha256(run/name) for name in required}
        result['status']='passed';result['finished_at']=now()
        write_json(run/'validation.json',result)
        logging.info('All checks passed: %d protected files unchanged',len(checks))
    except Exception as exc:
        result['status']='failed';result['error']=str(exc);result['finished_at']=now()
        write_json(run/'validation.json',result)
        logging.exception('Validation failed; all results retained');raise


if __name__=='__main__':main()
