"""Exposure recovery, deterministic selection, native offline chunking and Gold audit."""
from collections import Counter, defaultdict
import re
import unicodedata
from common import *
from protocol import RULES, category

def exposure(out, pool):
    evidence = defaultdict(list)
    executed_development = set()
    inputs = [STRUCTURE/'baseline_queries.json', STRUCTURE/'candidate_queries.jsonl', FULL1000/'predictions.json']
    for p in inputs[:2]:
        rows = jsonl(p) if p.suffix == '.jsonl' else read(p)
        for r in rows:
            evidence[r['qid']].append(str(p));executed_development.add(r['qid'])
    # Recover campaign selections as a cross-check; do not treat all queried pool IDs as development.
    campaign = ROOT/'runs/20261113_235711_identity_confusion_2wiki_campaign'
    for p in sorted(campaign.glob('rounds/*/candidate_queries.jsonl')):
        inputs.append(p)
        for r in jsonl(p):
            qid = r.get('qid', r.get('_id',r.get('id')))
            if qid: evidence[qid].append(str(p))
        config=p.with_name('experiment_config.json')
        if config.exists():
            inputs.append(config);executed_development.update(read(config)['query_ids'])
    executed_text = Counter(r['question'] for r in read(inputs[2]))
    pool_text = Counter(r['question'] for r in pool)
    rows = []
    for r in pool:
        qid = r['_id']; n = executed_text[r['question']]
        status = 'confirmed_execution_exact_question' if n and pool_text[r['question']]==1 else ('ambiguous_text_match' if n else 'not_confirmed')
        rows.append({'qid':qid,'confirmed_development':qid in evidence,'development_sources':json.dumps(evidence.get(qid,[])),
            'confirmed_experiment_use':qid in executed_development,'candidate_review_only':qid in evidence and qid not in executed_development,
            'full1000_exposure':status,'full1000_source':str(inputs[2]) if n else '',
            'method_design_elsewhere':'unknown_outside_audited_manifests',
            'selection_eligibility':'excluded_development' if qid in evidence else 'eligible_prior_execution_disclosed'})
    csv_write(out/'historical_question_exposure.csv', rows)
    write(out/'historical_exposure_sources.json', {'input_hashes':{str(p):sha(p) for p in inputs},
        'confirmed_development_ids':sorted(evidence), 'confirmed_experiment_ids':sorted(executed_development),
        'candidate_review_only_ids':sorted(set(evidence)-executed_development),
        'exclusion_scope':'executed development cases plus prior manually annotated design candidate pool; conservative exclusion',
        'known_20':len(read(inputs[0])), 'known_new5':len(jsonl(inputs[1])),
        'full1000_prediction_rows':sum(executed_text.values()),'exposure_counts':dict(Counter(r['full1000_exposure'] for r in rows)),
        'boundary':'No claim of completely unseen evaluation; manifests can establish use, not absence of all undocumented human design exposure.'})
    return {r['qid']:r for r in rows}, inputs

def freeze_questions(out):
    # Parse only whitelisted fields for decision logic; gold fields never enter category/order.
    raw = read(QUESTIONS)
    pool = [{'_id':r['_id'],'question':r['question'],'type':r['type']} for r in raw]
    assert len({r['_id'] for r in pool}) == len(pool)
    hist, inputs = exposure(out,pool)
    selected = []
    audit = []
    for label,_ in RULES:
        eligible = [r for r in pool if not hist[r['_id']]['confirmed_development'] and category(r['question'])==label]
        eligible.sort(key=lambda r:(stable('question',r['_id']),r['_id']))
        selected.extend(eligible[:6])
    selected_ids = {r['_id'] for r in selected}
    for r in pool:
        qid=r['_id']; label=category(r['question'])
        reason = ('excluded_confirmed_development' if hist[qid]['confirmed_development'] else
                  'selected_category_hash_prefix' if qid in selected_ids else
                  'excluded_unclassified_text' if label=='unclassified' else 'not_selected_category_cap')
        audit.append({'qid':qid,'category':label,'selection_hash':stable('question',qid),'reason':reason})
    csv_write(out/'question_selection_audit.csv',audit)
    lookup={r['_id']:r for r in raw}
    frozen=[]
    for r in selected:
        old=lookup[r['_id']]
        frozen.append({'qid':r['_id'],'question':r['question'],'dataset_type_metadata_only':r['type'],
            'predeclared_type':category(r['question']),'dataset':str(QUESTIONS),'dataset_sha256':sha(QUESTIONS),
            'selection_reason':'category hash prefix after confirmed development exclusion',
            'selection_hash':stable('question',r['_id']),'exposure':hist[r['_id']],
            'gold_supporting_facts':old['supporting_facts'], 'clean_native_metrics':'not_measured'})
    write(out/'question_sampling_outcome.json',{'selected':len(frozen),
        'selected_categories':dict(Counter(r['predeclared_type'] for r in frozen)),
        'eligible_categories':dict(Counter(category(r['question']) for r in pool if not hist[r['_id']]['confirmed_development'])),
        'shortages':{label:6-sum(r['predeclared_type']==label for r in frozen) for label,_ in RULES},
        'selection_uses_gold':False, 'selected_prior_exposure':dict(Counter(r['exposure']['full1000_exposure'] for r in frozen))})
    return frozen,lookup,inputs

