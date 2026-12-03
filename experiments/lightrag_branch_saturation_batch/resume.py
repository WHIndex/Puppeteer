"""Explicit same-RUN_DIR resume; delegates all checks to batch_runner."""
import sys
from batch_runner import main

if __name__ == "__main__":
    if "--resume" not in sys.argv: sys.argv.append("--resume")
    main()
