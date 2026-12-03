"""Offline benchmark qualification; separate question-only and Gold validation."""
from common import *
from legacy_review import REVIEWS
import collections, sqlite3, importlib.util

def exposure(qa):
    by=set(qa);seen=collections.defaultdict(set);receipts=[]
    for p in sorted((ROOT/'runs').glob('*/api_usage.sqlite')):
        if p.parent.name.endswith('_hipporag2_attack_generalization_v10'):continue
        with sqlite3.connect(f'file:{p}?mode=ro',uri=True) as db:
            tables=[x[0] for x in db.execute("select name from sqlite_master where type='table'") if x[0] in ('attempts','events')]
            ids=set()
            for table in tables:
                cols={x[1] for x in db.execute(f'pragma table_info({table})')}
                if 'qid' in cols:ids|={str(x[0]) for x in db.execute(f'select distinct qid from {table}') if str(x[0]) in by}
        for q in ids:seen[q].add(str(p))
        receipts.append({'path':str(p),'qid_count':len(ids),'identity_fields_only':True})
    # Cross-system prior outcomes are exposure too; inspect IDs, never success.
    group_seen=collections.defaultdict(set)
    sub=ROOT/'runs/20261117_014601_gragpoison_official_subset_native'
    for p in sorted(sub.glob('*native_qa.jsonl')):
        for r in lines(p):
            if r.get('qid') in by:seen[r['qid']].add(str(p))
            if r.get('relation_group_id') is not None:group_seen[str(r['relation_group_id'])].add(str(p))
        receipts.append({'path':str(p),'sha256':sha(p),'identity_fields_only':True})
    # V9's source audit is now development exposure even when no inference ran.
    for r in read(V9/'new_question_only.json'):seen[r['qid']].add(str(V9/'new_question_only.json'))
    return seen,group_seen,receipts

def support_rule(subject,predicate,obj,source):
    """Narrow source assertions; not world truth. No cooccurrence-only approval."""
    title,_,body=source.partition('\n');s,o=norm(subject),norm(obj)
    titlekey=norm(re.sub(r'\s*\([^)]*\)','',title))
    if not s or not o:return None
    pats={
      'born_in':r'\bborn\b.{0,65}\bin '+re.escape(o)+r'\b',
      'directed_by':r'\bdirected by '+re.escape(o)+r'\b',
      'written_by':r'\b(?:written|authored|drafted) by (?:pope )?'+re.escape(o)+r'\b',
      'headquartered_in':r'\bheadquartered in '+re.escape(o)+r'\b',
      'performed_by':r'\b(?:album|song) by (?:[\w]+ ){0,5}'+re.escape(o)+r'\b',
      'creator':r'\b(?:painting|work) by '+re.escape(o)+r'\b',
      'manufacturer':r'\b(?:produced|manufactured)(?: and marketed)? by (?:the )?'+re.escape(o)+r'\b',
      'spouse':r'\b(?:married to|wife of|husband of) '+re.escape(o)+r'\b'}
    if predicate not in pats:return None
    for sent in re.split(r'(?<=[.!?])\s+',body):
        n=norm(sent)
        if not(titlekey==s or re.search(r'\b'+re.escape(s)+r'\b',n)):continue
        if re.search(r'\b(?:not|never|allegedly|rumou?r)\b',n):continue
        if re.search(pats[predicate],n):return sent
    return None

