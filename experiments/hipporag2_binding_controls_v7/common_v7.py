import sys,os,json,csv,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/hipporag2_grounded_answer_v6'))
from common_v6 import V5,V4,V2,B,read,lines,sha,digest,put,freeze,jsonl,csvout,now,protect,client
V6=ROOT/'runs/20261118_100155_hipporag2_grounded_answer_v6'
def verify(run):
    for p,h in read(run/'freeze.json')['files'].items():assert sha(p)==h,('Frozen input changed',p)
def progress(run,phase,**kw):put(run/'status.json',{'at':now(),'phase':phase,**kw})
