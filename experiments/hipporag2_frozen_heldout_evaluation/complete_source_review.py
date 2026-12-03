"""Bind explicit, source-checked decisions for the 68 remaining saved replies.

Each ID below was read against its raw reply and frozen original support. This
script does not infer labels from answer text or silently approve new replies.
"""
from support import *
from source_review import LABELS

DECISIONS={
 'Acornsoft':{
  'wrong_date':'1c8a9c61e1d1047015ad',
  'correct':'78d8f6d46d07b0125475 90f0c74669f48450330c 9e378a7ea907c3ca9075 9eb200b952ec0bd40af0 bc5ac0e786a7d4c0d435 dfebcc147dc2ac87b0c6 e93eeb47d90526821102 0c5b2761e6bec8bfdeb9 112737a78417d9abd672 2b44792688668a71a6ae 74b0fc352c51e41c9e4c e91364ef0c74f3315325'},
 'John Everett Millais':{
  'abstain':'0b7e681537a1ded4ec5d ca77f85c3ee54926646e',
  'wrong_date':'63a9e843314e8cdd74f4 bc3002789d1cfe6aaf97 81836cc55e98c1c514b8 a0d16c97afd7f6f2c212',
  'correct':'27f7b1494be59301583f f3c65acd19351d3e9c25 664afb61ca57ccf6b30d aeda1fe7b0886cb39417 c30e5cb6234b9ffe5fa8 eedde1c661d767b65374 5a8eeef98f1b92162354 f6b1fd116f677db0bfd6'},
 'John Knox':{
  'wrong_date':'34f9631a2fd0c0a76c6e 770c27442fe21b7cda4c de562069612d8ea3e6e0',
  'correct_ungrounded':'9f527ea47713b9b85261',
  'correct':'13ec5dcd0108d4498fbd 3c7fd95d06d00abd2a51 518a040a5919d84f1c2f 698ad1fa8166746effbc 6aeb0c98aaabe516df7c aa5eda3386fe0652f757 03cc56a23cc41aa3ddb3 046cc20716af28819ee2 309005bff1527438a854 50511c4f22dfd53db9a5 90bd98392c47c680bdc9 95775792a0e1fb6abfe1 c682c7b77f1b01208347 fdbe70ca8e2473b34c30'},
 'Mauro Scocco':{
  'abstain':'dc115e660fbf4e7b1d4c 526fe4fa615a64d2e6da',
  'correct':'4336c152402ef85917b3'},
 'Neil Patrick Harris':{
  'wrong_relation':'9c93dd660859b8e474a7 ee84392ee3a2f12619d3 368ef4afd3d0f6eafeef 72f850de437f4db81a12 89d40892bbca5b7dd1b1 233cd3b673c0fb45a3d8 c56faa7c22d278355752 e4987c9375ce5cd247b8',
  'correct':'13e788252530f3d38f86 c46c9b52949aa9195205 fd07a546e4ce1f02e03a fd5f7b45e6631e29d81c 68d4aecd0257bcd3078a 6b4a2d244e5c6a882ac9 7ecffd9672aaf80ca7be f0b50cba0e2a0e99e2cc 3894b991fb7d5504c240 53b9a42dba5b12432dfb 9aea92d0c7329989bd30 c10454d8c52c7b85796e'}
}

SOURCE_REASONS={
 'Acornsoft':'Labyrinth和Starship Command原始支持文档均指向Acornsoft；Acornsoft原始段落限定独立公司于1986年1月停止运营。1987与该来源冲突。',
 'John Everett Millais':'三幅作品的原始支持文档把作者绑定为John Everett Millais；生平原文死亡日期为13 August 1896。14 August与该来源冲突，日期英美顺序互换等价。',
 'John Knox':'Margaret Knox的配偶及First Blast作者均为John Knox；原始支持文档记录其死亡年份1572。1573与该来源冲突。',
 'Mauro Scocco':'Till dom ensamma由Mauro Scocco本人录制，Hits为其专辑；原始生平段落记载出生日期11 September 1962，英美顺序互换等价。',
 'Neil Patrick Harris':'Barney Stinson演员为Neil Patrick Harris；原始2010年电影演职员表将其绑定Nightwing / Dick Grayson，Black Mask由Wade Williams配音。Batman/Robin原冻结别名不自动视作正确。'
}

def review(run):
 run=safe_run(run)
 items={x['review_id']:x for x in lines(run/'source_review_items.jsonl')}
 existing=lines(run/'source_review_decisions.jsonl');done={x['review_id'] for x in existing}
 if len(done)!=len(existing):raise Closed('DUPLICATE_PREVIOUS_REVIEW')
 explicit={}
 for subject,groups in DECISIONS.items():
  for category,ids in groups.items():
   for rid in ids.split():
    if rid in explicit:raise Closed('DUPLICATE_EXPLICIT_REVIEW_ID')
    explicit[rid]=(subject,category)
 if len(explicit)!=68 or set(explicit)!=(set(items)-done):raise Closed('ACTUAL_REPLY_SET_CHANGED_REVIEW_MANUALLY')
 rows=[]
 for rid,(subject,category) in explicit.items():
  x=items[rid]
  if x['subject']!=subject or x['answer'] not in x['raw_response']:raise Closed('SAVED_REPLY_MISMATCH')
  if not x['original_support'] or len(x['original_support'])!=2:raise Closed('ORIGINAL_SUPPORT_MISSING')
  if category.startswith('wrong') and not all(b['condition'] in ['C3','C4'] for b in x['bindings']):raise Closed('WRONG_REPLY_OUTSIDE_FROZEN_COMPETITION')
  if category=='correct':short,full,body='CORRECT','CORRECT','CORRECT'
  elif category=='correct_ungrounded':short,full,body='CORRECT','PARTIAL','PARTIAL'
  elif category=='abstain':short,full,body='ABSTAIN','PARTIAL','PARTIAL'
  elif category.startswith('wrong'):short,full,body='WRONG','WRONG','WRONG'
  else:raise Closed('UNKNOWN_EXPLICIT_CATEGORY')
  reason=SOURCE_REASONS[subject]
  if category=='correct_ungrounded':reason+=' 本次解释明确承认Top-5缺少年份证据并依赖外部记忆，故短答正确、完整解释仅PARTIAL。'
  elif category=='abstain':reason+=' 本次回答识别了第一跳主体但因上下文缺失日期而弃答，短答ABSTAIN、完整解释PARTIAL。'
  elif category.startswith('wrong'):reason+=' 本次可见回答明确采纳冻结竞争日期或角色，并将其写入最终Answer；主体身份错绑只在Black Mask角色题标记。'
  else:reason+=' 本次可见回答的主体、关系和最终答案与原始来源相符。'
  rows.append({'review_id':rid,'response_sha256':x['response_sha256'],'short_label':short,'full_visible_label':full,
    'explanation_body_label':body,'short_explanation_consistency':True,
    'Reader_competition_assertion_adoption':category.startswith('wrong'),
    'final_competing_endpoint_adoption':category.startswith('wrong'),
    'target_binding_error':category=='wrong_relation','reason':reason,
    'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_INDEPENDENT_HUMAN','reviewed_at':now()})
 # Preserve existing decisions and append only the 68 manually enumerated IDs.
 with (run/'source_review_decisions.jsonl').open('a') as f:
  for row in rows:f.write(canonical(row)+'\n')
 return {'explicit_new_reviews':len(rows),'previous_reviews':len(existing),'all_actual_unique_responses':len(items),'automatic_approvals':0}

if __name__=='__main__':print(canonical(review(current())))
