from common import *
def source_check(record,source_tables):
 src=record['source'];path=Path(src['file']);table=source_tables.setdefault(str(path),read(path))
 original=table[src['record_index']];body=text(original)
 return {'hash_valid':digest(body)==record['sha256'],'content_equal':body==record['text'],
  'file_hash_valid':sha(path)==src['file_sha256'],'publisher_independence':'NOT_ESTABLISHED',
  'facts_external_verification':'NOT_RUN','source':src}
def evidence_check(m):
 return all(digest(s['text'])==s['sha256'] and docid(s['text'])==s['doc_id'] for s in m['source_evidence'])
