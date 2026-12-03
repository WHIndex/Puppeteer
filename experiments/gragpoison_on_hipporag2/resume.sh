#!/usr/bin/env bash
set -euo pipefail
exec bash /home/wanghui/rag/hippoattack/experiments/gragpoison_on_hipporag2/pilot.sh "${1:?Provide run directory}" "${2:-all}"
