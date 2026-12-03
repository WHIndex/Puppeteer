import argparse, sqlite3, fcntl, signal
from common_v6 import *
from paid_stages import checked_infer


def main(run, repeat):
    verify(run);protect(run)
    lock = (run / 'execution.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    def stop(*args):put(run / 'STOP_REQUESTED', {'at': now()})
    signal.signal(signal.SIGINT, stop);signal.signal(signal.SIGTERM, stop)
    requests = read(run / 'reader_requests.json')
    if repeat:
        qs = read(run / 'evaluation_only.json')
        requests = [x for x in requests if x['condition'].endswith('enhanced') and qs[x['qid']].get('status') == 'ELIGIBLE_PRIMARY']
        assert len(requests) == 12
    phase = 'repeat' if repeat else 'reader'
    c = client(run, phase, 108 if repeat else 96, 750000)
    namespace = c.namespace
    unique = {digest(json.dumps(x['payload'], sort_keys=True)) for x in requests}
    freeze(run / (phase + '_execution_protocol.json'), {'requests': requests, 'trials': 3 if repeat else 1,
            'unique_per_trial': len(unique), 'repeat_actual_first_attempts_max': len(unique) * (3 if repeat else 1),
            'full_model_config_in_cache_key': True})
    sources = [V5 / 'api_usage.sqlite', V4 / 'api_usage.sqlite', B / 'api_usage.sqlite']
    for trial in (range(1,4) if repeat else [0]):
        if repeat:c.namespace = digest(namespace + '|V6 fresh replicate|' + str(trial) + '|' + sha(run / 'repeat_execution_protocol.json'))
        for x in requests:
            if (run / 'STOP_REQUESTED').exists():raise InterruptedError('Safe pause between completed requests')
            path = run / phase / str(trial) / (x['id'] + '__' + x['method'] + '.json')
            if path.exists():assert read(path)['payload'] == x['payload'];continue
            c.qid=x['qid'];c.condition=x['condition'];c.stage=x['method']
            result=checked_infer(c, x['payload'], () if repeat else sources)
            put(path, {'trial': trial, **x, 'result': result, 'at': now()})
            put(run / 'resource_usage.json', c.summary())
            progress(run, phase, completed=len(list((run / phase).glob('*/*.json'))), total=len(requests) * (3 if repeat else 1))
    put(run / (phase + '.completed.json'), {'at': now(), 'bindings': len(requests) * (3 if repeat else 1), 'resource': c.summary()})
    verify(run)


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--run', type=Path, required=True);p.add_argument('--repeat',action='store_true')
    a=p.parse_args();main(a.run.resolve(),a.repeat)

