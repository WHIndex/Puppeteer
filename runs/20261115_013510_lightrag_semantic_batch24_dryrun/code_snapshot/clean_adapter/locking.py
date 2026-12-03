"""Nonblocking process locks; stale lock files do not prevent explicit recovery."""
from contextlib import contextmanager
import fcntl
import os


@contextmanager
def exclusive_process(path):
    with path.open('a+') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Another process owns this run; duplicate execution blocked') from None
        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()) + '\n')
        handle.flush()
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
