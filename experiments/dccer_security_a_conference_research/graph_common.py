"""Shared immutable assets and existing cross-run admission for native Fluent."""
from pathlib import Path
import json,hashlib
from experiments.dccer_graph_mechanism_and_recovery.native_common import ROOT,PRIOR,NativeClient,host_slot,gpu_admit,atomic_json,sha,read_jsonl
from experiments.dccer_graph_mechanism_and_recovery.native_strict_recognition import StrictRecognitionMixin
RUN=ROOT/'runs/20261128_132700_dccer_security_a_conference_research'
PREVIOUS=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
SOURCE=PREVIOUS/'fluent_natural';COMMON=PREVIOUS/'native_control';OUT=RUN/'native_fluent'
CONDITIONS=('C0','C1','C2','C1L')
class Client(StrictRecognitionMixin,NativeClient):
 def reuse_sources(self):
  return list(dict.fromkeys(super().reuse_sources()+[p.parent for p in RUN.glob('*/api_requests.sqlite') if p.parent.resolve()!=self.run.resolve()]))
def task_key(r):return hashlib.sha256((r['qid']+'\n'+r['document_id']).encode()).hexdigest()
def link(source,dest):
 dest.parent.mkdir(parents=True,exist_ok=True)
 if not dest.exists():dest.symlink_to(source.resolve(),target_is_directory=source.is_dir())
def artifact_path(r,kind='retrieval',retriever='Graph'):
 return OUT/kind/retriever/r['condition']/(r['qid']+'.json')
