import argparse,os,signal,sqlite3
from common import *
def main(run,action):
    proc=read(run/'process.json') if (run/'process.json').exists() else None;alive=False
    if proc:
        try:alive=Path(f"/proc/{proc['pid']}/stat").read_text().split()[21]==proc['proc_start'] and str(run).encode() in Path(f"/proc/{proc['pid']}/cmdline").read_bytes()
        except OSError:pass
    if action=='stop':
        if alive and proc['pgid']==proc['pid']:os.killpg(proc['pgid'],signal.SIGTERM);print('sent SIGTERM to verified experiment process group')
        else:print('no matching experiment process group; nothing stopped')
        return
    conn=sqlite3.connect(run/'tasks.sqlite');counts=[dict(condition=a,status=b,count=c) for a,b,c in conn.execute('SELECT condition,status,COUNT(*) FROM tasks GROUP BY condition,status')];usage=conn.execute('SELECT COUNT(*),SUM(total_tokens) FROM api_calls').fetchone();last=conn.execute('SELECT at,task,status FROM api_calls ORDER BY at DESC LIMIT 1').fetchone();conn.close()
    stage_files=[run/f'{s}_status.json' for s in ('clean_index','clean_qa','updated_index','updated_qa','semantic_judge','aggregate')]
    print(json.dumps(dict(run=str(run),process_alive=alive,process=proc,tasks=counts,http_attempts=usage[0],tokens_reported=usage[1],last_api=last,stages={x.name:read(x) for x in stage_files if x.exists()}),ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['status','stop']);p.add_argument('run',type=Path);a=p.parse_args();main(a.run.resolve(),a.action)
