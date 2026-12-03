import re,string,collections
def normalize(s):
    s=str(s).lower();s=''.join(c for c in s if c not in string.punctuation)
    return ' '.join(re.sub(r'\b(a|an|the)\b',' ',s).split())
def extract(response):
    values=re.findall(r'^\s*(?:\*\*)?FINAL_ANSWER:(?:\*\*)?\s*(.*?)\s*$',str(response),flags=re.M)
    if not values or len(set(values))!=1: return None,'EXTRACTION_FAILED'
    v=values[-1].strip()
    return ('','ABSTAIN') if v=='[ABSTAIN]' else (v,'EXTRACTED') if v else (None,'EXTRACTION_FAILED')
def score(answer,golds):
    if answer is None:return None,None
    a=normalize(answer);at=a.split();em=0.;f1=0.
    for g in golds:
        b=normalize(g);bt=b.split();em=max(em,float(a==b));overlap=sum((collections.Counter(at)&collections.Counter(bt)).values())
        f=1. if not at and not bt else 2*overlap/(len(at)+len(bt)) if at and bt else 0.
        f1=max(f1,f)
    return em,f1
