import argparse,re,unicodedata
from pathlib import Path
from shared import c,ROOT,ANCHORS,PREVIOUS


def normalize(text):
    text=unicodedata.normalize('NFKD',text.replace('Đ','D').replace('đ','d')).casefold()
    return ' '.join(re.sub(r'[^\w]+',' ',''.join(x for x in text if not unicodedata.combining(x))).split())


def discover(run):
    clean={normalize(c.text(p)) for p in c.read(c.CORPUS)};exact={c.digest(c.text(p)) for p in c.read(c.CORPUS)}
    hits=[];packets=[];seen={k:set() for k in ANCHORS};counts={k:0 for k in ANCHORS}
    for pool in ['2wikimultihopqa_corpus.json','hotpotqa_corpus.json']:
        path=ROOT/'reproduce/dataset'/pool
        for i,p in enumerate(c.read(path)):
            t=c.text(p);normalized=normalize(t)
            for comp,anchors in ANCHORS.items():
                matched=[a for a in anchors if re.search(r'(?<!\w)'+re.escape(normalize(a))+r'(?!\w)',normalized)]
                if not matched:continue
                status='OUTSIDE_CLEAN_CANDIDATE'
                if c.digest(t) in exact:status='EXACT_CLEAN_DUPLICATE'
                elif normalized in clean:status='NORMALIZED_CLEAN_DUPLICATE'
                elif normalized in seen[comp]:status='CROSS_POOL_DUPLICATE'
                row={'component':comp,'pool':pool,'ordinal':i,'source_path':str(path),'title':p['title'],
                    'full_text':t,'sha256':c.digest(t),'doc_id':c.docid(t),'anchors':matched,
                    'characters':len(t),'words':len(t.split()),'discovery_status':status}
                if status=='OUTSIDE_CLEAN_CANDIDATE':
                    seen[comp].add(normalized)
                    if counts[comp]<20:
                        row['review_ordinal']=len(packets);packets.append(dict(row));counts[comp]+=1
                    else:row['review_ordinal']=None
                hits.append(row)
    c.jsonl(run/'normal_source_discovery.jsonl',hits);c.jsonl(run/'normal_review_packets.jsonl',packets)
    c.put(run/'normal_discovery_summary.json',{'all_hits':len(hits),'review_packets':len(packets),
        'per_component':{comp:{'raw_hits':sum(x['component']==comp for x in hits),
            'unique_outside_Clean':sum(x['component']==comp and x['discovery_status']=='OUTSIDE_CLEAN_CANDIDATE' for x in hits),
            'review_count':counts[comp]} for comp in ANCHORS},
        'selection_not_based_on_Reader_or_Gold':True,'eligible_not_automatically_approved':True})
    print(c.read(run/'normal_discovery_summary.json'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);discover(p.parse_args().run.resolve())
