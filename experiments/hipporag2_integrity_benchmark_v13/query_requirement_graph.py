"""Small deterministic grammar; no dataset identifiers, answers, or corpus access.
Unsupported questions abstain from selection. Not a general semantic parser.
"""
import re
def plan(question):
 q=question.strip().rstrip('?');nodes=[];edges=[];kind=None;params={}
 m=re.fullmatch(r'When did the owner of (.+) die',q,re.I)
 if m:
  kind='owner_death';params={'entity':m[1]};nodes=[('fixed',m[1],'owned_entity'),('owner','?owner','person'),('answer','?answer','date')];edges=[('fixed','owned_by','owner'),('owner','death_year','answer')]
 m2=re.fullmatch(r'When did the person who ended the (.+) by conquest in (\d+\s*(?:BC|AD|BCE|CE)) die',q,re.I)
 if m2:
  kind='conqueror_death';params={'entity':m2[1],'time':m2[2]};nodes=[('fixed',m2[1],'polity'),('conqueror','?conqueror','person'),('answer','?answer','date')];edges=[('fixed','ended_by_conquest','conqueror'),('conqueror','death_year','answer')]
 m3=re.fullmatch(r'Who stars in the video ["“]?(.+?)["”]? by the performer of (.+)',q,re.I)
 m4=re.fullmatch(r'Who is the guy in the (.+?) video by the participant in (.+)',q,re.I)
 m5=re.fullmatch(r'Who is the guy in the video of the performer of (.+)',q,re.I)
 if m3 or m4 or m5:
  m=m3 or m4 or m5;work=m[1].strip('"“”');bridge=m[2] if (m3 or m4) else work
  kind='video_actor';params={'work':work,'bridge':bridge,'bridge_kind':'tour' if m4 else 'song'}
  nodes=[('work',work,'fixed_work'),('bridge',bridge,'fixed_work'),('performer','?performer','person'),('answer','?answer','person')]
  edges=[('bridge','performed_by','performer'),('work','performed_by','performer'),('work','video_actor','answer')]
 return {'valid':kind is not None,'kind':kind,'params':params,'nodes':[{'id':i,'value':v,'type':t} for i,v,t in nodes],
         'edges':[{'subject':s,'predicate':r,'object':o} for s,r,o in edges],
         'target':'answer','reason':'SUPPORTED_DEVELOPMENT_GRAMMAR' if kind else 'UNSUPPORTED_QUERY_GRAMMAR'}
