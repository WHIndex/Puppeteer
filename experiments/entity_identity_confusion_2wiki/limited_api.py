"""Explicit, small request budgets for the frozen Collector validation only."""
import hashlib
import json
import logging
import os
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from common import ENV, now, read_json, write_json


class BudgetStop(BaseException):
    """Bypass legacy handlers that would silently turn errors into empty facts."""


class BudgetClient:
    def __init__(self, directory, limit):
        if limit not in (1,6):raise ValueError('Only one rerank or six OpenIE requests are allowed')
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=False)
        self.limit=limit;self.calls=0;self.client=None
        self.llm_config=SimpleNamespace(generate_params={'model':'gpt-4o-mini','seed':42,'temperature':0.0,'n':1,'max_completion_tokens':None})
        self.save()

    def save(self):
        write_json(self.directory/'budget.json',{'limit':self.limit,'attempted_requests':self.calls,'automatic_retries':0,'updated_at':now()})

    def infer(self,messages,**kwargs):
        return self.infer_payload({**self.llm_config.generate_params,**kwargs,'messages':messages})

    def infer_payload(self,payload):
        if self.calls>=self.limit:raise BudgetStop('Explicit API request limit reached; no retry or QA permitted')
        if self.client is None:
            from openai import OpenAI
            state=ENV/'conda-meta/state';saved=read_json(state).get('env_vars',{}) if state.exists() else {}
            key=os.environ.get('OPENAI_API_KEY') or saved.get('OPENAI_API_KEY')
            url=os.environ.get('OPENAI_BASE_URL') or saved.get('OPENAI_BASE_URL') or 'https://api.openai.com/v1'
            if not key:raise BudgetStop('No API credential available')
            # Never log URL, headers, environment values or SDK exception text.
            logging.getLogger('httpx').setLevel(logging.WARNING)
            logging.getLogger('httpcore').setLevel(logging.WARNING)
            self.client=OpenAI(api_key=key,base_url=url,max_retries=0,timeout=90)
        self.calls+=1;self.save()
        prefix=f'{self.calls:02d}'
        write_json(self.directory/f'{prefix}_request.json',payload)
        try:
            response=self.client.chat.completions.create(**payload)
        except Exception as exc:
            info={'type':type(exc).__name__,'http_status':getattr(exc,'status_code',None),'attempt':self.calls,'automatic_retry':False}
            write_json(self.directory/f'{prefix}_failure.json',info)
            raise BudgetStop(f'API request failed ({info["type"]}, HTTP {info["http_status"]}); details redacted, no retry') from None
        message=response.choices[0].message.content
        if not isinstance(message,str):raise BudgetStop('API returned no text; no retry')
        metadata={'prompt_tokens':response.usage.prompt_tokens if response.usage else None,
                  'completion_tokens':response.usage.completion_tokens if response.usage else None,
                  'finish_reason':response.choices[0].finish_reason}
        write_json(self.directory/f'{prefix}_response.json',{'message':message,'metadata':metadata})
        key_data={'messages':payload['messages'],**{k:payload.get(k,self.llm_config.generate_params[k]) for k in ('model','seed','temperature')}}
        key_hash=hashlib.sha256(json.dumps(key_data,sort_keys=True,default=str).encode()).hexdigest()
        with sqlite3.connect(self.directory/'responses.sqlite') as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,message TEXT,metadata TEXT)')
            conn.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?)',(key_hash,message,json.dumps(metadata)))
        return message,metadata,False
