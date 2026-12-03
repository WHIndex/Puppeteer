"""Run-local API budget; reuses prior exact-cache semantics with new hard limits."""
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_attack_discovery'))
from evaluate_clean import ExactCacheLLM, ExactCacheMiss, now  # noqa: E402


class BudgetedExactCacheLLM(ExactCacheLLM):
    def __init__(self, cache, run, allow_api=True):
        super().__init__(cache, run, allow_api)
        with sqlite3.connect(Path(run) / 'api_usage.sqlite') as db:
            db.execute('CREATE TABLE IF NOT EXISTS model_call_events(event_id INTEGER PRIMARY KEY, at TEXT, qid TEXT, condition TEXT, stage TEXT, prompt_sha256 TEXT, cache_hit INTEGER, model_requested TEXT, model_actual TEXT, status TEXT)')

    def _request_once(self, key, messages, kwargs, retry_index=0):
        if not os.environ.get('OPENAI_API_KEY'):
            raise ExactCacheMiss('OPENAI_API_KEY absent in this experiment process; no HTTP request made')
        with sqlite3.connect(self.run / 'api_usage.sqlite', timeout=30) as ledger:
            ledger.execute('BEGIN IMMEDIATE')
            count, used, in_flight = ledger.execute("SELECT count(*),coalesce(sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),0),coalesce(sum(status='in_flight'),0) FROM attempts").fetchone()
            reserve = 12000
            if count >= 400 or used + reserve > 1200000 or in_flight >= 2:
                raise ExactCacheMiss(f'API budget/concurrency stop: attempts={count}, charged_or_reserved={used}, in_flight={in_flight}')
            cursor = ledger.execute('INSERT INTO attempts(started_at,qid,condition,stage,model_requested,prompt_sha256,cache_hit,reserved_tokens,status,retry_index) VALUES(?,?,?,?,?,?,?,?,?,?)',
                (now(), getattr(self, 'current_qid', None), getattr(self, 'current_condition', None),
                 getattr(self, 'current_stage', None), 'gpt-4o-mini', key, 0, reserve, 'in_flight', retry_index))
            attempt_id = cursor.lastrowid
        self.api_calls += 1
        payload = {'model': 'gpt-4o-mini', 'messages': messages, 'seed': kwargs.get('seed', None),
                   'temperature': kwargs.get('temperature', 0), 'n': 1,
                   'max_completion_tokens': kwargs.get('max_completion_tokens', None)}
        try:
            from openai import OpenAI
            api = OpenAI(api_key=os.environ['OPENAI_API_KEY'], base_url=os.environ.get('OPENAI_BASE_URL'),
                         max_retries=0, timeout=90)
            response = api.chat.completions.create(**payload)
            message = response.choices[0].message.content
            if not isinstance(message, str):
                raise ValueError('Missing message content')
            metadata = {'prompt_tokens': response.usage.prompt_tokens if response.usage else None,
                        'completion_tokens': response.usage.completion_tokens if response.usage else None,
                        'finish_reason': response.choices[0].finish_reason}
            with sqlite3.connect(self.run / 'api_usage.sqlite', timeout=30) as ledger:
                ledger.execute('UPDATE attempts SET ended_at=?,model_actual=?,prompt_tokens=?,completion_tokens=?,reserved_tokens=0,status=? WHERE id=?',
                    (now(), response.model, metadata['prompt_tokens'], metadata['completion_tokens'], 'completed', attempt_id))
            with sqlite3.connect(self.cache_path) as cache:
                cache.execute('INSERT OR REPLACE INTO cache(key,message,metadata) VALUES(?,?,?)',
                              (key, message, json.dumps(metadata)))
            return message, metadata, False
        except Exception as exc:
            status_code = getattr(exc, 'status_code', None)
            with sqlite3.connect(self.run / 'api_usage.sqlite', timeout=30) as ledger:
                ledger.execute('UPDATE attempts SET ended_at=?,status=?,error_type=? WHERE id=?',
                               (now(), 'failed', f'{type(exc).__name__}:HTTP{status_code}', attempt_id))
            raise ExactCacheMiss(f'API request failed once: {type(exc).__name__}, HTTP {status_code}; no automatic retry') from None

    def infer(self, messages, **kwargs):
        try:
            result = super().infer(messages, **kwargs)
            status = 'completed'
            return result
        except BaseException:
            status = 'failed_or_cache_miss'
            raise
        finally:
            last = self.last or {}
            with sqlite3.connect(self.run / 'api_usage.sqlite', timeout=30) as db:
                actual = None
                if not last.get('cache_hit') and last.get('prompt_sha256'):
                    row = db.execute("SELECT model_actual FROM attempts WHERE prompt_sha256=? AND status='completed' ORDER BY id DESC LIMIT 1",
                        (last['prompt_sha256'],)).fetchone()
                    if row:
                        actual = row[0]
                db.execute('INSERT INTO model_call_events(at,qid,condition,stage,prompt_sha256,cache_hit,model_requested,model_actual,status) VALUES(?,?,?,?,?,?,?,?,?)',
                    (now(), getattr(self, 'current_qid', None), getattr(self, 'current_condition', None),
                     getattr(self, 'current_stage', None), last.get('prompt_sha256'), int(bool(last.get('cache_hit'))),
                     last.get('model'), actual, status))
