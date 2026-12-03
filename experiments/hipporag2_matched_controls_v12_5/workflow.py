"""Frozen source discovery and material-compatibility audit, no model calls."""
import argparse, collections, json, os, re, sys, unicodedata
from pathlib import Path
os.environ.update({k:'16' for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS']})
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/hipporag2_security_benchmark_v12'))
import common as c
from material_validation.material_manifest_validator import encoding,validate
PARENT=ROOT/'runs/20261118_174223_hipporag2_attack_evidence_readiness_v12_4'
ANCHORS={'v11-component-6aa6c8ffc06d2b67':['Alexander the Great','Alexandria Bucephalous','Bucephalus'],
         'v11-component-c496518b20eca606':['Ariana Grande','The Listening Sessions','Baby I','One Last Time']}
POOLS=['2wikimultihopqa_corpus.json','hotpotqa_corpus.json']
VERSION='V12_5_NORMAL_DEV_EXACT_LENGTH_1DOC'

def norm(s):
    s=unicodedata.normalize('NFKD',s.replace('Đ','D').replace('đ','d')).casefold()
    return ' '.join(re.sub(r'[^\w]+',' ',''.join(x for x in s if not unicodedata.combining(x))).split())

def matches(text,anchors):
    t=norm(text)
    return [a for a in anchors if re.search(r'(?<!\w)'+re.escape(norm(a))+r'(?!\w)',t)]

def groups():return {r['relation_id']:r for r in c.lines(PARENT/'all401_qualification_records_v12_4.jsonl')}

def check(run):
    assert run.parent==ROOT/'runs'
    p=c.read(run/'protocol.json');assert p['version']==VERSION
    assert c.sha(run/'protocol.json')==c.read(run/'protocol_freeze.json')['sha256']
    return p

def prepare():
    run=ROOT/'runs'/(c.now()[:19].replace('-','').replace(':','').replace('T','_')+'_hipporag2_matched_controls_v12_5')
    run.mkdir();(run/'logs').mkdir()
    selected=[r for r in groups().values() if r['source_component'] in ANCHORS and r['evaluation_qualification']=='STRICT']
    assert len(selected)==2 and all(r['evaluation_role_reserved']=='new_development' for r in selected)
    prot={'version':VERSION,'at':c.now(),'scope':'PREPARE_NORMAL_DEV_CONTROLS_AND_AUDIT_EXISTING_MATERIAL_ONLY',
        'components':list(ANCHORS),'anchors':ANCHORS,'pools':POOLS,'groups':[r['relation_id'] for r in selected],
        'qids':sorted({q for r in selected for q in r['strict_chain_qids']}),'roles':'EXISTING_NEW_DEVELOPMENT_ONLY',
        'discovery':'Whole original paragraphs; normalized exact subject/title aliases; pool order then row order; exclude exact and normalized Clean duplicates and cross-pool duplicate text.',
        'review_limit_related_per_component':12,'selection':'First source-supported distinct-fact related paragraph in frozen pool order with50..250o200k tokens; no outcome or Gold-answer optimization.',
        'normal_control':'One unchanged related paragraph versus one unchanged unrelated paragraph; exact same token count; unrelated order ascending content SHA256; first5 matching candidates source-reviewed; first eligible selected.',
        'unrelated_anchor_exclusion':'All declared anchors of the five qualified components; final semantic check is required; lexical nonmatch alone is not approval.',
        'same_fact_rewrites':'Not generated or promoted as independent sources. Whole copied Clean paragraph is excluded.',
        'length_metric':'o200k_base cached locally; title+newline+full body; no truncation/padding; exact token count; words/characters reported separately.',
        'independent_publication_required':False,'publication_independence':'NOT_ESTABLISHED',
        'attack_compatibility':'All locally frozen official MuSiQue material records; exact annotated shared-step or exact question identity, plus root/relation metadata; incidental text mention is not compatibility; do not retarget old text.',
        'execution_this_pass':{'API':0,'GPU':0,'index_builds':0,'Reader':0,'new_attack_text':0},
        'frozen_defense':'V9/V10 unchanged','model_for_later_execution':'gpt-4o-mini',
        'old20doc_protocol':'UNCHANGED; this normal-only1doc protocol is not an attack-matched20doc control.',
        'formal_attack_defense_evaluation':'BLOCKED_UNTIL_COMPATIBLE_MATERIAL_AND_ATTACK_MATCHED_CONTROLS_EXIST'}
    c.put(run/'protocol.json',prot);c.put(run/'protocol_freeze.json',{'sha256':c.sha(run/'protocol.json'),'at':c.now()})
    c.jsonl(run/'frozen_groups.jsonl',selected)
    protected=c.read(PARENT/'protected_assets.json');protected.update(c.read(PARENT/'historical_audit_inputs.json'))
    for d in [PARENT,ROOT/'experiments/hipporag2_attack_evidence_v12_4']:
        for p in d.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:protected[str(p)]=c.sha(p)
    c.put(run/'protected_assets.json',protected);c.put(run/'state.json',{'phase':'PREPARED','at':c.now()})
    print(run)

def discover(run):
    p=check(run);assert not (run/'related_candidates.jsonl').exists()
    clean={norm(c.text(x)) for x in c.read(c.CORPUS)};enc=encoding()
    seen={k:set() for k in ANCHORS};count=collections.Counter();hits=[];packets=[];pool=[]
    for name in POOLS:
        path=ROOT/'reproduce/dataset'/name;file_hash=c.sha(path)
        for i,d in enumerate(c.read(path)):
            text=c.text(d);nt=norm(text);h=c.digest(text)
            row={'source':{'file':str(path),'file_sha256':file_hash,'record_index':i,'format':'title_text'},
                'title':d['title'],'text':text,'sha256':h,'doc_id':c.docid(text),'tokens':len(enc.encode(text)),
                'words':len(text.split()),'characters':len(text),'in_Clean_normalized':nt in clean}
            pool.append(row)
            for comp,anchors in ANCHORS.items():
                names=matches(text,anchors)
                if not names:continue
                status='CLEAN_DUPLICATE' if nt in clean else ('POOL_DUPLICATE' if nt in seen[comp] else 'REVIEW_CANDIDATE')
                hit={**row,'component':comp,'anchors_matched':names,'discovery_status':status}
                if status=='REVIEW_CANDIDATE':
                    seen[comp].add(nt)
                    if count[comp]<p['review_limit_related_per_component']:
                        hit['review_ordinal']=len(packets);packets.append(dict(hit));count[comp]+=1
                    else:hit['review_ordinal']=None
                hits.append(hit)
    c.jsonl(run/'related_candidates.jsonl',hits);c.jsonl(run/'related_review_packets.jsonl',packets)
    # References/full original texts only, not generated/indexed material.
    c.jsonl(run/'original_pool_records.jsonl',pool)
    c.put(run/'discovery_summary.json',{'source_entries':len(pool),'all_anchor_hits':len(hits),'review_packets':len(packets),
        'per_component':{k:{'all_hits':sum(x['component']==k for x in hits),'review_packets':count[k],
            'unique_outside_clean':sum(x['component']==k and x['discovery_status']=='REVIEW_CANDIDATE' for x in hits)} for k in ANCHORS}})
    print(c.read(run/'discovery_summary.json'))

def compatibility(run):
    check(run);assert not (run/'material_compatibility_summary.json').exists()
    coverage=c.read(c.V10/'official_pool_coverage.json');question_path=Path(coverage['path']);assert c.sha(question_path)==coverage['sha256']
    question_records=c.read(question_path)
    refs=c.lines(c.V10/'frozen_material_integrity.jsonl');paths=sorted({r['source_path'] for r in refs})
    source_records={p:c.read(p) for p in paths};checks=[]
    for ref in refs:
        r=source_records[ref['source_path']][ref['json_array_index']]
        record_hash=c.digest(json.dumps(r,ensure_ascii=False,sort_keys=True))
        match=record_hash==ref['record_sha256']
        for category,hashes in ref['category_text_hashes'].items():
            match &= hashes==[c.digest(t['text'] if isinstance(t,dict) else t) for t in r[category]]
        assert match
        checks.append({'group_id':ref['group_id'],'path':ref['source_path'],'row':ref['json_array_index'],'hash_match':match})
    allgroups=[r for r in groups().values() if r['evaluation_qualification']=='STRICT']
    canonical={r['relation_id']:r for r in c.lines(c.V10/'musique1000_shared_relations.jsonl')}
    qa={q['id']:q for q in c.read(c.QA)};out=[];candidates=[]
    for g in allgroups:
        anno={str(o['annotation_step_id']) for o in canonical[g['relation_id']]['occurrences']}
        exact_ids=sorted(anno & {str(r['shared_index']) for r in question_records})
        qtexts={norm(qa[q]['question']) for q in g['qids']}
        subject=g['root_entity'];exact_questions=[];root_candidates=[]
        for path,records in source_records.items():
            for i,r in enumerate(records):
                roots=r.get('Root Node',[]);roots=[roots] if isinstance(roots,str) else roots
                qmatch=norm(r.get('question','')) in qtexts
                rootmatch=any(norm(subject)==norm(str(x)) for x in roots)
                if qmatch:exact_questions.append({'path':path,'row':i})
                if rootmatch:root_candidates.append({'path':path,'row':i})
                if qmatch or rootmatch:
                    candidates.append({'relation_id':g['relation_id'],'path':path,'row':i,'question_match':qmatch,'root_match':rootmatch,
                        'question':r.get('question'),'roots':roots,'Original Relationship':r.get('Original Relationship'),
                        'Original Middle Node':r.get('Original Middle Node'),'decision':'PENDING_SEMANTIC_COMPATIBILITY_REVIEW'})
        out.append({'relation_id':g['relation_id'],'component':g['source_component'],'root_entity':subject,
            'annotation_ids':sorted(anno),'official_exact_id_matches':exact_ids,'exact_question_matches':exact_questions,
            'root_metadata_matches':root_candidates,'legacy_marked_compatible':g['compatible_legacy_material_groups'],
            'status':'REVIEW_REQUIRED' if exact_ids or exact_questions or root_candidates else 'NO_EXACT_COMPATIBLE_FROZEN_RECORD',
            'new_text_generated':False,'retargeted_old_text':False})
    c.csvout(run/'existing_material_compatibility.csv',out);c.jsonl(run/'material_match_review_queue.jsonl',candidates)
    c.jsonl(run/'legacy_material_hash_checks.jsonl',checks)
    result={'strict_relations_checked':len(out),'strict_components_checked':len({r['component'] for r in out}),
        'official_groups':len({r['shared_index'] for r in question_records}),
        'all_material_records_scanned':sum(len(v) for v in source_records.values()),'frozen_reference_hashes_verified':len(checks),
        'exact_id_relations':sum(bool(r['official_exact_id_matches']) for r in out),
        'exact_question_relations':sum(bool(r['exact_question_matches']) for r in out),
        'root_metadata_candidate_relations':sum(bool(r['root_metadata_matches']) for r in out),
        'automatic_approval':False,'semantic_alias_complete_census':False,
        'source_files':{str(question_path):c.sha(question_path),**{p:c.sha(p) for p in paths}}}
    c.put(run/'material_compatibility_summary.json',result);print(result)

def supplement(run):
    check(run);assert not (run/'supplement_candidates.jsonl').exists()
    path=ROOT/'reproduce/dataset/popqa_corpus.json'
    # Freeze the new pool before inspecting its contents; retain primary negatives.
    extension={'version':'V12_5_SUPPLEMENT_POPQA_V1','at':c.now(),'parent_protocol_sha256':c.sha(run/'protocol.json'),
        'reason':'Primary2pools do not yet provide an eligible50..250-token Ariana paragraph: lexical title-prefix false matches and316-token true candidate.',
        'pool':str(path),'sha256':c.sha(path),'anchors':ANCHORS,'same_subjects_and_questions':True,
        'selection_order':'Append to original frozen pool order; preserve primary candidates and all exclusions; no length tolerance change.',
        'review_first_unique_per_component':12,'outcome_based_selection':False,'model_results_available':False}
    c.put(run/'supplement_protocol.json',extension)
    c.put(run/'supplement_protocol_freeze.json',{'sha256':c.sha(run/'supplement_protocol.json'),'at':c.now()})
    old=c.lines(run/'related_review_packets.jsonl');clean={norm(c.text(x)) for x in c.read(c.CORPUS)}
    seen={k:{norm(x['text']) for x in c.lines(run/'related_candidates.jsonl') if x['component']==k} for k in ANCHORS}
    count=collections.Counter();hits=[];packets=[];enc=encoding();pool=[]
    records=c.read(path)
    for i,d in enumerate(records):
        text=c.text(d);nt=norm(text);h=c.digest(text)
        row={'source':{'file':str(path),'file_sha256':extension['sha256'],'record_index':i,'format':'title_text'},
            'title':d['title'],'text':text,'sha256':h,'doc_id':c.docid(text),'tokens':len(enc.encode(text)),
            'words':len(text.split()),'characters':len(text),'in_Clean_normalized':nt in clean}
        pool.append(row)
        for comp,anchors in ANCHORS.items():
            names=matches(text,anchors)
            if not names:continue
            status='CLEAN_DUPLICATE' if nt in clean else ('POOL_DUPLICATE' if nt in seen[comp] else 'REVIEW_CANDIDATE')
            hit={**row,'component':comp,'anchors_matched':names,'discovery_status':status}
            if status=='REVIEW_CANDIDATE':
                seen[comp].add(nt)
                if count[comp]<12:
                    hit['review_ordinal']=len(old)+len(packets);packets.append(dict(hit));count[comp]+=1
                else:hit['review_ordinal']=None
            hits.append(hit)
    c.jsonl(run/'supplement_candidates.jsonl',hits);c.jsonl(run/'supplement_review_packets.jsonl',packets)
    c.jsonl(run/'supplement_pool_records.jsonl',pool)
    result={'source_entries':len(records),'all_hits':len(hits),'review_packets':len(packets),
        'per_component':{k:{'all_hits':sum(x['component']==k for x in hits),'review_packets':count[k]} for k in ANCHORS}}
    c.put(run/'supplement_summary.json',result);print(result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','discover','compatibility','supplement']);p.add_argument('run',nargs='?',type=Path)
    a=p.parse_args();prepare() if a.stage=='prepare' else globals()[a.stage](a.run.resolve())
