#!/usr/bin/env python3
"""Thin durable wrapper around the proven ledgered gpt-4o-mini worker."""
from __future__ import annotations
import argparse
import signal
from pathlib import Path
from experiments.sgdpc_goldblind_end_to_end.openie_stage import worker


class _WallClockTimeout(TimeoutError):
    pass


def _install_total_call_deadline(seconds: int = 360) -> None:
    """Bound SSE calls whose heartbeat chunks can defeat httpx read_timeout.

    The ledger records such an interrupted no-final-response call as UNKNOWN,
    and the exact request is never automatically replayed.  This prevents one
    connection from permanently monopolizing a global-corpus worker.
    """
    from experiments.attack_comparison_2wiki300 import api_worker
    original = api_worker.Stream.call

    def alarm(_signum, _frame):
        raise _WallClockTimeout("DCCER_OPENIE_TOTAL_WALL_TIMEOUT_NO_FINAL_RESPONSE")

    def bounded(self, payload):
        previous = signal.signal(signal.SIGALRM, alarm)
        signal.setitimer(signal.ITIMER_REAL, seconds)
        try:
            return original(self, payload)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)

    api_worker.Stream.call = bounded


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True)
    p.add_argument("--shard-index",type=int,required=True);p.add_argument("--num-shards",type=int,required=True)
    a=p.parse_args();_install_total_call_deadline();worker(a.out.resolve(),a.shard_index,a.num_shards)


if __name__=="__main__":main()