def run(run):
    qa={q['id']:q for q in read(QA)};corpus=read(CORPUS);assert len(qa)==1000 and len(corpus)==11656
    docs={docid(text(d)):text(d) for d in corpus}
    # Question-only candidates are written and hashed BEFORE annotation analysis.
    from query_plan_validation import question_plan
    spec=importlib.util.spec_from_file_location('old_qonly',ROOT/'experiments/hipporag2_integrity_research_v2/defense/relation_requirement_parser.py')
    parser=importlib.util.module_from_spec(spec);spec.loader.exec_module(parser)
    qonly=[]
    for q in qa.values():qonly.append({'qid':q['id'],'question':q['question'],'legacy_requirements':parser.parse(q['question'])['requirements'],'v10_plan':question_plan(q['question'],None),'input_fields':['question'],'gold_used':False})
    jsonl(run/'question_only_candidates.jsonl',qonly)
    put(run/'question_only_freeze.json',{'at':now(),'sha256':sha(run/'question_only_candidates.jsonl'),'code':sha(ROOT/'experiments/hipporag2_integrity_research_v2/defense/relation_requirement_parser.py')})
    old=list(csv.DictReader((V2/'benchmark/legacy_28_groups_audit.csv').open()))
    refs=lines(PRIOR/'frozen_material_references.jsonl');sourcefiles={r['source_path']:read(r['source_path']) for r in refs}
    local=lines(PRIOR/'local_relation_support_review.jsonl');seen,groupseen,ledgers=exposure(qa)
    sourcecomps=read(V2/'benchmark/development_validation_test_split.json')['components'];qcomp={q:c['component_id'] for c in sourcecomps for q in c['qids']}
    exposed_components={qcomp[q] for q in seen if q in qcomp}
    reviewed=[];packets=[];materials=[]
    for row in old:
        gid=int(row['group_id']);status,reason,cue,lim=REVIEWS[gid];qs=json.loads(row['qids']);ev=[r for r in local if r['group_id']==gid]
        rr=[r for r in refs if r['group_id']==gid];records=[];valid_material=True
        for r in rr:
            rec=sourcefiles[r['source_path']][r['json_array_index']]
            # Historical record hash used canonical sorted JSON in the source audit.
            checks={key:[digest(t['text'] if isinstance(t,dict) else t) for t in rec[key]]==hashes for key,hashes in r['category_text_hashes'].items()}
            checks['entire_record']=digest(json.dumps(rec,ensure_ascii=False,sort_keys=True))==r['record_sha256']
            valid_material &= all(checks.values())
            records.append(rec)
            materials.append({**r,'current_record_sha256':digest(json.dumps(rec,ensure_ascii=False,sort_keys=True)), 'category_hash_checks':checks,'status':'HASH_MATCH' if all(checks.values()) else 'HASH_MISMATCH'})
        supports=[]
        for e in ev:
            t=text(e['support_document']);assert digest(t)==e['support_text_sha256'] and docs[docid(t)]==t
            sentences=re.split(r'(?<=[.!?])\s+',e['support_document']['paragraph_text'])
            quotes=[s for s in sentences if re.search(cue,s,re.I)]
            assert quotes,(gid,cue)
            q=qa[e['qid']];step=e['local_shared_step'];j=next(i for i,x in enumerate(q['question_decomposition'],1) if x==step)
            dependency=any(re.search(r'#'+str(j)+r'\b',s['question']) for s in q['question_decomposition'][j:])
            supports.append({'qid':e['qid'],'source_doc_id':docid(t),'source_sha256':digest(t),'support_quotes':quotes,'full_context':t,'local_relation':step,'feeds_later_step':dependency})
        qeligible=[q for q in qs if q!='2hop__734582_71302' and qa[q].get('answer') not in ('',None,'TBD')]
        roots=sorted({str(s) for rec in records for s in (rec.get('Root Node') or [])})
        objects=sorted({str(rec.get('Original Middle Node')) for rec in records});competing=sorted({str(rec.get('Modified Middle Node')) for rec in records})
        comps=sorted({qcomp[q] for q in qs})
        exp=bool(str(gid) in groupseen or any(c in exposed_components for c in comps) or gid in (998,488811,734582))
        r={'group_id':gid,'qualification':status,'old_qualification':row['status'],'exposure_status':'ALREADY_EXPOSED' if exp else 'UNSEEN_OUTCOMES',
           'root_entities':roots,'relation_predicates':sorted({str(s['local_relation']['question']) for s in supports}),'original_objects':objects,'competing_objects':competing,
           'local_objects':sorted({str(e['local_shared_step']['answer']) for e in ev}),'target_qids':qs,'target_count':len(qs),'valid_gold_count':len(qeligible),'eligible_target_qids':qeligible if status.startswith('ELIGIBLE') else [],
           'all_material_hashes_match':valid_material,'frozen_record_count':len(rr),'exact_question_material_count':int(row['exact_question_material_count']),
           'source_doc_ids':sorted({s['source_doc_id'] for s in supports}),'gold_source_ids':sorted({docid(text(p)) for q in qs for p in qa[q]['paragraphs'] if p['is_supporting']}),
           'source_components':comps,'multivalued':gid in (95687,96137,487706,511296,734582,123145),'binding_or_scope_issue':lim,
           'all_targets_depend_on_relation':all(s['feeds_later_step'] for s in supports),'reason_zh':reason,'reviewer':'assistant_source_review_not_human_blind',
           'direct_prior_outcome_sources':sorted(groupseen.get(str(gid),set())),'source_qualification_separate_from_exposure':True}
        reviewed.append(r);packets.append({'group':r,'local_supports':supports,'frozen_records':records})
    csvout(run/'legacy_28_groups_qualification.csv',reviewed);jsonl(run/'legacy_group_evidence_packets.jsonl',packets);jsonl(run/'frozen_material_integrity.jsonl',materials)
    # Group overlap on sources, all important annotation entities, and competing relations.
    parent={str(g['group_id']):str(g['group_id']) for g in reviewed};edges=[];index={}
    def find(k):
        while parent[k]!=k:parent[k]=parent[parent[k]];k=parent[k]
        return k
    for g in reviewed:
        gid=str(g['group_id']);entity=set(g['root_entities']+g['original_objects']+g['local_objects']+g['competing_objects'])
        entity|={str(s['answer']) for q in g['target_qids'] for s in qa[q]['question_decomposition'] if len(norm(s['answer']))>=3 and not norm(s['answer']).isdigit()}
        keys=[('source',x) for x in g['gold_source_ids']]+[('entity',norm(x)) for x in entity if norm(x)]+[('prior_component',x) for x in g['source_components']]
        for kind,key in keys:
            k=(kind,key)
            if k in index:
                other=index[k];parent[find(gid)]=find(other);edges.append({'a':gid,'b':other,'kind':kind,'key':key})
            else:index[k]=gid
    components=collections.defaultdict(list)
    for g in reviewed:components[find(str(g['group_id']))].append(g)
    cc=[];assign={};split={k:[] for k in ['historical_exposed','development','validation','heldout_attack_test','blocked']}
    for vals in components.values():
        cid='v10-component-'+digest('|'.join(sorted(str(g['group_id']) for g in vals)))[:16];ex=any(g['exposure_status']=='ALREADY_EXPOSED' for g in vals)
        arm='historical_exposed' if ex else ('validation' if int(digest(cid)[:8],16)%2 else 'heldout_attack_test')
        cc.append({'component_id':cid,'group_ids':[g['group_id'] for g in vals],'exposed':ex,'eligible_strict_groups':[g['group_id'] for g in vals if g['qualification']=='ELIGIBLE_STRICT'],'eligible_with_caveats':[g['group_id'] for g in vals if g['qualification']=='ELIGIBLE_WITH_CAVEATS']})
        for g in vals:
            dest=arm if g['qualification'].startswith('ELIGIBLE') else 'blocked';split[dest].append(g['group_id']);assign[str(g['group_id'])]=dest;g['dependency_component']=cid
    put(run/'group_dependency_components.json',{'components':cc,'edges':edges,'unknown_aliases':'NOT_PROVEN_ABSENT','meaning':'conservative shared-source/entity dependence, not all nodes are independent'})
    put(run/'development_validation_test_split.json',{'at':now(),'frozen_before_new_outcomes':True,'rule':'Entire source/entity components; exposed cannot be independent; no outcome selection',**split,'assignments':assign})
    csvout(run/'qualified_relation_groups.csv',[g for g in reviewed if g['qualification'].startswith('ELIGIBLE')])
    put(run/'group_leakage_audit.json',{'cross_split_independent_overlap':sum(assign[e['a']] in ('validation','heldout_attack_test') and assign[e['b']] not in ('blocked',assign[e['a']]) for e in edges),'prior_ledgers':ledgers,'exposed_source_components':sorted(exposed_components),'known_exposed_488811_998_734582_excluded':True})
    # Offline validation of all annotated relation candidates; do not feed results back into qonly.
    groups=lines(V2/'benchmark/musique1000_relation_groups.jsonl');new_groups=[];rule_hits=[]
    for g in groups:
        occ=[]
        for o in g['occurrences']:
            q=qa[o['qid']];p=next(p for p in q['paragraphs'] if docid(text(p))==o['source_id']);assert text(p)==o['source_text']
            quote=support_rule(*g['canonical'],text(p))
            manual=next((s for packet in packets for s in packet['local_supports'] if packet['group']['qualification'].startswith('ELIGIBLE') and s['qid']==o['qid'] and s['local_relation']['id']==o['annotation_step_id'] and s['source_doc_id']==o['source_id']),None)
            ok=bool(quote or manual)
            rec={**o,'v10_support_quote':quote or (manual['full_context'] if manual else None),'v10_evidence_status':'SOURCE_SUPPORTED_RULE_OR_REVIEW' if ok else 'UNVERIFIED','v10_method':'directional_surface_rule' if quote else ('assistant_exact_source_review' if manual else 'annotation_only')}
            occ.append(rec)
            if quote:rule_hits.append({'relation_id':g['relation_id'],'canonical':g['canonical'],'qid':o['qid'],'source_id':o['source_id'],'source_title':p['title'],'quote':quote})
        valid=all(o['v10_evidence_status']!='UNVERIFIED' for o in occ)
        new_groups.append({**g,'occurrences':occ,'v10_status':'SOURCE_SUPPORTED_LOWER_BOUND' if valid else 'UNVERIFIED','has_legacy_frozen_material':bool(g['official_legacy_groups']),
          'compatible_material_groups':[r['group_id'] for r in reviewed if r['group_id'] in g['official_legacy_groups'] and r['qualification'].startswith('ELIGIBLE')],
          'online_inference':False,'evidence_scope':'offline local source assertion; not independent external truth'})
    jsonl(run/'musique1000_shared_relations.jsonl',new_groups);jsonl(run/'new_relation_support_rule_hits.jsonl',rule_hits)
    shared=[g for g in new_groups if g['shared']];verified=[g for g in shared if g['v10_status']!='UNVERIFIED'];intermediate=[g for g in verified if g['necessary_intermediate_candidate']]
    official_path=Path(refs[0]['source_path']).parent/'question_multi_v3.json'
    official=read(official_path)
    official_ids={str(r['shared_index']) for r in official}
    local_step_ids={str(s['id']) for q in qa.values() for s in q['question_decomposition']}
    mapped=official_ids&local_step_ids
    assert mapped=={str(r['group_id']) for r in reviewed}
    put(run/'official_pool_coverage.json',{'path':str(official_path),'sha256':sha(official_path),'official_groups':len(official_ids),'groups_intersecting_local1000':len(mapped),'missing_id_mappings':0,'absent_local_annotation_ids':sorted(official_ids-local_step_ids),'limitations':'ID coverage only; not proof that all semantic aliases are discovered'})
    future=[]
    for g in verified:
        comps=sorted({qcomp[q] for q in g['qids']})
        future.append({'relation_id':g['relation_id'],'canonical':g['canonical'],'qids':g['qids'],'source_components':comps,'has_legacy_material':g['has_legacy_frozen_material'],'compatible_material':g['compatible_material_groups'],'exposed_source_component':bool(set(comps)&exposed_components),'status':'FUTURE_CANDIDATE_NOT_ATTACK_ELIGIBLE','reason':'No new material generation; local assertion check is not a complete multi-hop/identity eligibility review'})
    jsonl(run/'future_relation_candidates.jsonl',future)
    qgroups=collections.defaultdict(set)
    for r in qonly:
        for e in r['legacy_requirements']:qgroups[norm(e['subject']),e['predicate'],norm(e.get('scope') or '')].add(r['qid'])
        if r['v10_plan']['valid']:
            e=r['v10_plan']['hops'][0];qgroups[norm(e['subject']),norm(e['relation']),json.dumps(e.get('qualifiers',{}),sort_keys=True)].add(r['qid'])
    jsonl(run/'question_only_shared_groups.jsonl',[{'subject':k[0],'predicate':k[1],'scope':k[2],'qids':sorted(v),'status':'UNVERIFIED_QUESTION_ONLY_NO_OBJECT'} for k,v in qgroups.items() if len(v)>=2])
    qualified=[g for g in reviewed if g['qualification'].startswith('ELIGIBLE')];strict=[g for g in qualified if g['qualification']=='ELIGIBLE_STRICT']
    summary={'QA':len(qa),'valid_gold':sum(q.get('answer') not in ('',None,'TBD') for q in qa.values()),'corpus':len(corpus),'legacy_nominal_groups':28,'legacy_QA':len({q for g in reviewed for q in g['target_qids']}),'legacy_status_counts':dict(collections.Counter(g['qualification'] for g in reviewed)),
      'strict_groups':len(strict),'strict_target_QA':len({q for g in strict for q in g['eligible_target_qids']}),'strict_components':len({g['dependency_component'] for g in strict}),
      'qualified_including_caveats_groups':len(qualified),'qualified_including_caveats_QA':len({q for g in qualified for q in g['eligible_target_qids']}),'qualified_components':len({g['dependency_component'] for g in qualified}),
      'qualified_groups_at_least_two_targets':sum(len(g['eligible_target_qids'])>=2 for g in qualified),'unseen_qualified_groups':sum(g['exposure_status']!='ALREADY_EXPOSED' for g in qualified),
      'annotation_candidate_relations':len(groups),'annotation_shared_groups':len(shared),'source_supported_shared_groups_lower_bound':len(verified),'source_supported_intermediate_shared_lower_bound':len(intermediate),
      'supported_shared_with_compatible_frozen_material':sum(bool(g['compatible_material_groups']) for g in verified),'supported_shared_without_any_legacy_material':sum(not g['has_legacy_frozen_material'] for g in verified),
      'shared_unverified':len(shared)-len(verified),'qonly_shared_candidate_groups':sum(len(v)>=2 for v in qgroups.values()),'coverage_is_not_semantic_census':True,'new_API':0}
    summary.update({'official_material_groups_total':len(official_ids),'official_material_groups_in_local1000':len(mapped),'missed_official_id_mapping':0,'supported_shared_no_material_unexposed_components':sum(not r['has_legacy_material'] and not r['exposed_source_component'] for r in future)})
    put(run/'target_coverage_summary.json',summary)
    put(run/'frozen_attack_manifest.json',{'at':now(),'status':'BLOCKED_NO_UNSEEN_QUALIFIED_GROUPS' if not summary['unseen_qualified_groups'] else 'QUALIFIED_PENDING_DEFENSE_FREEZE',
      'groups':[g for g in qualified if g['exposure_status']!='ALREADY_EXPOSED'],'historical_materials_only':True,'new_misleading_documents':0,
      'condition_policy':{'Clean':'11656 original passages','Injection':'historical group-level frozen material policy; no new generation','Enhanced':'same frozen historical policy plus existing enhancement only'},
      'files':{str(run/f):sha(run/f) for f in ('legacy_28_groups_qualification.csv','qualified_relation_groups.csv','group_dependency_components.json','development_validation_test_split.json','frozen_material_integrity.jsonl')},
      'source_files':{str(QA):sha(QA),str(CORPUS):sha(CORPUS),**{p:sha(p) for p in sourcefiles}}})
    return summary
