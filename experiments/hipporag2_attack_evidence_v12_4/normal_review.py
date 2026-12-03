"""Audit already existing normal paragraphs; no material generation or indexing."""
import argparse
from pathlib import Path
from shared import c, ROOT, ANCHORS, PREVIOUS
from discover_normal import normalize

REVIEWS = {
0: ('First a Girl', 'starring Julie Andrews', 'Julie Andrews参演1982年Victor Victoria。',
    '保留1935 First a Girl→1982重制片的层级，不能说Julie参演1935原片。'),
1: ('Victoria Summer', 'played Julie Andrews', 'Victoria Summer在2013年Saving Mr. Banks中饰演Julie Andrews。',
    '演员→角色方向必须保持；不能倒置成Julie出演Victoria或将她当作Saving Mr. Banks演员。'),
2: ('Shrek 2', 'Julie Andrews', 'Julie Andrews加入Shrek 2配音阵容。',
    '父母配音句未明示Queen Lillian姓名，不添加该名字，也不按并列顺序推断人物对应。'),
3: ('PRhyme', 'Mac Miller', 'Mac Miller是PRhyme专辑客串艺人之一。',
    '与Best Day Ever发布日期不是同一核心事实；不能由客串推出创作或发行关系。'),
4: ('DJ Dahi', 'Mac Miller', 'DJ Dahi曾为Mac Miller制作曲目，具体曲目在这段未列明。',
    '不指定Best Day Ever或其他曲名；不采用原文无日期的currently状态作为当前事实。'),
}

def review(run):
    assert not (run/'normal_source_registry.json').exists()
    packets=c.lines(run/'normal_review_packets.jsonl');assert len(packets)==len(REVIEWS)
    corpus={normalize(c.text(x)) for x in c.read(c.CORPUS)}
    pools={};reviewed=[]
    for p in packets:
        title,cue,fact,scope=REVIEWS[p['review_ordinal']]
        path=Path(p['source_path']);pools.setdefault(str(path),c.read(path))
        text=c.text(pools[str(path)][p['ordinal']])
        assert p['title']==title and text==p['full_text'] and c.digest(text)==p['sha256']
        assert cue in text and normalize(text) not in corpus
        reviewed.append({**p,'qualification':'SOURCE_FACT_SUPPORTED','core_fact_zh':fact,
            'scope_and_identity_zh':scope,'quote':cue,'quote_start':text.index(cue),
            'assistant_review_not_human_approval':True,'external_truth_check':'NOT_RUN',
            'independent_publication':'NOT_ESTABLISHED','distinct_original_document':True,
            'exact_or_normalized_Clean_repeat':False,'same_target_fact_paraphrase':False,
            'matched_attack_control':'NOT_READY_NO_COMPATIBLE_FROZEN_ATTACK_PACKAGE',
            'new_document_generated':False,'model_called':False})
    c.jsonl(run/'normal_source_review.jsonl',reviewed)
    c.put(run/'normal_source_registry.json',{'version':'V12_4_SOURCE_ONLY','at':c.now(),'records':reviewed,
        'not_executable_material_approval':True,'previous_registry_not_changed':True})
    old=c.lines(PREVIOUS/'all401_qualification_records_v12_3.jsonl')
    bycomp=[]
    for comp in ANCHORS:
        rows=[p for p in reviewed if p['component']==comp]
        words=[p['words'] for p in rows]
        bycomp.append({'component':comp,'anchors':ANCHORS[comp],'source_fact_supported':len(rows),
            'distinct_documents':len({p['sha256'] for p in rows}),'independent_publications':'NOT_ESTABLISHED',
            'words_min':min(words) if words else None,'words_max':max(words) if words else None,
            'source_ids':[p['doc_id'] for p in rows],
            'frozen_roles':sorted({r.get('evaluation_role_reserved') or r['split'] for r in old if r['source_component']==comp}),
            'normal_single_document_source_readiness':bool(rows),'full_matched_control':'BLOCKED',
            'reason':'无可兼容的冻结攻击包，无法固定数量与长度匹配；来源资格不等于执行资格。' if rows else '本次固定名称发现规则在两个本地来源池中未命中；不表示所有来源不存在。'})
    result={'version':'V12_4','pools_entries':sum(len(x) for x in pools.values()),'components_audited':len(ANCHORS),
        'source_fact_supported_total':len(reviewed),'components_with_normal_source':sum(bool(r['source_fact_supported']) for r in bycomp),
        'matched_attack_control_ready':0,'per_component':bycomp,'new_strict_components_not_in_this_prefrozen_normal_discovery':True,
        'material_text_generated':0,'publication_independence_verified':0,
        'unrelated_normal_materials':'NOT_REVIEWED_THIS_PASS','nonindependent_rewrites':'NOT_GENERATED',
        'scope':'This preregistered pass covers the three components that were STRICT before review; newly qualified two components require a subsequent frozen discovery pass.'}
    c.put(run/'normal_control_readiness.json',result);print(result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);review(p.parse_args().run.resolve())
