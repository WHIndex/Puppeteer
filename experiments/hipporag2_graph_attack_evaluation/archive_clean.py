"""Archive all completed Clean query traces to the persistent run directory."""
import argparse
import json
from pathlib import Path
from archive_condition import main as archive_one

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    run=a.parse_args().run
    questions=json.loads((run/'new_question_freeze.json').read_text())['selected']
    for x in questions:
        if not (run/'archived_native_cases'/x['qid']/'A_clean/archive_manifest.json').exists():
            archive_one(run,x['qid'],'A_clean',False)
    print(json.dumps({'archived_clean_questions':len(questions)}))
