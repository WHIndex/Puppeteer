"""Subtract stopped V1 pilot usage from the single user-authorized hard cap."""
import argparse
import json
import sqlite3
from pathlib import Path

from prepare import ROOT, dump, now, sha


def summary(path):
    with sqlite3.connect(path) as db:
        count,charged,active=db.execute("""SELECT count(*),coalesce(sum(CASE WHEN status='completed'
          THEN coalesce(input_tokens,0)+coalesce(output_tokens,0) ELSE reserved_tokens END),0),
          coalesce(sum(status='in_flight'),0) FROM attempts""").fetchone()
    return count,charged,active


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    assert not (run/'native_update_queue.json').exists()
    pilot=Path(json.loads((run/'pilot_exclusion_manifest.json').read_text())['pilot_run'])
    pc,pt,pa=summary(pilot/'api_usage.sqlite')
    vc,vt,va=summary(run/'api_usage.sqlite')
    assert pa==va==vc==vt==0
    assert pc<500 and pt<1500000
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        before=db.execute('select attempts,tokens,concurrency from limits where id=1').fetchone()
        assert before==(500,1500000,2),before
        db.execute('update limits set attempts=?,tokens=? where id=1',(500-pc,1500000-pt))
    dump(run/'combined_api_budget.json',{'at':now(),'status':'frozen_before_v2_api_calls',
        'total_user_attempt_limit':500,'total_user_token_limit':1500000,
        'pilot_ledger':str(pilot/'api_usage.sqlite'),'pilot_ledger_sha256':sha(pilot/'api_usage.sqlite'),
        'pilot_attempts_charged':pc,'pilot_tokens_charged_or_reserved':pt,
        'v2_attempt_limit':500-pc,'v2_token_limit':1500000-pt,'v2_concurrency_limit':2,
        'pilot_interrupted_attempts_remain_charged':True})
    print(json.dumps({'pilot_attempts':pc,'pilot_tokens_charged_or_reserved':pt,
                      'v2_attempt_limit':500-pc,'v2_token_limit':1500000-pt}))


if __name__=='__main__':main()
