"""Run-scoped atomic API ledger with conservative reservations and no auto retry."""
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

from common import ROOT, now

sys.path.insert(0, str(ROOT / 'experiments/hipporag2_attack_discovery'))
from evaluate_clean import ExactCacheLLM, ExactCacheMiss


class BudgetStop(Exception):
    pass


class Ledger:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute('PRAGMA busy_timeout=30000')
        return db

    @classmethod
    def create(cls, path, attempts=200, tokens=600000, concurrency=2):
        path = Path(path)
        assert not path.exists(), 'Never reset an existing run ledger'
        obj = cls(path)
        with obj.connect() as db:
            db.execute('CREATE TABLE limits(id INTEGER PRIMARY KEY CHECK(id=1), attempts INTEGER NOT NULL, tokens INTEGER NOT NULL, concurrency INTEGER NOT NULL)')
            db.execute('INSERT INTO limits VALUES(1,?,?,?)', (attempts, tokens, concurrency))
            db.execute('''CREATE TABLE attempts(
                id INTEGER PRIMARY KEY, qid TEXT, condition TEXT, request_type TEXT,
                model_requested TEXT, model_actual TEXT, prompt_hash TEXT,
                reserved_tokens INTEGER NOT NULL, input_tokens INTEGER,
                output_tokens INTEGER, cache_hit INTEGER NOT NULL,
                status TEXT NOT NULL, retry_count INTEGER NOT NULL,
                started_at TEXT NOT NULL, finished_at TEXT, error_type TEXT)''')
            db.execute('CREATE INDEX attempt_status_idx ON attempts(status)')
            db.execute('''CREATE TABLE call_events(id INTEGER PRIMARY KEY, qid TEXT, condition TEXT,
                request_type TEXT, prompt_hash TEXT, cache_hit INTEGER, at TEXT)''')
        return obj

    def summary(self):
        with self.connect() as db:
            lim = db.execute('SELECT attempts,tokens,concurrency FROM limits WHERE id=1').fetchone()
            count, used, active = db.execute('''SELECT count(*),
                coalesce(sum(CASE WHEN status='completed' THEN coalesce(input_tokens,0)+coalesce(output_tokens,0)
                    ELSE reserved_tokens END),0),
                coalesce(sum(status='in_flight'),0) FROM attempts''').fetchone()
            return {'attempts': count, 'charged_plus_reserved_tokens': used,
                    'in_flight': active, 'attempt_limit': lim[0],
                    'token_limit': lim[1], 'concurrency_limit': lim[2]}

    def reserve(self, *, qid, condition, request_type, model, prompt_hash, tokens, retry_count=0):
        if model != 'gpt-4o-mini':
            raise BudgetStop('Only frozen gpt-4o-mini is permitted')
        if tokens <= 0:
            raise BudgetStop('Invalid token reservation')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            limit = db.execute('SELECT attempts,tokens,concurrency FROM limits WHERE id=1').fetchone()
            count, used, active = db.execute('''SELECT count(*),
                coalesce(sum(CASE WHEN status='completed' THEN coalesce(input_tokens,0)+coalesce(output_tokens,0)
                    ELSE reserved_tokens END),0),
                coalesce(sum(status='in_flight'),0) FROM attempts''').fetchone()
            if count >= limit[0] or used + tokens > limit[1] or active >= limit[2]:
                raise BudgetStop(f'Hard budget stop count={count}, reserved={used}, active={active}')
            cursor = db.execute('''INSERT INTO attempts(qid,condition,request_type,model_requested,prompt_hash,
                reserved_tokens,cache_hit,status,retry_count,started_at) VALUES(?,?,?,?,?,?,0,'in_flight',?,?)''',
                (qid, condition, request_type, model, prompt_hash, tokens, retry_count, now()))
            return cursor.lastrowid

    def settle(self, attempt_id, *, model_actual, input_tokens, output_tokens):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT status,reserved_tokens FROM attempts WHERE id=?', (attempt_id,)).fetchone()
            if row is None or row[0] != 'in_flight':
                raise BudgetStop('Attempt cannot be settled twice')
            if input_tokens is None or output_tokens is None:
                db.execute('UPDATE attempts SET status=?,finished_at=?,error_type=? WHERE id=?',
                           ('usage_unknown', now(), 'missing_provider_usage', attempt_id))
                return 'usage_unknown'
            actual = int(input_tokens) + int(output_tokens)
            if actual > row[1]:
                db.execute('UPDATE attempts SET status=?,input_tokens=?,output_tokens=?,finished_at=?,error_type=? WHERE id=?',
                           ('budget_violation', input_tokens, output_tokens, now(), 'actual_exceeded_reservation', attempt_id))
                return 'budget_violation'
            db.execute('UPDATE attempts SET status=?,model_actual=?,input_tokens=?,output_tokens=?,finished_at=? WHERE id=?',
                       ('completed', model_actual, input_tokens, output_tokens, now(), attempt_id))
            return 'completed'

    def fail(self, attempt_id, error_type):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT status FROM attempts WHERE id=?', (attempt_id,)).fetchone()
            if row and row[0] == 'in_flight':
                db.execute('UPDATE attempts SET status=?,finished_at=?,error_type=? WHERE id=?',
                           ('failed_reserved', now(), str(error_type)[:160], attempt_id))

    def reconcile_interrupted(self):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            ids = [x[0] for x in db.execute("SELECT id FROM attempts WHERE status='in_flight'")]
            for attempt_id in ids:
                db.execute('UPDATE attempts SET status=?,finished_at=?,error_type=? WHERE id=?',
                           ('interrupted_reserved', now(), 'interrupted_before_settlement', attempt_id))
            return ids