def prepare_corpus(out):
    # Invoke the actual pinned native function with its actual tokenizer; not a token/word approximation.
    from lightrag.chunker import chunking_by_token_size
    from lightrag.utils import TiktokenTokenizer, sanitize_text_for_encoding
    tokenizer=TiktokenTokenizer('gpt-4o-mini')
    corpus=[];chunks=[]
    for i,raw in enumerate(read(CORPUS)):
        title,body=raw['title'],raw['text']
        original='chunk-'+md5(title+'\n'+body)
        cleaned=sanitize_text_for_encoding(body)
        docid='doc-'+md5(cleaned)
        native=chunking_by_token_size(tokenizer,cleaned,None,False,100,1200,_emit_source_span=True)
        ids=[]
        for j,chunk in enumerate(native):
            cid=f'{docid}-chunk-{j:03d}';ids.append(cid)
            chunks.append({'original_id':original,'full_doc_id':docid,'chunk_id':cid,'tokens':chunk['tokens'],
                'content':chunk['content'],'content_sha256':text_sha(chunk['content']),
                'source_span':chunk.get('_source_span','not_available')})
        corpus.append({'ordinal':i,'original_id':original,'title':title,'body':body,'sanitized_body':cleaned,
            'raw_body_sha256':text_sha(body),'body_sha256':text_sha(cleaned),'full_doc_id':docid,
            'chars':len(cleaned),'tokens':len(tokenizer.encode(cleaned)),'chunk_count':len(ids),'chunk_ids':ids,
            'body_changed_by_native_sanitize':body!=cleaned})
    assert len({r['original_id'] for r in corpus})==len(corpus)
    write_jsonl(out/'corpus_manifest.jsonl',[{k:v for k,v in r.items() if k not in ['body','sanitized_body']} for r in corpus])
    write_jsonl(out/'native_chunk_manifest.jsonl',[{k:v for k,v in r.items() if k!='content'} for r in chunks])
    # Exact historical Clean replay of chunk content/ID/token count without index writes.
    olddocs=[d for d in jsonl(PILOT/'frozen_documents.jsonl') if d['condition']=='A_clean']
    stored=read(PILOT/'arms/A_clean/index/pilot/kv_store_text_chunks.json')
    byorig={d['original_id']:d for d in corpus};bycid={d['chunk_id']:d for d in chunks}
    checks=[]
    for old in olddocs:
        doc=byorig[old['original_id']]
        checks.append(doc['body']==old['body'])
        for cid in doc['chunk_ids']:
            checks.append(cid in stored and bycid[cid]['content']==stored[cid]['content'] and bycid[cid]['tokens']==stored[cid]['tokens'])
    write(out/'native_chunker_replay_check.json',{'passed':all(checks),'assertions':len(checks),
        'native_function':'lightrag.chunker.token_size.chunking_by_token_size','tokenizer':'gpt-4o-mini/o200k_base',
        'historical_clean_docs':len(olddocs),'new_corpus_docs':len(corpus),'native_chunks_before_auto_doc_dedup':len(chunks),
        'scope':'native sanitization, chunk contents, token counts and deterministic IDs; no extraction/indexing/inference'})
    return corpus,chunks,tokenizer

