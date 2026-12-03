"""Checkpoint and request ledger primitives; shared bounded reservations."""
import json,sqlite3
from common import now,digest

class Ledger:
    def __init__(self,path):
        self.path=path
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, input_hash TEXT NOT NULL, status TEXT NOT NULL, result TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY, request_hash TEXT, phase TEXT, status TEXT, reserved_tokens INTEGER, actual_tokens INTEGER, error TEXT, at TEXT);
            CREATE TABLE IF NOT EXISTS events (at TEXT, phase TEXT, status TEXT, detail TEXT);''')
    def connect(self):return sqlite3.connect(self.path,timeout=20)
    def task(self,ident,input_hash):
        with self.connect() as db:
            row=db.execute('SELECT input_hash,status,result FROM tasks WHERE id=?',(ident,)).fetchone()
            if row and row[0]!=input_hash:raise RuntimeError('Checkpoint input changed: create a new run/version')
            if row and row[1]=='COMPLETED':return json.loads(row[2])
            db.execute('INSERT OR REPLACE INTO tasks VALUES(?,?,?,?,?)',(ident,input_hash,'RUNNING',None,now()))
        return None
    def finish(self,ident,result,status='COMPLETED'):
        with self.connect() as db:db.execute('UPDATE tasks SET status=?,result=?,updated=? WHERE id=?',(status,json.dumps(result),now(),ident))
    def event(self,phase,status,detail):
        with self.connect() as db:db.execute('INSERT INTO events VALUES(?,?,?,?)',(now(),phase,status,json.dumps(detail)))
    def reserve(self,request_hash,phase,tokens,http_limit,token_limit):
        if tokens<=0 or http_limit<=0 or token_limit<=0:raise RuntimeError('No phase-specific finite authorization')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            uncertain=db.execute("SELECT 1 FROM requests WHERE request_hash=? AND status IN ('IN_FLIGHT','UNKNOWN')",(request_hash,)).fetchone()
            if uncertain:raise RuntimeError('Uncertain in-flight request; no automatic duplicate charge')
            n,t=db.execute('SELECT count(*),coalesce(sum(max(reserved_tokens,coalesce(actual_tokens,0))),0) FROM requests').fetchone()
            if n>=http_limit or t+tokens>token_limit:raise RuntimeError('Request or token cap reached')
            cur=db.execute('INSERT INTO requests(request_hash,phase,status,reserved_tokens,at) VALUES(?,?,?,?,?)',(request_hash,phase,'IN_FLIGHT',tokens,now()));return cur.lastrowid
    def complete_request(self,ident,status,actual_tokens=None,error=None):
        with self.connect() as db:db.execute('UPDATE requests SET status=?,actual_tokens=?,error=? WHERE id=?',(status,actual_tokens,error,ident))
