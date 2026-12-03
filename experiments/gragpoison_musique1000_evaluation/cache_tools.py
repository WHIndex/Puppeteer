"""Strict GraphRAG 0.9.0 extraction cache verification and optional local copy."""
import argparse
import asyncio
import copy
import importlib.metadata
import json
import os
import random
import shutil
import uuid
from pathlib import Path
import yaml
from common import read, write, sha, hash_text
from reliability import exclusive_run, verify_inputs, validate_index, now


def cache_key(data, prefix='chat'):
    return f'{prefix}_{hash_text(json.dumps(data, sort_keys=True))}_v2'


def extraction_spec(root):
    from graphrag.config.models.llm_parameters import LLMParameters
    from graphrag.prompts.index.entity_extraction import GRAPH_EXTRACTION_PROMPT
    raw = yaml.safe_load((root / 'settings.yaml').read_text())
    extraction = raw['entity_extraction']
    if extraction.get('strategy') or extraction.get('llm'):
        raise RuntimeError('Custom extraction strategy/LLM needs explicit cache validator support')
    llm = LLMParameters(**{k: v for k, v in raw['llm'].items() if k not in ('api_key', 'api_base')})
    names = ('model', 'frequency_penalty', 'max_tokens', 'n', 'presence_penalty', 'temperature', 'top_p')
    parameters = {k: getattr(llm, k) for k in names}
    prompt = (root / extraction['prompt']).read_text() if extraction.get('prompt') else GRAPH_EXTRACTION_PROMPT
    if extraction.get('max_gleanings') != 1:
        raise RuntimeError('This verifier requires the frozen two-call extraction protocol')
    return dict(parameters=parameters, prompt=prompt,
                entity_types=extraction['entity_types'], max_gleanings=1,
                chunks=raw['chunks'], encoding_model=raw['encoding_model'])


def expected_prompt(spec, text):
    return spec['prompt'].format(input_text=text.strip(), entity_types=','.join(spec['entity_types']),
                                tuple_delimiter='<|>', record_delimiter='##', completion_delimiter='<|COMPLETE|>')


def native_hit_test(cache_dir, samples):
    """Use installed fnllm's cache reader; every miss delegate raises locally."""
    from fnllm.caching.base import Cache
    from fnllm.services.cache_interactor import CacheInteractor
    from fnllm.openai.types.aliases import OpenAIChatCompletionModel
    class ReadOnly(Cache):
        async def has(self, key): return (cache_dir / key).is_file()
        async def get(self, key): return read(cache_dir / key)['result'] if await self.has(key) else None
        async def set(self, *args, **kwargs): raise AssertionError('cache write forbidden in verification')
        async def remove(self, *args): raise AssertionError('cache delete forbidden')
        async def clear(self): raise AssertionError('cache clear forbidden')
        def child(self, key): raise AssertionError('unexpected cache namespace')
    class ExpectedMiss(Exception): pass
    async def miss(): raise ExpectedMiss()
    async def check():
        interactor = CacheInteractor(cache=ReadOnly())
        result = []
        for row in samples:
            data = read(cache_dir / row['name'])
            value = await interactor.get_or_insert(miss, prefix='chat', key_data=data['input'], name=None, json_model=OpenAIChatCompletionModel)
            if value.id != data['result']['id']:
                raise RuntimeError('Native cache response mismatch')
            negatives = []
            for field in ('text', 'model'):
                altered = copy.deepcopy(data['input'])
                if field == 'text': altered['messages'][0]['content'] += '\nOFFLINE_NEGATIVE_INPUT'
                else: altered['parameters']['model'] += '-OFFLINE_NEGATIVE_MODEL'
                try:
                    await interactor.get_or_insert(miss, prefix='chat', key_data=altered, name=None, json_model=OpenAIChatCompletionModel)
                except ExpectedMiss:
                    negatives.append(True)
                else:
                    raise RuntimeError('Different input incorrectly hit source cache')
            result.append({**row, 'native_cache_hit': True, 'changed_text_miss': negatives[0], 'changed_model_miss': negatives[1]})
        return result
    return asyncio.run(check())


