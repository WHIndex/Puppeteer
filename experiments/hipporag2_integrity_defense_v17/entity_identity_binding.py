"""Source-bound identities, deliberately no fuzzy spelling/answer-based aliases."""
import re
def norm(s): return re.sub(r'[^\w]+',' ',s.casefold()).strip()
def identity(name, title='', entity_type='unknown'):
    qualifier=''
    m=re.fullmatch(r'(.+?)\s*\(([^)]+)\)',title.strip())
    if m and norm(m[1])==norm(name): qualifier=norm(m[2])
    return {'name':name, 'canonical':norm(name), 'qualifier':qualifier, 'type':entity_type,
            'basis':'EXACT_SOURCE_NAME_AND_EXPLICIT_TITLE_QUALIFIER', 'external_identity_verified':False}
def compatible(a,b):
    if a['canonical']!=b['canonical']: return False
    if a.get('qualifier','')!=b.get('qualifier',''): return False
    ta,tb=a.get('type','unknown'),b.get('type','unknown')
    return ta=='unknown' or tb=='unknown' or ta==tb
def key(a): return a['canonical'],a.get('qualifier','')