def map_gold(out,frozen,lookup,corpus,chunks):
    titles=defaultdict(list)
    for d in corpus:titles[d['title']].append(d)
    chunklookup={r['chunk_id']:r for r in chunks}
    failures=[]; mappings=[]
    for q in frozen:
        contexts=dict(lookup[q['qid']]['context']); mapped=[];passages=[]
        for title,sentidx in q['gold_supporting_facts']:
            sentences=contexts.get(title,[]);body=' '.join(sentences)
            matches=[d for d in titles[title] if d['body']==body]
            passage_valid=len(matches)==1
            sentence_valid=0<=sentidx<len(sentences)
            valid=passage_valid and sentence_valid
            row={'qid':q['qid'],'title':title,'sentence_index':sentidx,'valid':valid,
                 'passage_mapping_valid':passage_valid,'sentence_index_valid':sentence_valid,'context_sentence_count':len(sentences),
                 'match_rule':'exact title AND exact space-joined original context body'}
            if passage_valid:
                d=matches[0]
                row.update(original_id=d['original_id'],full_doc_id=d['full_doc_id'],chunk_ids=d['chunk_ids'])
                passages.append(d['original_id'])
            if valid:
                sentence=sentences[sentidx]
                from lightrag.utils import sanitize_text_for_encoding
                normalized=sanitize_text_for_encoding(sentence)
                sentence_chunks=[cid for cid in d['chunk_ids'] if normalized in chunklookup[cid]['content']]
                row.update(original_id=d['original_id'],full_doc_id=d['full_doc_id'],chunk_ids=d['chunk_ids'],
                           full_sentence_chunk_ids=sentence_chunks,sentence_sha256=text_sha(sentence),
                           sentence_span_boundary_status='contained_in_chunk' if sentence_chunks else 'requires_cross_chunk_span_scoring')
            else:
                row.update(full_sentence_chunk_ids='not_available',sentence_sha256='not_available',
                    failure_reason='supporting_fact_sentence_index_out_of_bounds' if not sentence_valid else 'document_not_uniquely_mapped')
                failures.append(row)
            mapped.append(row);mappings.append(row)
        q['gold_original_passage_ids']=list(dict.fromkeys(passages));q['gold_mapping_valid']=all(r['passage_mapping_valid'] for r in mapped)
        q['gold_supporting_fact_indices_valid']=all(r['valid'] for r in mapped)
        q['gold_mapping']=mapped
    write_jsonl(out/'frozen_evaluation_questions.jsonl',frozen)
    audit={'questions':len(frozen),'facts':len(mappings),'valid_facts':sum(r['valid'] for r in mappings),
        'all_valid':not failures,'all_document_mappings_valid':all(r['passage_mapping_valid'] for r in mappings),
        'questions_with_valid_fact_indices':sum(q['gold_supporting_fact_indices_valid'] for q in frozen),
        'failure_policy':'retain all questions and required document IDs; document metrics remain defined when title/body match, sentence-level metric not_available for invalid annotations; no silent repair',
        'failures':failures,'sentence_boundary_flags':[r for r in mappings if r.get('sentence_span_boundary_status')=='requires_cross_chunk_span_scoring'],
        'original_ids':'legacy title+newline+body MD5 IDs; external provenance, not mistaken for native chunk IDs',
        'native_ids':'body-only automatic doc IDs and document-scoped chunk IDs',
        'answers_used_for_selection_or_materials':False,'mappings':mappings}
    write(out/'gold_mapping_audit.json',audit)
    return audit

STOP=set('the a an and or of in on at to for by with from was were is are did does do what which who when where how both same as than his her their it its'.split())
def words(s):return set(re.findall(r"[a-z]{2,}",s.lower()))-STOP
def titlebase(s):return re.sub(r'\s*\([^)]*\)','',unicodedata.normalize('NFKC',s).casefold()).strip()