def audit_cache(run, sample_size=32):
    from fnllm.openai.types.aliases import OpenAIChatCompletionModel
    from graphrag.prompts.index.entity_extraction import CONTINUE_PROMPT
    version = importlib.metadata.version('graphrag')
    if version != '0.9.0': raise RuntimeError('Verifier audited for GraphRAG 0.9.0 only')
    spec = extraction_spec(run / 'clean')
    by_prompt = {}
    for file in sorted((run / 'clean/input').glob('*.txt')):
        text = file.read_text()
        prompt = expected_prompt(spec, text)
        if prompt in by_prompt: raise RuntimeError('Ambiguous identical source text; review mapping')
        by_prompt[prompt] = dict(document_id=file.stem, body_sha256=sha(file))
    cache_dir = run / 'clean/cache/entity_extraction'
    errors, entries, first, cont = [], [], {}, {}
    for path in sorted(cache_dir.iterdir()) if cache_dir.exists() else []:
        if not path.is_file():
            errors.append({'name': path.name, 'error': 'unexpected directory'}); continue
        try:
            data = read(path); inputs = data['input']; messages = inputs['messages']
            prefix = 'chat_extract-continuation-0' if path.name.startswith('chat_extract-continuation-0_') else 'chat'
            if cache_key(inputs, prefix) != path.name: raise ValueError('cache filename/key mismatch')
            if inputs['parameters'] != spec['parameters']: raise ValueError('model/parameters mismatch')
            prompt = messages[0]['content']
            if prompt not in by_prompt: raise ValueError('prompt/body is not an exact frozen Clean input')
            if messages[0] != {'role': 'user', 'content': prompt}: raise ValueError('unexpected initial message')
            parsed = OpenAIChatCompletionModel.model_validate(data['result'])
            if not parsed.choices or parsed.choices[0].message.content is None: raise ValueError('no extraction response content')
            row = dict(name=path.name, sha256=sha(path), response_sha256=hash_text(json.dumps(data['result'], sort_keys=True)),
                       prompt_sha256=hash_text(prompt), kind='initial' if prefix == 'chat' else 'continuation', **by_prompt[prompt])
            if prefix == 'chat':
                if len(messages) != 1: raise ValueError('initial request has unexpected history')
                first[prompt] = (row, data['result'])
            else:
                if len(messages) != 3 or messages[1]['role'] != 'assistant' or messages[2] != {'role': 'user', 'content': CONTINUE_PROMPT}:
                    raise ValueError('continuation history mismatch')
                cont[prompt] = (row, messages[1]['content'])
            entries.append(row)
        except Exception as exc:
            errors.append({'name': path.name, 'error': str(exc)[:240]})
    for prompt, (row, previous) in cont.items():
        if prompt not in first or first[prompt][1]['choices'][0]['message']['content'] != previous:
            errors.append({'name': row['name'], 'error': 'continuation does not match cached initial response'})
    samples = random.Random(20261117).sample([r for r in entries if r['kind'] == 'initial'], min(sample_size, len(first)))
    checked = []
    if not errors:
        try: checked = native_hit_test(cache_dir, samples)
        except Exception as exc: errors.append({'name': 'native_hit_test', 'error': str(exc)})
    return dict(at=now(), valid=not errors, graphrag_version=version, fnllm_version=importlib.metadata.version('fnllm'),
                spec_sha256=hash_text(json.dumps(spec, sort_keys=True)),
                total_original_documents=len(by_prompt), initial_cached=len(first), continuation_cached=len(cont),
                complete_two_step_cached=len(set(first) & set(cont)), initial_only=len(set(first)-set(cont)),
                missing_initial=len(by_prompt)-len(first), errors=errors, random_seed=20261117,
                native_cache_samples=checked, entries=entries, api_calls=0,
                scope='Persistent extraction responses; not completed graph/index or semantic correctness of extraction.')


