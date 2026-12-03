"""Fetch only the public tokenization table into this project's cache."""
import os
from pathlib import Path
root=Path(__file__).resolve().parents[2]
os.environ['TIKTOKEN_CACHE_DIR']=str(root/'.cache/v7_tiktoken')
import tiktoken
e=tiktoken.get_encoding('o200k_base')
print('Tokenizer ready:',e.name,'project cache only; no model/API call')