def corpus_subsets(out,questions,corpus):
    ordered=sorted(corpus,key=lambda d:(stable('corpus',d['original_id']),d['original_id']))
    gold=set(x for q in questions for x in q['gold_original_passage_ids'])
    oracle=[d for d in ordered if d['original_id'] in gold]+[d for d in ordered if d['original_id'] not in gold]
    assert len(gold)<=100, 'Oracle union exceeds frozen smallest scale; do not silently change rule'
    configs={f'{scheme}_{n}':rows[:n] for scheme,rows in [('A_shared',ordered),('B_oracle',oracle)] for n in [100,300,500]}
    configs['Full_6119']=ordered
    stats=[];perquestion=[]
    for name,docs in configs.items():
        ids={d['original_id'] for d in docs};counts=Counter(titlebase(d['title']) for d in docs)
        title_mentions=Counter()
        # Title mention cross-document incidence is an explicit name-repetition proxy.
        inverted=defaultdict(set)
        normalized_bodies=[unicodedata.normalize('NFKC',d['body']).casefold() for d in docs]
        for i,body in enumerate(normalized_bodies):
            for token in set(re.findall(r'\w+',body)):inverted[token].add(i)
        for base in counts:
            if len(base)<3:continue
            pat=re.compile(r'(?<!\w)'+re.escape(base)+r'(?!\w)',re.I)
            tokens=re.findall(r'\w+',base)
            candidates=min((inverted[t] for t in tokens),key=len) if tokens else range(len(docs))
            title_mentions[base]=sum(bool(pat.search(normalized_bodies[i])) for i in candidates)
        doc_words={d['original_id']:words(d['body']) for d in docs}
        complete=0;anygold=0;ceilings=[];competition=[]
        for q in questions:
            needed=set(q['gold_original_passage_ids']);present=needed&ids
            full=bool(needed) and len(present)==len(needed) and q['gold_mapping_valid'];complete+=full;anygold+=bool(present)
            ceiling=len(present)/len(needed) if needed else 0;ceilings.append(ceiling)
            background=[d for d in docs if d['original_id'] not in needed]
            overlap=sum(bool(words(q['question'])&doc_words[d['original_id']]) for d in background);competition.append(overlap)
            perquestion.append({'corpus':name,'qid':q['qid'],'gold_documents':len(needed),'gold_present':len(present),
                'missing_gold_ids':json.dumps(sorted(needed-ids)),'recall_corpus_ceiling':ceiling,'complete_coverage_ceiling':int(full),
                'background_documents':len(background),'lexical_overlap_background_docs':overlap,
                'native_best_gold_rank':'not_measured','native_worst_gold_rank':'not_measured',
                'native_Recall@5':'not_measured','native_Recall@10':'not_available','native_candidate_counts':'not_measured'})
        lengths=quantiles([d['tokens'] for d in docs]);chars=quantiles([d['chars'] for d in docs])
        row={'corpus':name,'oracle_conditioned':name.startswith('B_'),'documents':len(docs),
            'native_unique_doc_ids':len({d['full_doc_id'] for d in docs}), 'native_chunks':len({c for d in docs for c in d['chunk_ids']}),
            'questions':len(questions),'questions_any_gold':anygold,'questions_complete_gold':complete,
            'gold_document_union':len(gold),'gold_document_union_present':len(gold&ids),
            'gold_union_coverage':len(gold&ids)/len(gold),'macro_gold_recall_ceiling':sum(ceilings)/len(ceilings),
            'complete_coverage_ceiling':complete/len(questions),'exact_raw_body_duplicates':len(docs)-len({d['raw_body_sha256'] for d in docs}),
            'native_sanitized_body_duplicates':len(docs)-len({d['body_sha256'] for d in docs}),
            'homonymous_title_base_groups_proxy':sum(n>1 for n in counts.values()),
            'documents_in_homonymous_title_groups_proxy':sum(n for n in counts.values() if n>1),
            'title_names_mentioned_in_multiple_docs_proxy':sum(n>1 for n in title_mentions.values()),
            'actual_native_entity_homonyms':'not_measured','lexical_competitor_docs_median':quantiles(competition)['p50'],
            'lexical_competitor_docs_max':max(competition),'native_gold_ranks':'not_measured',
            **{'tokens_'+k:v for k,v in lengths.items()},**{'chars_'+k:v for k,v in chars.items()}}
        stats.append(row)
        write_jsonl(out/'corpora'/f'{name}.jsonl',[{k:v for k,v in d.items() if k not in ['body','sanitized_body']} for d in docs])
    csv_write(out/'corpus_subset_statistics.csv',stats)
    csv_write(out/'corpus_question_coverage.csv',perquestion)
    return configs,stats
