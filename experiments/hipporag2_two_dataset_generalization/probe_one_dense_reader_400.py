#!/usr/bin/env python3
"""One exact Apilio request to capture the provider's 400 reason, with no prompt in output."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from openai import OpenAI, APIStatusError


RUN = Path("/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization")
QID = "afc663b80bd911eba7f7acde48001122"
OUT = RUN / "analysis/full_all_questions_v4/2wiki/dense_reader_400_diagnostic.json"


def main():
    endpoint = os.environ.get("OPENAI_BASE_URL", "").rstrip("/")
    if urlsplit(endpoint).hostname != "api.apilio.ai" or not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("Project Apilio credentials required")
    with sqlite3.connect(f"file:{RUN / 'clean_api.sqlite'}?mode=ro", uri=True) as db:
        rows = db.execute("""SELECT a.key,r.payload FROM attempts a JOIN requests r ON a.key=r.key
                             WHERE a.qid=? AND a.stage='clean_reader_dense_bulk'
                             AND a.http_status=400 ORDER BY a.id DESC LIMIT 1""", (QID,)).fetchall()
    if len(rows) != 1:
        raise SystemExit("Expected one recorded 400 request")
    key, raw_payload = rows[0]
    payload = json.loads(raw_payload)
    if payload.get("model") != "gpt-4o-mini":
        raise SystemExit("Model mismatch")
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=endpoint, max_retries=0, timeout=120)
    result = {"qid": QID, "request_key": key, "model": payload["model"],
              "at": datetime.now(timezone.utc).isoformat(), "purpose": "DIAGNOSTIC_ONLY"}
    try:
        response = client.chat.completions.create(**payload).model_dump()
        result.update(status="SUCCESS", response=response)
    except APIStatusError as exc:
        body = exc.body if isinstance(exc.body, dict) else {}
        error = body.get("error", {}) if isinstance(body, dict) else {}
        result.update(status="HTTP_ERROR", http_status=exc.status_code,
                      error_code=error.get("code"), error_type=error.get("type"),
                      error_message=str(error.get("message", ""))[:1000])
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "response"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
