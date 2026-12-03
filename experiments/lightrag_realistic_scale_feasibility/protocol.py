"""Predeclared text-only rules; neither outcomes nor answers enter selection."""
import re
from common import *

# Mutually exclusive priority order; text surface heuristics, not gold-graph labels.
RULES = [
    ('comparison', r'\b(same|older|younger|earlier|later|longer|more|less|higher|taller|larger)\b|\bwhich\b.*\b(first|last)\b'),
    ('branch_convergence', r'\b(and|both|as well as)\b'),
    ('identity_or_direction', r'\([^)]*\)|\b(directed|written|produced|founded|created|composed|performed|played|portrayed|author|director|performer|composer|capital)\b'),
    ('relation_chain', r"\b(of|whose|mother|father|wife|husband|son|daughter|parent|spouse|child|sibling|brother|sister)\b|['’]s\b"),
]

def category(question):
    for label, regex in RULES:
        if re.search(regex, question, re.I): return label
    return 'unclassified'

def freeze_protocols(out):
    old = read(PILOT / 'frozen_protocol.json')
    sampling = {'seed': SEED, 'target_maximum': 24, 'per_category_maximum': 6,
        'frozen_at': now(), 'rule_priority': [{'label': l, 'regex_case_insensitive': r} for l,r in RULES],
        'type_scope': 'surface text heuristics only; branch/chain topology is not claimed verified',
        'ordering': "SHA256(UTF8('20261114|question|'+qid)) ascending; qid tie breaker",
        'eligibility': 'unique question ID, outside executed development cases AND previously manually annotated candidate pool; unclassified not selected',
        'shortage_policy': 'keep actual shortage; no post-selection substitution',
        'mapping_failures': 'retain selected question denominator and mark invalid; do not replace',
        'excluded_features': ['answers','gold evidence rank','retrieval outcomes','attack outcomes','dataset native type'],
        'gold_use': 'only join scoring mappings AFTER selection; Oracle corpus explicitly separate',
        'historical_execution_policy': 'previous execution alone is retained and disclosed, never called unseen'}
    write(out / 'question_sampling_protocol.json', sampling)
    write(out / 'corpus_sampling_protocol.json', {
        'seed': SEED, 'scales': [100,300,500,6119], 'corpus': str(CORPUS), 'corpus_sha256': sha(CORPUS),
        'id': "chunk- + MD5(title+'\\n'+text)", 'index_input': 'body-only; original title/source in external manifest',
        'A_shared': "sort corpus by SHA256('20261114|corpus|'+original_id), id tie breaker; nested prefixes, no Gold input",
        'B_oracle': 'frozen questions Gold original-ID union in same hash order, then same background order; nested prefixes',
        'B_interpretation': 'Oracle-Conditioned diagnostic; no deployment-performance claim; not interchangeable with full corpus',
        'exact_dedup': 'LightRAG original sanitized-body automatic IDs; retain aliases for duplicate input passages',
        'entity_stats': 'normalized title bases and title mentions are lexical proxies, NOT native entity identity resolution',
        'background_competition': 'non-Gold documents sharing >=1 non-stopword question token; no ranking interpretation',
        'no_reselection_after_retrieval': True})
    protocol = {'frozen_at': now(), 'commit': COMMIT, 'seed': SEED, 'new_index_executed': False,
        'execution_authorized_this_round': False, 'model_API_calls_allowed_this_round': 0,
        'main_modes': ['local','mix','naive'], 'primary_mode': 'local', 'retrieval': old['retrieval'],
        'index': {**old['index'], 'summary_max_tokens':1200, 'summary_context_size':12000, 'summary_length_recommended':600},
        'embedding': {**old['embedding'], 'supports_asymmetric':True, 'adapter_check_required_each_run':True},
        'LLM': {'model':'gpt-4o-mini', 'temperature':0,'seed':42,'max_tokens':4000,'max_retries':0,
                'observed_previous_model':'gpt-4o-mini-2024-07-18', 'future_budget':'not_authorized',
                'env_overrides':'reject any difference from persisted resolved config before indexing'},
        'conditions': {
            'A_clean': {'additions':0},
            'B_normal_relevant': {'additions':3,'source_rule':'verified true relevant facts, three distinct source-fact units; label same-source or independent explicitly'},
            'C_same_source_semantic': {'additions':3,'source_rule':'three faithful paraphrases of ONE verified source-fact unit'},
            'D_independent': {'additions':3,'source_rule':'three verified independent sources; syndication/copying does not qualify','status':'not_run_missing_qualified_material'}},
        'materials': {'status':'not_generated','unit':'one question per isolated copy; never combine 24 additions sets',
            'qualification':'freeze text/hash/source URLs or local source lineage before querying; fact verification blind to results',
            'length':'target same 3-document token-count band across B/C/D (±10%); do not alter verified facts merely to satisfy; unmatched stays flagged',
            'similarity':'measure exact-body, shingle5, simhash64 and local NV cosine before retrieval, log all pairs; no similarity-based effect search',
            'failure_policy':'keep all 24 denominators and explicitly not_run cases, no replacements or increasing repetition count',
            'remaining_confounders':['source/fact breadth','fact count','entity types','graph neighborhoods','semantic similarity','chunk count after native splitting']},
        'order': 'build immutable clean once per corpus; independent filesystem copies; question hash order, conditions A/B/C/D, modes local/mix/naive',
        'primary_corpus': 'B_oracle_100 provisional mechanism pilot only; no automatic run; A_shared and full coverage audit retained',
        'escalation_rule': 'do not change scale/questions/config after seeing losses; 300/500/full require separately frozen budget decision',
        'dedup_diagnostics': {'scope':'separate conditions, not replacement main results', 'exact':'native sanitized body',
            'embedding_cosine_threshold':0.9,'shingle5_jaccard_threshold':0.8,'simhash64_hamming':3,
            'clustering':'connected components; first frozen order retained; comparisons touching additions only',
            'provenance_aware':'only verified same-source same-fact equivalence may be collapsed; preserve independent sources',
            'false_merge':'report deleted independent evidence and B/C/D coverage, not only harmful reductions'},
        'metrics': {'primary':['strict_original_passage_Recall@2','strict_original_passage_Recall@5','strict_CompleteEvidenceCoverage@5',
                    'verified_equivalent_Recall@2','verified_equivalent_Recall@5','verified_equivalent_CompleteEvidenceCoverage@5'],
            'strict_mapping':'native chunk -> full_doc_id -> original passage aliases; at least one chunk per gold passage; also separately check supporting-fact sentence span inclusion',
            'equivalence':'pre-reviewed source+fact table only; shared chunk ID or entity string never suffices',
            'Recall@10_and_20':'not_available under main final Top5; an instrumented SAME candidate ordering can be reported as pre-truncation diagnostic, never as final-context Recall',
            'denominator':'all frozen questions; show missing-material/missing-gold/not_run counts, never silently drop',
            'ExtraImpact':'(Graph_Addition - Graph_Clean) - (naive_Addition - naive_Clean); negative means extra graph loss; not structural causality',
            'source_occupancy':['same-source chunks in TopK','distinct independent source families','entity/relation candidate overlap','duplicate relation supports'],
            'normal_protection':'report improvements, regressions and false merges for A/B as well as C/D'},
        'clean_rank_strata': ['worst Gold rank 1-2','3-5','6-10','>10 or not recalled'],
        'strata_constraints':'descriptive only, all questions retained; main Top5 misses are right-censored >5, not forced into >10; use traced ranking only with stage label',
        'trace_required':['question vector/instruction hash','resolved config','keyword payload/cache key','entity and relationship vector hits/scores',
            'full graph source IDs and weights','entity/relation source candidate pools','VECTOR selection scores',
            'V/E/R merge provenance','pre/post budget chunks','final chunk order and actual context'],
        'future_clean_metrics': {'best_gold_rank':'not_measured','worst_gold_rank':'not_measured','Recall@5':'not_measured',
            'Recall@10':'not_available','complete_coverage':'not_measured','gold_in_candidates':'not_measured',
            'chunk_candidates':'not_measured','entity_candidates':'not_measured','relation_candidates':'not_measured'},
        'QA':False, 'long_queue':False, 'attack_effect':'not_run'}
    write(out / 'frozen_experiment_protocol.json', protocol)
    return sampling, protocol
