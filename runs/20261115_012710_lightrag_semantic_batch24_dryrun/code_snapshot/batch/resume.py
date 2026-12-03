"""Resume with the exact frozen limits and the same ledger and material hashes."""
from support import *
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True);p.add_argument('--execute',action='store_true');p.add_argument('--allow-api',action='store_true');a=p.parse_args()
    if not (a.execute and a.allow_api):raise SystemExit('Both --execute and --allow-api are required')
    values=read(a.run_dir/'experiment_config.json')['limits'];argv=['--run-dir',str(a.run_dir),'--execute','--allow-api','--resume']
    for k,v in values.items():argv.extend(['--'+k.replace('_','-'),str(v)])
    sys.exit(local_module('run').main(argv))
