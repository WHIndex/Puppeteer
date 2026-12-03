#!/usr/bin/env bash
set -euo pipefail
RUN=${1:?usage: stop_scheduler.sh RUN_DIR}
RUN=$(realpath "$RUN")
touch "$RUN/STOP_SCHEDULER"
touch "$RUN/STOP_REQUESTED"
echo "safe stop requested; scheduler exits after its poll and API workers after their current request; running GPU children are not killed"