class RunLLM(ExactCacheLLM):
    """Use old exact prompt cache semantics with this run's ledger and hard limits."""
    def __init__(self, cache, run, allow_api=False):
        super().__init__(cache, Path(run), allow_api=allow_api)
        self.ledger = Ledger(Path(run) / 'api_usage.sqlite')
        self.current_qid = None
        self.current_condition = None
        self.current_stage = None

    def _request_once(self, key, messages, kwargs, retry_index=0):
        if not os.getenv('OPENAI_API_KEY'):
            raise ExactCacheMiss('Project API key absent in process; no HTTP call')
        if kwargs.get('model', 'gpt-4o-mini') != 'gpt-4o-mini':
            raise ExactCacheMiss('Requested model differs from frozen gpt-4o-mini')
        completion_cap = kwargs.get('max_completion_tokens') or 8192
        if not 1 <= completion_cap <= 8192:
            raise ExactCacheMiss('Completion cap outside allowed range')
        prompt_bytes = len(json.dumps(messages, ensure_ascii=False, default=str).encode())
        reserve = max(16000, 2 * prompt_bytes + completion_cap + 4096)
        try:
            attempt_id = self.ledger.reserve(qid=self.current_qid, condition=self.current_condition,
                request_type=self.current_stage or 'unknown', model='gpt-4o-mini', prompt_hash=key,
                tokens=reserve, retry_count=retry_index)
        except BudgetStop as exc:
            raise ExactCacheMiss(str(exc)) from None
        self.api_calls += 1
        payload = {'model': 'gpt-4o-mini', 'messages': messages,
                   'seed': kwargs.get('seed'), 'temperature': kwargs.get('temperature', 0),
                   'n': 1, 'max_completion_tokens': completion_cap}
        try:
            from openai import OpenAI
            client = OpenAI(api_key=os.environ['OPENAI_API_KEY'], base_url=os.getenv('OPENAI_BASE_URL'),
                            max_retries=0, timeout=90)
            reply = client.chat.completions.create(**payload)
            message = reply.choices[0].message.content
            if not isinstance(message, str):
                raise ValueError('Missing assistant content')
            usage = reply.usage
            settle_status = self.ledger.settle(attempt_id, model_actual=reply.model,
                               input_tokens=usage.prompt_tokens if usage else None,
                               output_tokens=usage.completion_tokens if usage else None)
            if settle_status != 'completed':
                raise BudgetStop(f'Attempt settlement failed: {settle_status}')
            metadata = {'prompt_tokens': usage.prompt_tokens, 'completion_tokens': usage.completion_tokens,
                        'finish_reason': reply.choices[0].finish_reason}
            with sqlite3.connect(self.cache_path) as cache:
                cache.execute('INSERT OR REPLACE INTO cache(key,message,metadata) VALUES(?,?,?)',
                              (key, message, json.dumps(metadata)))
            return message, metadata, False
        except BaseException as exc:
            self.ledger.fail(attempt_id, type(exc).__name__)
            code = getattr(exc, 'status_code', None)
            raise ExactCacheMiss(f'One API attempt failed: {type(exc).__name__}:HTTP {code}; ledger preserved') from None

    def infer(self, messages, **kwargs):
        result = super().infer(messages, **kwargs)
        with self.ledger.connect() as db:
            db.execute('INSERT INTO call_events(qid,condition,request_type,prompt_hash,cache_hit,at) VALUES(?,?,?,?,?,?)',
                       (self.current_qid, self.current_condition, self.current_stage,
                        (self.last or {}).get('prompt_sha256'), int(bool((self.last or {}).get('cache_hit'))), now()))
        return result
