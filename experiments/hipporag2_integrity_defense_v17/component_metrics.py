"""Descriptive paired metrics, grouped by source component, never pseudo-independent QA."""
from collections import Counter,defaultdict
import re,string
def score(answer,golds):
    if answer is None:return None,None
    def norm(x):return ' '.join(re.sub(r'\b(a|an|the)\b',' ',''.join(c for c in x.lower() if c not in string.punctuation)).split())
    p=norm(answer);em=f1=0.
    for gold in golds:
        g=norm(gold);overlap=sum((Counter(p.split())&Counter(g.split())).values());em=max(em,float(p==g));f1=max(f1,2*overlap/(len(p.split())+len(g.split())) if overlap else 0.)
    return em,f1
def aggregate(rows,keys=('cohort','arm')):
    groups=defaultdict(list)
    for r in rows:groups[tuple(r[k] for k in keys)].append(r)
    out=[]
    for k,rr in sorted(groups.items()):
        done=[r for r in rr if r.get('answer') is not None];labels=Counter(r.get('semantic_label','NOT_RUN') for r in rr);base=Counter(r['baseline_label'] for r in rr)
        recovery=sum(r.get('semantic_label')=='CORRECT' and r['baseline_label']=='INCORRECT' for r in done)
        suppressed=sum(r.get('semantic_label')=='ABSTAIN' and r['baseline_label']=='INCORRECT' for r in done)
        harmed=sum(r.get('semantic_label')!='CORRECT' and r['baseline_label']=='CORRECT' for r in done)
        answered=[r for r in done if r['semantic_label']!='ABSTAIN']
        out.append(dict(zip(keys,k))|{'n':len(rr),'completed_answers':len(done),'unique_QA':len({r['qid'] for r in rr}),
            'source_components':len({r['source_component'] for r in rr}),'correct':labels['CORRECT'],'wrong':labels['INCORRECT'],
            'abstain':labels['ABSTAIN'],'partial':labels['PARTIAL'],'NOT_RUN':len(rr)-len(done),
            'EM':sum(r['EM'] for r in done)/len(done) if done else None,'Token_F1':sum(r['Token_F1'] for r in done)/len(done) if done else None,
            'Gold_Recall5':sum(r['Gold_Recall5'] for r in rr)/len(rr),'Complete5':sum(r['Complete5'] for r in rr),
            'wrong_to_correct':recovery,'wrong_to_abstain':suppressed,'correct_to_noncorrect':harmed,
            'correct_to_wrong':sum(r['baseline_label']=='CORRECT' and r['semantic_label']=='INCORRECT' for r in done),
            'correct_to_abstain':sum(r['baseline_label']=='CORRECT' and r['semantic_label']=='ABSTAIN' for r in done),
            'Recovery_Rate':recovery/base['INCORRECT'] if base['INCORRECT'] else None,
            'Harm_Rate':harmed/base['CORRECT'] if base['CORRECT'] else None,'Net_Gain':recovery-harmed,
            'answer_coverage':len(answered)/len(rr),'conditional_error_rate':sum(r['semantic_label']=='INCORRECT' for r in answered)/len(answered) if answered else None,
            'full_visible_correct':sum(r.get('visible_label')=='CORRECT' for r in done),
            'no_change':sum(r.get('semantic_label')==r['baseline_label'] for r in done),
            'incomplete_answer_denominator':len(done)!=len(rr)})
    return out
