from pathlib import Path
import fcntl,json,os,time,subprocess
from experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval import atomic_json,sha,read_jsonl
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client import Client
ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
PRIOR=ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'
SOURCE=PRIOR/'graph_v5'
OUT=RUN/'native_control'
BASE=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization/clean_indexes/2wiki/gpt-4o-mini_nvidia_NV-Embed-v2'

class NativeClient(Client):
 def coordination_root(self):return PRIOR
 def reuse_sources(self):
  return list(dict.fromkeys(super().reuse_sources()+[p.parent for p in RUN.glob('*/api_requests.sqlite') if p.parent.resolve()!=self.run.resolve()]))

def host_slot(label):
 directory=PRIOR/'graph_host_slots';directory.mkdir(exist_ok=True)
 while True:
  mem=int(next(s.split()[1] for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:')))
  policy=json.loads((PRIOR/'graph_host_policy.json').read_text());limit=policy['max_resident_workers']
  if mem>=100*1024*1024:
   for i in range(limit):
    lock=(directory/f'slot{i}.lock').open('a+')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:lock.close();continue
    atomic_json(OUT/f'host_{label}.json',{'pid':os.getpid(),'slot':i,'memory_available_kib':mem,'state':'ACQUIRED'});return lock
  atomic_json(OUT/f'host_{label}.json',{'pid':os.getpid(),'state':'WAITING_SHARED_HOST_SLOT','memory_available_kib':mem});time.sleep(10)

def gpu_admit(gpu):
 lock=(ROOT/'runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock').open('a+')
 while True:
  fcntl.flock(lock,fcntl.LOCK_EX)
  data=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free','--format=csv,noheader,nounits'],text=True)
  free=dict(tuple(map(int,line.split(','))) for line in data.splitlines())[gpu]
  if free>=14000:
   os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
   import torch
   torch.cuda.set_per_process_memory_fraction(12*2**30/torch.cuda.get_device_properties(0).total_memory)
   # Establish a real working allocation under the shared launch lock.
   reservation=torch.empty((1024,1024),device='cuda');del reservation
   fcntl.flock(lock,fcntl.LOCK_UN);lock.close();return
  fcntl.flock(lock,fcntl.LOCK_UN);time.sleep(15)
