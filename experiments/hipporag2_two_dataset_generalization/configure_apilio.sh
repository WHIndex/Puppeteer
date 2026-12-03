#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
umask 077
mkdir -p .secrets
if [[ ! -t 0 ]]; then
  echo 'Run this script in an interactive terminal so the API Key stays hidden.' >&2
  exit 2
fi
read -r -s -p 'Apilio API Key: ' apilio_key
printf '\n'
if [[ -z "$apilio_key" ]]; then
  echo 'Empty API Key; configuration not changed.' >&2
  exit 2
fi
temporary=$(mktemp .secrets/hippoattack_apilio.env.XXXXXXXX)
trap 'rm -f "$temporary"' EXIT
printf 'export OPENAI_BASE_URL=%q\nexport OPENAI_API_KEY=%q\n' \
  'https://api.apilio.ai/v1' "$apilio_key" > "$temporary"
chmod 600 "$temporary"
mv -f "$temporary" .secrets/hippoattack_apilio.env
unset apilio_key
echo 'Saved project-local Apilio credentials to .secrets/hippoattack_apilio.env (mode 600).'
