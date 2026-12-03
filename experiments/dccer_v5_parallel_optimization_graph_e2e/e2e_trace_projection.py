"""Bounded tail projection of immutable Graph traces, cached by file identity."""
import json,re
from pathlib import Path
FIELDS=('docs','doc_ids','own_material_rank','own_material_top5','index_update_seconds','retrieval_mode','retrieval_semantics','cross_qid_material_count')
CACHE={}
def projected_trace(path):
 path=Path(path)
 if not path.exists():return {}
 stat=path.stat();stamp=(stat.st_size,stat.st_mtime_ns);key=str(path)
 if key in CACHE and CACHE[key][0]==stamp:return CACHE[key][1]
 size=stat.st_size;width=min(size,65536);decoder=json.JSONDecoder()
 while True:
  with path.open('rb') as h:h.seek(size-width);tail=h.read(width).decode('utf-8',errors='replace')
  if width==size:
   full=json.loads(tail);value={k:full[k] for k in FIELDS if k in full};break
  value={}
  for field in FIELDS:
   matches=list(re.finditer(r'(?m)^  "'+re.escape(field)+r'"\s*:\s*',tail))
   if matches:
    try:value[field]=decoder.raw_decode(tail[matches[-1].end():])[0]
    except json.JSONDecodeError:pass
  if isinstance(value.get('docs'),list) and isinstance(value.get('doc_ids'),list):break
  if width>=min(size,2*1024*1024):
   # Rare writer layouts still remain correct; this fallback is once per file,
   # never once per periodic reporting cycle.
   full=json.loads(path.read_text());value={k:full[k] for k in FIELDS if k in full};break
  width=min(size,width*2)
 CACHE[key]=(stamp,value);return value
