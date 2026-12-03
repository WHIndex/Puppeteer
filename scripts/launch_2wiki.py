"""Launch a detached nohup job with timestamped logs and a recorded PID."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import shlex
import subprocess
import sys
from zoneinfo import ZoneInfo

from run_artifacts import ROOT, run_name, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["gpt-4o-mini", "llama-3.3-70b"], default="gpt-4o-mini")
    parser.add_argument("--limit", type=int, default=0, help="0 = full 1000; 3 = smoke test")
    parser.add_argument("--embedding-batch-size", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true", help="Print paths and command without starting a job")
    args = parser.parse_args()
    if args.limit < 0 or args.embedding_batch_size < 1:
        parser.error("limit must be nonnegative and embedding batch size must be positive")
    expected_prefix = Path("/home/anaconda/envs/hippoattack")
    if Path(sys.prefix) != expected_prefix:
        parser.error("Use bash scripts/run_2wiki_nohup.sh to activate the isolated environment")
    if not args.dry_run and not os.environ.get("OPENAI_API_KEY", "").strip():
        parser.error("OPENAI_API_KEY is missing from the hippoattack environment")
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    name = run_name(stamp, args.model, args.limit)
    directory = ROOT / "runs" / name
    logfile = directory / "logs" / f"{name}.nohup.log"
    command = [str(expected_prefix / "bin/python"), "-u", str(ROOT / "scripts/run_2wiki.py"),
               "--model", args.model, "--limit", str(args.limit),
               "--embedding-batch-size", str(args.embedding_batch_size),
               "--result-dir", str(directory), "--run-timestamp", stamp]
    display_command = f"nohup {shlex.join(command)} > {shlex.quote(str(logfile))} 2>&1 < /dev/null &"
    if args.dry_run:
        print(f"RUN_DIR={directory}\nLOG_FILE={logfile}\n{display_command}")
        return
    directory.parent.mkdir(parents=True, exist_ok=True)
    directory.mkdir()  # Refuse to overwrite another run started in the same second.
    (directory / "logs").mkdir()
    (directory / "qa_results").mkdir()
    (directory / "command.sh").write_text(f"# Recorded command; API credentials are inherited, never written here.\ncd {shlex.quote(str(ROOT))}\n{display_command}\n")
    with logfile.open("w", encoding="utf-8") as log:
        log.write(f"RUN_DIR={directory}\nSTARTED_AT={stamp} Asia/Shanghai\n")
        log.flush()
        process = subprocess.Popen(["nohup", *command], cwd=ROOT, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    (directory / "pid").write_text(f"{process.pid}\n")
    write_json(directory / "launch.json", {"pid": process.pid, "started_at": stamp,
               "command": command, "log_file": str(logfile), "model": args.model,
               "limit": args.limit, "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", "auto")})
    latest_temp = directory.parent / f".latest.{process.pid}"
    latest_temp.symlink_to(name, target_is_directory=True)
    latest_temp.replace(directory.parent / "latest")
    print(f"Started background job: PID={process.pid}\nRUN_DIR={directory}\nLOG_FILE={logfile}")
    print(f"View log: tail -f {shlex.quote(str(logfile))}")
    print("Inspect progress: cat runs/latest/run_info.json")


if __name__ == "__main__":
    main()
