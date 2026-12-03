#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:?pass frozen run directory}
run_dir=$(realpath "$run_dir")
dataset=${2:?pass musique or 2wiki}
gpu=${3:?pass GPU index}
/home/anaconda/envs/hippoattack/bin/python -B - "$run_dir" "$dataset" <<'PY'
import pathlib,sqlite3,sys
run=pathlib.Path(sys.argv[1]);db=run/'clean_api.sqlite'
if db.exists():
 with sqlite3.connect(db) as conn:
  pending=conn.execute("SELECT count(*) FROM attempts WHERE state='IN_FLIGHT'").fetchone()[0]
  if pending:raise SystemExit(f'{pending} HTTP attempts remain in flight; inspect the ledger before resume')
pidfile=run/f'clean_pipeline_{sys.argv[2]}.pid'
if pidfile.exists():
 try:
  pid=int(pidfile.read_text().strip())
  cmd=pathlib.Path(f'/proc/{pid}/cmdline')
  if cmd.exists() and b'run_clean_pipeline.sh' in cmd.read_bytes() and sys.argv[2].encode() in cmd.read_bytes():
   raise SystemExit(f'Pipeline PID {pid} still exists; do not start a duplicate')
 except ValueError:raise SystemExit('Invalid pipeline PID file')
(run/'STOP_REQUESTED').unlink(missing_ok=True)
PY
bash experiments/hipporag2_two_dataset_generalization/launch_clean.sh "$run_dir" "$dataset" "$gpu"