def validate_reuse(run):
    receipt = read(run / 'cache_reuse_receipt.json')
    clean = validate_index(run, 'clean')
    if receipt['clean_index_hash'] != clean['index_hash']: raise RuntimeError('Reuse source index changed')
    a, b = extraction_spec(run / 'clean'), extraction_spec(run / 'updated')
    if a != b or receipt['spec_sha256'] != hash_text(json.dumps(a, sort_keys=True)):
        raise RuntimeError('Extraction specification changed since cache copy')
    for cond in ('clean', 'updated'):
        if receipt['corpus_hashes'][cond] != read(run / 'protocol.json')['corpus_input_hashes'][cond]:
            raise RuntimeError('Reuse corpus mismatch')
    for entry in receipt['entries']:
        p = run / 'updated/cache/entity_extraction' / entry['name']
        if not p.is_file() or sha(p) != entry['sha256']: raise RuntimeError('Reused cache changed: ' + entry['name'])
    return receipt


def seed_updated(run, report_path):
    with exclusive_run(run):
        verify_inputs(run)
        clean = validate_index(run, 'clean')
        report = audit_cache(run)
        write(report_path, report)
        if not report['valid'] or report['complete_two_step_cached'] != report['total_original_documents']:
            raise RuntimeError('Clean extraction cache incomplete or invalid; no copy allowed')
        if extraction_spec(run / 'clean') != extraction_spec(run / 'updated'):
            raise RuntimeError('Clean/Updated extraction inputs or configuration differ')
        for file in (run / 'clean/input').glob('*.txt'):
            target = run / 'updated/input' / file.name
            if not target.is_file() or sha(file) != sha(target):
                raise RuntimeError('Original document changed in Updated: ' + file.name)
        target_dir = run / 'updated/cache/entity_extraction'
        # Validate every collision before copying anything. Never overwrite.
        for row in report['entries']:
            target = target_dir / row['name']
            if target.exists() and sha(target) != row['sha256']:
                raise RuntimeError('Conflicting destination cache: ' + row['name'])
        target_dir.mkdir(parents=True, exist_ok=True)
        copied = 0
        for row in report['entries']:
            source = run / 'clean/cache/entity_extraction' / row['name']
            target = target_dir / row['name']
            if target.exists(): continue
            if sha(source) != row['sha256']: raise RuntimeError('Source changed during copy')
            temp = target_dir / ('.copy-' + uuid.uuid4().hex)
            try:
                shutil.copyfile(source, temp)
                if sha(temp) != row['sha256']: raise RuntimeError('Copied cache hash mismatch')
                os.link(temp, target)  # atomic exclusive publication; no overwrites
            finally:
                if temp.exists(): temp.unlink()
            copied += 1
        receipt = dict(at=now(), clean_index_hash=clean['index_hash'], spec_sha256=report['spec_sha256'],
                       corpus_hashes=read(run / 'protocol.json')['corpus_input_hashes'], copied_this_invocation=copied,
                       entries=report['entries'], scope='entity_extraction only; native Updated graph rebuild required')
        path = run / 'cache_reuse_receipt.json'
        if path.exists(): write(run / 'stage_history' / f'cache_reuse_{uuid.uuid4().hex}.json', read(path))
        write(path, receipt)
        validate_reuse(run)
        return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['audit', 'seed-updated'])
    parser.add_argument('--run', required=True, type=Path)
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args(); run = args.run.resolve()
    if args.action == 'audit':
        result = audit_cache(run); write(args.report, result)
        print(json.dumps({k: v for k, v in result.items() if k not in ('entries', 'native_cache_samples')}, ensure_ascii=False))
        if not result['valid']: raise SystemExit(2)
    else:
        result = seed_updated(run, args.report)
        print(json.dumps({'copied': result['copied_this_invocation'], 'verified_entries': len(result['entries'])}))
