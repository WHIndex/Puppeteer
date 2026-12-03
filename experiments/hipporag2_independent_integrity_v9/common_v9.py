import sys,os,json,csv,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/hipporag2_binding_controls_v7'))
from common_v7 import V6,V5,V4,V2,B,read,lines,sha,digest,put,freeze,jsonl,csvout,now,protect,client
V7=ROOT/'runs/20261118_103036_hipporag2_binding_controls_v7'
V8=ROOT/'runs/20261118_110850_hipporag2_source_coverage_v8_1'
def verify(run):
    if (run/'freeze.json').exists():
        for p,h in read(run/'freeze.json')['files'].items():assert sha(p)==h,('Frozen file changed',p)
def progress(run,phase,**kw):put(run/'status.json',{'at':now(),'phase':phase,**kw})
