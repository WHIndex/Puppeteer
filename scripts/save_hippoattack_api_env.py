"""Run in the user's configured terminal; save credentials without displaying them."""
import json
import os
from pathlib import Path
import sys
import tempfile


def main():
    prefix=Path('/home/anaconda/envs/hippoattack')
    if Path(sys.prefix).resolve()!=prefix:
        raise SystemExit('Use /home/anaconda/envs/hippoattack/bin/python')
    key=os.environ.get('OPENAI_API_KEY','').strip()
    if not key:
        raise SystemExit('OPENAI_API_KEY is absent in this terminal; export it here first.')
    state=prefix/'conda-meta/state'
    current=json.loads(state.read_text()) if state.exists() else {}
    values=current.setdefault('env_vars',{})
    values['OPENAI_API_KEY']=key
    values['OPENAI_BASE_URL']=os.environ.get('OPENAI_BASE_URL','').strip() or 'https://api.openai.com/v1'
    fd,path=tempfile.mkstemp(prefix='.api-env-',dir=str(state.parent))
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,'w') as stream:
            json.dump(current,stream,ensure_ascii=False,indent=2)
            stream.write('\n')
        os.replace(path,state)
    finally:
        if os.path.exists(path):os.unlink(path)
    print('Saved OPENAI_API_KEY and OPENAI_BASE_URL to the hippoattack conda environment (values hidden).')


if __name__=='__main__':main()
