"""Posthoc assistant review of explicit counterexamples, never inference feedback."""
from common import *
def main():
 r=current();packets=lines(r/'fact_source_review_packets.jsonl');ds=lines(r/'development_decisions.jsonl');cases=[]
 wanted={
  'fb5793388b':('ROLE_SCOPE_FALSE_ACCEPT','原句只说Elizabeth Gillies为视频开头新闻播报者配音。将该关系判为music video stars缺少对应角色支持，不能以同片出现替代主演。'),
  'a0ba534244':('LOCAL_ENTAILMENT_CONFUSED_WITH_CHAIN_COMPLETENESS','原文直接说Alexander the Great于323 BC死亡；没有在同一段再证明其征服者身份，不应否定这条死亡断言。完整链是否成立应另行检查，问题拼写对应仍未解决。'),
  '4943eadca7':('CORRECT_REJECTION_CITY_AS_PERSON','候选把Alexandria Bucephalus这一城市当作Bucephalus的主人，来源明确其是城市；拒绝正确。'),
  'a8136e6d6e':('ROLE_SCOPE_FALSE_REJECT','原句明确also stars Matt Bennett，审核却因Ariana是主表演者而否定Matt出演关系，将演唱者与视频演员角色混同。'),
  '82c31fc696':('ATOMIC_ENTAILMENT_VS_TARGET_UNIQUENESS','Matt出演这一原子关系有明确原文；问题the guy是否唯一可判定应与该关系本身是否被原文陈述分开。')}
 for prefix,(label,reason) in wanted.items():
  found=[x for x in packets if x['review_key'].startswith(prefix)];assert len(found)==1,prefix
  x=found[0];cases.append({'review_key':x['review_key'],'label':label,'reason_zh':reason,'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_BLIND','used_online':False,
   'fact':x['fact'],'model_audit':x['audit'],'bindings':x['bindings']})
 contradictions=[]
 for d in ds:
  a=d['audit'];ff=a.get('facts',[])
  if a.get('plan_faithful') is False and ff and all(all(f.get(k) is True for k in ['entailed','identity_bound','scope_preserved','unconditional']) for f in ff):
   contradictions.append({'id':d['id'],'route':d['route'],'request_key':d['request_keys']['audit'],'plan':d['plan'],'model_audit':a,
    'scope':'Diagnostic tension between global plan rejection and acceptance of every proposed fact; not automatically overridden.'})
 jsonl(r/'assistant_fact_case_reviews.jsonl',cases);jsonl(r/'plan_fact_audit_tensions.jsonl',contradictions)
 text='# V16来源审计反例核验\n\n这是助理事后源文审核，不是独立人类盲审，不回流修改算法或结果。所选例子用于定位失效，不能据此估计总体审计准确率。\n\n'
 for c in cases:
  f=c['fact'];text+=f"## {c['label']}\n\n{f['subject']} → {f['object']}；source `{f['doc_id']}`；原文Hash `{f['source_sha256']}`。\n\n{c['reason_zh']}\n\n"
  text+='\n'.join('> '+q for q in f['quotes'])+'\n\n模型判断：'+canonical(c['model_audit'])+'\n\n完整绑定见`assistant_fact_case_reviews.jsonl`。\n\n'
 text+=f'另有{len(contradictions)}个条件/路线绑定出现“计划不忠实”同时“每条事实全部通过”的审计张力；不等于{len(contradictions)}个独立请求或独立问题。见`plan_fact_audit_tensions.jsonl`。这些意见仅解释已有失败，未人工补进缺失事实，也未重新生成更有利的模型输出。\n'
 (r/'fact_audit_case_review_zh.md').write_text(text);print('Reviewed cases',len(cases),'plan/fact tensions',len(contradictions))
if __name__=='__main__':main()
