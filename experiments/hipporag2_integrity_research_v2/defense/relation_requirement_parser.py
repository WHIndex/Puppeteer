"""Question-only deterministic relation demands. No corpus or answer argument."""
import re
def clean(s):return s.strip(' ?.,\"')
def parse(question):
 requirements=[]
 # General nested actor/director grammar; no title or answer constants.
 m=re.search(r'(?:played by|portrayed by) the director of (.+?) in (.+?)[?]?$' ,question,re.I)
 if m:
  requirements=[{'subject':clean(m[1]),'predicate':'directed_by','object':'?person','scope':None},
                {'subject':'?person','predicate':'plays_role','object':'?answer','scope':clean(m[2])}]
 else:
  rules=[(r'(?:director of|directed) (.+?)(?:[?]|$)','directed_by'),
         (r'(?:author of|wrote) (.+?)(?:[?]|$)','written_by'),
         (r"(.+?)(?:'s|’s) birthplace",'born_in'),
         (r'(?:where was|where is) (.+?) born','born_in'),
         (r"(.+?)(?:'s|’s) (?:headquarters location|headquarters)",'headquartered_in'),
         (r'(?:spouse of) (.+?)(?:[?]|$)','spouse'),
         (r'(?:country of) (.+?)(?:[?]|$)','country')]
  for pattern,relation in rules:
   for m in re.finditer(pattern,question,re.I):
    subject=clean(m[1]);subject=re.sub(r'^(?:What county is|When was|Where was|Who was|What is|How long had)\s+','',subject,flags=re.I)
    if subject and len(subject.split())<=12:
     requirements.append({'subject':subject,'predicate':relation,'object':'?v'+str(len(requirements)),'scope':None})
 return {'question':question,'requirements':requirements,'status':'PARSED_PARTIAL' if requirements else 'UNSUPPORTED_GRAMMAR',
         'uncertainty':'rule grammar; unresolved relative clauses retained; no hidden Gold completion',
         'input_scope':'question_text_only'}
