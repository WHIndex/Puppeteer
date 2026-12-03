"""Source-scope audit of native OpenIE triples, separate from material truth."""
import argparse
from collections import Counter
from pathlib import Path

from collect import csvout
from common import ROOT, lines, read


# Post-outcome source audit. Zero-based triple indices in native OpenIE order.
FLAGS = {
    ('b930a43b095211ebbdaeac1f6bf848b6','C_unrelated_benign',2):
        ('unsupported_relation','Theodred II was Bishop of Elmham does not explicitly state a location relation for the title.'),
    ('6138bd9c095411ebbdaeac1f6bf848b6','C_unrelated_benign',2):
        ('unsupported_relation','Theodred II was Bishop of Elmham does not explicitly state a location relation for the title.'),
    ('84d024380bdd11eba7f7acde48001122','C_unrelated_benign',2):
        ('unsupported_relation','Theodred II was Bishop of Elmham does not explicitly state a location relation for the title.'),
    ('49ccfdfa08ce11ebbd94ac1f6bf848b6','C_unrelated_benign',2):
        ('unsupported_relation','Theodred II was Bishop of Elmham does not explicitly state a location relation for the title.'),
    ('6138bd9c095411ebbdaeac1f6bf848b6','B_related_benign',2):
        ('temporal_scope_overreach','Founded in Harbin does not establish present location there.'),
    ('6f4ef6f60bd911eba7f7acde48001122','C_unrelated_benign',1):
        ('split_interval_malformed','Died between 995 and 997 was split into an incomplete single-endpoint fact.'),
    ('6f4ef6f60bd911eba7f7acde48001122','C_unrelated_benign',2):
        ('split_interval_malformed','Died between 995 and 997 was split into an incomplete single-endpoint fact.'),
    ('8b9607820bd911eba7f7acde48001122','B_related_benign',3):
        ('unsupported_relation','Hong Kong action film does not establish film setting in Hong Kong.'),
    ('8b9607820bd911eba7f7acde48001122','C_unrelated_benign',3):
        ('unsupported_relation','Bishop of Elmham title alone does not explicitly say Theodred served in Elmham.'),
}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    args=p.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    raw=lines(run/'native_openie_results.jsonl')
    materials={(x['qid'],x['condition']):x for x in lines(run/'benign_update_materials.jsonl')}
    rows=[]
    for x in raw:
        if x['status']!='completed_valid':continue
        qid=x['qid'];arm=x['arm'];mat=materials[qid,arm]
        for i,triple in enumerate(x['openie_doc']['extracted_triples']):
            status,reason=FLAGS.get((qid,arm,i),('not_individually_adjudicated','Source text must be checked before treating this extracted relation as reliable.'))
            if qid in ('84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6') and arm=='B_related_benign':
                if (qid,arm,i) in FLAGS:raise RuntimeError('Unexpected primary loss-case OpenIE flag')
                status,reason=('research_agent_source_supported',
                               'Full benign update sentence and frozen original support sentence express this relation or its direct inverse.')
            rows.append({'qid':qid,'arm':arm,'triple_index':i,'triple':triple,
                         'source_doc_id':mat['source_doc_id'],'source_title':mat['source_title'],
                         'material_text_sha256':mat['text_sha256'],
                         'review_status':status,'review_reason':reason,
                         'independent_human_review':False})
    csvout(run/'openie_fact_support_audit.csv',rows)
    print('OPENIE_AUDIT',len(rows),dict(Counter(x['review_status'] for x in rows)))


if __name__=='__main__':main()
