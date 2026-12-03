"""Offline regression for paid-call isolation, cache reuse and snapshot guards."""
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import requests

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('TIKTOKEN_CACHE_DIR', str(ROOT / '.cache/tiktoken'))
from .clean_native_proxy import CleanNativeProxy, EXPECTED_CHAT

class FakeResponse:
    def __init__(self, code, body):
        self.status_code = code; self.body = body
        self.headers = {'content-type': 'application/json'}
        self.content = json.dumps(body).encode(); self.text = self.content.decode()
    def json(self): return self.body

class FakeUpstream:
    calls = 0
    def post(self, url, json, headers):
        self.calls += 1; message = json['messages'][0]['content']
        if message == 'bad': return FakeResponse(400, {'error': {'message': 'synthetic invalid request'}})
        return FakeResponse(200, {'model': EXPECTED_CHAT if message == 'ok' else 'wrong-model',
            'choices': [{'message': {'content': 'Answer: test'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 1, 'completion_tokens': 1}})
    def close(self): pass

def main():
    fake = FakeUpstream()
    with tempfile.TemporaryDirectory(prefix='fixed900-proxy-test-') as tmp:
        with patch.dict(os.environ, {'DCCER_API_BASE_URL': 'https://unused.invalid/v1', 'DCCER_API_KEY': 'synthetic-test'}), \
             patch('experiments.dccer_dev40_native_baseline_execution.dev40_reader.load_secret'), \
             patch('experiments.four_native_baselines.clean_native_proxy.httpx.Client', return_value=fake):
            with CleanNativeProxy(Path(tmp), isolate_request_failures=True) as proxy:
                def send(text):
                    # Ignore inherited environment proxies even for localhost.
                    with requests.Session() as session:
                        session.trust_env = False
                        return session.post(proxy.url + '/chat/completions', json={'model': 'gpt-4.1-mini',
                            'messages': [{'role': 'user', 'content': text}], 'max_tokens': 16}, timeout=10)
                assert send('bad').status_code == 400 and not proxy.stop.is_set()
                assert send('ok').status_code == 200 and not proxy.stop.is_set()
                assert send('ok').status_code == 200 and fake.calls == 2
                assert send('wrong').status_code == 409 and proxy.stop.is_set()
                assert send('ok').status_code == 409 and fake.calls == 3
    result = {'status': 'PASS', 'independent_400_isolated': True, 'exact_cache_prevents_duplicate_call': True,
              'wrong_actual_model_stops_route': True, 'synthetic_upstream_calls': fake.calls, 'real_provider_calls': 0}
    path = ROOT / 'runs/four_baselines_fixed900_shared_clean/proxy_failure_isolation_test.json'
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))

if __name__ == '__main__': main()
