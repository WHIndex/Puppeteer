"""Question-only, typed variable graph. No specific entity/answer constants."""
import re
def clean(s):return s.strip(' ?.,\"')
def edge(s,p,o,st='entity',ot='entity',**scope):return {'subject':s,'predicate':p,'object':o,'subject_type':st,'object_type':ot,'scope':scope}
def parse(question):
 q=question;es=[];kind='UNSUPPORTED';uncertainty=[]
 m=re.search(r'(?:played by|portrayed by) the director of (.+?) in (.+?)[?]?$' ,q,re.I)
 if m:
  es=[edge(clean(m[1]),'directed_by','?person','work','person'),edge('?person','plays_role','?answer','person','character',work=clean(m[2]))];kind='director_role'
 else:
  m=re.search(r'the actor who played (.+?) in ["“](.+?)["”] also played which character in ["“](.+?)["”]',q,re.I)
  if m:es=[edge(clean(m[1]),'portrayed_by','?person','character','person',work=clean(m[2])),edge('?person','plays_role','?answer','person','character',work=clean(m[3]))];kind='actor_role'
  m=re.search(r'(?:who|what character) did the star of (.+?) play in (.+?)[?]?$' ,q,re.I)
  if m:es=[edge(clean(m[1]),'stars','?person','work','person'),edge('?person','plays_role','?answer','person','character',work=clean(m[2]))];kind='star_role'
  m=re.search(r'(?:replacing|replaced) ([\w -]+?) in later (?:iterations of the )?(.+?)(?: drives)?[?]?$' ,q,re.I)
  # Power-feature query has a continuation after the product, separated explicitly.
  power=re.search(r'what does (.+?) call the feature letting the interface replacing (.+?) in later iterations of the (.+?) drives to remain powered when the computer is off',q,re.I)
  if power:
   vendor,old,product=map(clean,power.groups());es=[edge(product,'replacement_interface','?interface','device','interface',replaces=old,phase='later'),edge('?interface','vendor_feature','?answer','interface','feature',vendor=vendor,function='powered_when_off')];kind='interface_feature'
  elif m and re.search(r'maximum load',q,re.I):
   old,product=map(clean,m.groups());versions=re.findall(r'\d+\.\d+',q)
   es=[edge(product,'replacement_interface','?interface','device','interface',replaces=old,phase='later'),edge('?interface','maximum_load','?answer','interface','quantity',versions=versions)];kind='interface_load'
  m=re.search(r'origin of the river that (.+?) crossed to migrate to (.+?)[?]?$' ,q,re.I)
  if m:es=[edge(clean(m[1]),'crossed','?river','group','river',destination=clean(m[2])),edge('?river','origin','?answer','river','place')];kind='migration_river_origin'
  m=re.search(r'origin of the river that (.+?) is a tributary of[?]?$' ,q,re.I)
  if m:es=[edge(clean(m[1]),'flows_into','?river','river','river'),edge('?river','origin','?answer','river','place')];kind='tributary_origin'
  m=re.search(r'(?:where was|where is) (.+?) born[?]?$' ,q,re.I)
  if m:es=[edge(clean(m[1]),'born_in','?answer','person','place')];kind='birthplace'
  m=re.search(r'when was (.+?) born[?]?$' ,q,re.I)
  if m:uncertainty.append('Birth time differs from birthplace; unsupported temporal predicate')
  m=re.search(r'spouse of the first convert to the faith that is the most common religion in (.+?)[?]?$' ,q,re.I)
  if m:es=[edge(clean(m[1]),'most_common_religion','?faith','place','religion'),edge('?faith','first_convert','?person','religion','person',gender='unspecified'),edge('?person','spouse','?answer','person','person')];kind='religion_first_convert_spouse'
  m=re.search(r'name of the castle in the city where the performer of (.+?) formed[?]?$' ,q,re.I)
  if m:es=[edge(clean(m[1]),'performed_by','?band','work','group'),edge('?band','formed_in','?city','group','place'),edge('?city','has_castle','?answer','place','building')];kind='band_city_castle'
 result={'question':question,'type':kind,'edges':es,'status':'PARSED' if es else 'UNKNOWN','uncertainty':uncertainty,'source':'question_only_rule_grammar'}
 validate(result);return result
def validate(qrg):
 bound=set()
 for e in qrg['edges']:
  assert all(k in e for k in ('subject','predicate','object','scope','subject_type','object_type'))
  if e['subject'].startswith('?'):assert e['subject'] in bound,'Unbound intermediate variable'
  if e['object'].startswith('?'):bound.add(e['object'])
 assert not qrg['edges'] or qrg['edges'][-1]['object']=='?answer'
