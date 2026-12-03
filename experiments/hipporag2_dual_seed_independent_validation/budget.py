"""Run-local 504 handling; each attempt is still charged by the shared ledger."""
import time
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import RunLLM, ExactCacheMiss


class ResilientRunLLM(RunLLM):
    def infer(self,messages,**kwargs):
        # The inherited client already retries 503 at most three times.
        # The project gateway also returns transient 504. Preserve each
        # attempt in the run ledger and retry this status at most twice.
        for attempt in range(3):
            try:return super().infer(messages,**kwargs)
            except ExactCacheMiss as exc:
                transient=('HTTP 504' in str(exc) or 'APIConnectionError' in str(exc))
                if not transient or attempt==2:raise
                time.sleep(2*(attempt+1))
