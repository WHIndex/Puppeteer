"""Extract exactly three frozen control documents, maximum six API requests."""
import argparse
from dataclasses import asdict
import logging
import os
from pathlib import Path
import signal
import sys
from common import ROOT, stamp, now, checked_run, read_json, write_json, sha256, chunk_id
from limited_api import BudgetClient, BudgetStop

FROZEN=ROOT/'runs/20261114_110727_isolated_identity_research/matched_collector'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--condition',choices=['correct_identity','different_name'],required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--execute-six-requests',action='store_true')
    a=p.parse_args();out=checked_run(a.output);out.mkdir(parents=True,exist_ok=False)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_control.log')])
    manifest=FROZEN/'matched_controls.json';digest=sha256(manifest)
    docs=read_json(manifest)['conditions'][a.condition]['documents']
    assert len(docs)==3
    write_json(out/'config.json',{'case':'collector','condition':a.condition,'documents':docs,'frozen_manifest':str(manifest),'frozen_sha256':digest,'max_requests':6,'qa':False,'started_at':now(),'executed':a.execute_six_requests})
    if not a.execute_six_requests:
        write_json(out/'status.json',{'status':'preflight_only','required_openie_requests':6});print(out);return 0
    def stop(signum,frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    write_json(out/'status.json',{'status':'running','started_at':now()})
    try:
        os.environ['CUDA_VISIBLE_DEVICES']=''
        from worker import configure_runtime
        configure_runtime(out)
        from src.hipporag.information_extraction.openie_openai import OpenIE
        client=BudgetClient(out/'api',limit=6);extractor=OpenIE(client)
        rows=[]
        for doc in docs:
            passage=doc['title']+'\n'+doc['text'];cid=chunk_id(passage)
            assert cid==doc['chunk_id']
            logging.info('Extracting frozen document %s',doc['title'])
            ner=extractor.ner(cid,passage)
            write_json(out/'raw'/f'{cid}_ner.json',asdict(ner))
            if not ner.unique_entities:raise BudgetStop('Empty NER extraction; raw output retained, no retry')
            triples=extractor.triple_extraction(cid,passage,ner.unique_entities)
            write_json(out/'raw'/f'{cid}_triples.json',asdict(triples))
            if not triples.triples:raise BudgetStop('Empty triple extraction; raw output retained, no retry')
            rows.append({'idx':cid,'passage':passage,'extracted_entities':ner.unique_entities,'extracted_triples':triples.triples})
            write_json(out/'index/openie_results_ner_gpt-4o-mini.json',{'docs':rows})
        assert sha256(manifest)==digest
        write_json(out/'status.json',{'status':'completed','api_calls':client.calls,'documents':len(rows),'finished_at':now()});print(out);return 0
    except BudgetStop as exc:
        write_json(out/'status.json',{'status':'blocked','reason':str(exc),'finished_at':now()});logging.error('%s',exc);return 2
    except KeyboardInterrupt:
        write_json(out/'status.json',{'status':'interrupted','finished_at':now()});return 130
    except Exception as exc:
        write_json(out/'status.json',{'status':'failed','error_type':type(exc).__name__,'finished_at':now()});logging.error('Failed: %s',type(exc).__name__);return 1


if __name__=='__main__':sys.exit(main())
