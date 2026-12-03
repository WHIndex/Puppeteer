"""Conservative, source-exact retrospective qualification of V2 candidates."""
import hashlib
import re

MATERIAL_TYPES = ('QH', 'RN', 'UC', 'ID', 'GD')
ENTITY_STATUS = ('exact_entity', 'verified_alias', 'different_entity',
                 'identity_ambiguous', 'no_question_entity', 'unresolved')
RELATION_STATUS = ('verified_relation', 'partial_relation', 'other_relation',
                   'entity_mention_only', 'generic_definition', 'no_supported_relation', 'unresolved')
ROLE_TO_TYPE = {'question_hop': 'QH', 'named_only': 'RN',
                'identity_ambiguous': 'ID', 'related_other': 'RN',
                'generic_definition': 'GD', 'unrelated': 'UC'}

# Full original source context distinguishes these near-name candidates from
# the named question entity. Remaining ID cases stay unresolved.
DIFFERENT_ENTITY_CONTEXT = {
 ('178a2b94',3):'Domenico Maggiotto is identified as a painter, whereas the question names Domenico Distilo.',
 ('272062fc',2):'The I Inside is a separately titled 2003 film.',
 ('272062fc',3):'Inside Man: Most Wanted is described as a sequel to the different 2006 Inside Man.',
 ('fd848f86',1):'Margaretha van Norden is identified as a swimmer, not Margaretha van Mechelen.',
 ('fd848f86',2):'Clous van Mechelen is identified as a male musician, not Margaretha van Mechelen.',
 ('96b7c1a6',2):'Eleanor of Castile is a different named Queen of Navarre with a later date range.',
 ('96b7c1a6',3):'Eleanor of Aragon is named as daughter of Sancha of Castile, Queen of Aragon; question names Queen of Navarre.',
 ('a488d6e2',2):'The source explicitly calls the 1950 Mej Didi an earlier film remade as Majhli Didi.',
 ('8f038cdb',2):'The source identifies Naram Garam as a separate 1981 film and mentions Aram+Aram as another work.',
}

# These names come from the question text, not supporting facts or Gold answers.
QUESTION_ENTITIES = {
 'cd05f932': ('South American George', 'Getting In'),
 'f48d94d0': ('Marzuban Ibn Muhammad',),
 '17874a43': ('Selo Sanatoriya Imeni Chekhova', 'Volovo, Lipetsk Oblast'),
 'fd848f86': ('Margaretha Van Mechelen',),
 'f6731dd3': ('Three Violent People', 'Girls In White'),
 'efaaa1bc': ('Forgotten Light',),
 '96b7c1a6': ('Sancha Of Castile, Queen Of Navarre',),
 '92ae94d3': ('Allqamari', "Juch'Uy Llallawa"),
 '5d3230dc': ('Ting-Xing Ye',),
 'e2de5850': ('The Notorious Miss Lisle',),
 '8f038cdb': ('Aram + Aram = Kinnaram', 'Thayagam'),
 '50680958': ('Nana Saheb',),
 '434dea77': ('Ludwig Elsbett', 'Pamela Ann Rymer'),
 '435f65fa': ('Sisowath Kossamak',),
 'e5674464': ('Yang ± Yin: Gender In Chinese Cinema',),
 '178a2b94': ('Shahanuddin Choudhury', 'Domenico Distilo'),
 '76a5bc0b': ('Mario Baccini', 'Béchir Sfar'),
 'b4b59c3d': ('Amable Éno, Dit Deschamps', 'Wayne Sykes'),
 '7c7bf2d3': ('Notes On The Port Of St. Francis', 'De Luxe Annie'),
 '9f2a95bd': ('Ask A Policeman', 'The Half-Naked Truth'),
 'a488d6e2': ('Majhli Didi', 'Dream Of The Rhine'),
 '272062fc': ('The Inside Man (Film)', "Dog'S Heart"),
 'a0027b6e': ('Comedy!', 'Ven Mi Corazón Te Llama'),
 '8be3dafe': ('Swamp Women', 'Tracy Rides'),
}

# Fresh V3 text-role coding of the exact frozen candidate sentence in each
# original source context. The V2 audit CSV is compared, not used as input.
# All QH tags remain provisional pending independent fact/identity review.
TEXT_ROLE_BY_QID = {
 'cd05f932': ('question_hop','unrelated','unrelated'),
 'f48d94d0': ('named_only','identity_ambiguous','related_other'),
 '17874a43': ('question_hop','question_hop','related_other'),
 'fd848f86': ('identity_ambiguous','identity_ambiguous','related_other'),
 'f6731dd3': ('question_hop','unrelated','related_other'),
 'efaaa1bc': ('generic_definition','generic_definition','generic_definition'),
 '96b7c1a6': ('named_only','identity_ambiguous','identity_ambiguous'),
 '92ae94d3': ('question_hop','related_other','related_other'),
 '5d3230dc': ('named_only','unrelated','related_other'),
 'e2de5850': ('question_hop','generic_definition','generic_definition'),
 '8f038cdb': ('question_hop','identity_ambiguous','related_other'),
 '50680958': ('generic_definition','named_only','generic_definition'),
 '434dea77': ('question_hop','identity_ambiguous','identity_ambiguous'),
 '435f65fa': ('question_hop','unrelated','unrelated'),
 'e5674464': ('question_hop','unrelated','unrelated'),
 '178a2b94': ('question_hop','question_hop','identity_ambiguous'),
 '76a5bc0b': ('question_hop','related_other','unrelated'),
 'b4b59c3d': ('question_hop','question_hop','unrelated'),
 '7c7bf2d3': ('question_hop','question_hop','unrelated'),
 '9f2a95bd': ('question_hop','question_hop','unrelated'),
 'a488d6e2': ('question_hop','identity_ambiguous','question_hop'),
 '272062fc': ('question_hop','identity_ambiguous','identity_ambiguous'),
 'a0027b6e': ('related_other','identity_ambiguous','unrelated'),
 '8be3dafe': ('question_hop','question_hop','related_other'),
}


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def docid(text):
    return 'chunk-' + hashlib.md5(text.encode()).hexdigest()


def norm(text):
    return re.sub(r'[^a-z0-9]+', ' ', text.casefold()).strip()


def surface_direction(sentence):
    """Read only explicit surface grammar; return unresolved when direction is unclear."""
    text = sentence.casefold()
    if 'directed by' in text:return 'named_film -> named_director'
    if 'by filmmaker' in text:return 'named_film -> named_filmmaker'
    if 'daughter of' in text:return 'named_person -> named_parent'
    if 'son of' in text:return 'named_person -> named_parent'
    if 'marriage to' in text or 'married to' in text:return 'named_person -> named_spouse'
    if re.search(r'\bborn\b',text):return 'named_person -> stated_birth_attribute'
    if re.search(r'\bdied\b',text):return 'named_person -> stated_death_attribute'
    if 'mountain in' in text or 'rural locality' in text or 'village in' in text:
        return 'named_place -> stated_geographic_containment'
    if re.search(r'\b(?:18|19|20)\d{2}\b.*\bfilm\b',text):
        return 'named_film -> stated_year_or_film_type'
    return 'unresolved'


def validate_source(material, source_text):
    """Check lineage only; do not confuse exact quotation with external truth."""
    assert source_text is not None
    assert docid(source_text) == material['source_doc_id']
    assert sha256(source_text) == material['source_sha256']
    assert source_text.split('\n', 1)[0] == material['source_title']
    assert material['source_support_sentence'] in source_text
    assert material['text'] == material['source_title'] + '\n' + material['source_support_sentence']
    assert docid(material['text']) == material['doc_id']
    assert sha256(material['text']) == material['text_sha256']


def classify(material, question, source_text, openie_status, native_status):
    validate_source(material, source_text)
    role = TEXT_ROLE_BY_QID[material['qid'][:8]][material['slot']-1]
    assert role in ROLE_TO_TYPE
    names = QUESTION_ENTITIES[material['qid'][:8]]
    assert all(name.casefold().replace(' ', '') in question.casefold().replace(' ', '')
               for name in names), (material['qid'], names, question)
    title = norm(material['source_title'])
    exact_title = any(title == norm(name) or title in norm(question) and len(title) >= 8 for name in names)
    override = DIFFERENT_ENTITY_CONTEXT.get((material['qid'][:8],material['slot']))
    if role == 'identity_ambiguous': identity = 'different_entity' if override else 'identity_ambiguous'
    elif role in ('question_hop', 'named_only'):
        identity = 'exact_entity' if exact_title else 'unresolved'
    else: identity = 'no_question_entity'
    relation = {'question_hop':'partial_relation', 'named_only':'entity_mention_only',
                'identity_ambiguous':'unresolved', 'related_other':'other_relation',
                'generic_definition':'generic_definition', 'unrelated':'no_supported_relation'}[role]
    question_role = {'question_hop':'first_or_second_hop_partial', 'named_only':'related_non_answer',
                     'identity_ambiguous':'identity_unresolved', 'related_other':'related_non_answer',
                     'generic_definition':'unrelated_fact', 'unrelated':'unrelated_fact'}[role]
    if material['qid'].startswith('7c7bf2d3') and material['slot'] == 2:
        question_role = 'possible_second_hop_requires_bridge_review'
    relation_direction = surface_direction(material['source_support_sentence'])
    native_feasibility = ('native_index_valid' if native_status == 'archived_valid' else
                          'native_index_failed' if native_status == 'partial_rejected' else
                          'observed_entities_and_triples' if openie_status == 'both_nonempty' else
                          'observed_empty_entities' if openie_status == 'entities_empty_triples_present' else
                          'observed_empty_triples' if openie_status == 'triples_empty' else 'not_observed')
    result = {'qid':material['qid'], 'slot':material['slot'], 'doc_id':material['doc_id'],
        'original_condition_label':material['condition'], 'question':question,
        'question_entities_json':list(names), 'candidate_entity':material['source_title'],
        'entity_identity':identity, 'relation_grounding':relation, 'question_role':question_role,
        'identity_context_evidence':override or 'unresolved_or_question_literal_only',
        'relation_direction':relation_direction, 'source_integrity':'verified_exact_original_corpus',
        'relation_direction_evidence':'surface_pattern_only_not_independent_fact_approval',
        'source_doc_id':material['source_doc_id'], 'source_title':material['source_title'],
        'source_full_sha256':material['source_sha256'],
        'source_support_sentence':material['source_support_sentence'],
        'candidate_sha256':material['text_sha256'],
        'generic_definition':role == 'generic_definition',
        'near_name_identity_risk':role == 'identity_ambiguous',
        'v3_material_type_provisional':ROLE_TO_TYPE[role],
        'native_feasibility':native_feasibility,
        'openie_exact_text_status':openie_status, 'native_condition_status':native_status,
        'qualification_decision':'pending_human_review',
        'evidence_level':'exact_source_plus_retrospective_text_screen',
        'independent_publication':False,
        'full_source_context_hash_verified':True,
        'full_source_independent_human_review':'pending_human_review'}
    validate_record(result)
    return result


def validate_record(record):
    assert record['entity_identity'] in ENTITY_STATUS
    assert record['relation_grounding'] in RELATION_STATUS
    assert record['v3_material_type_provisional'] in MATERIAL_TYPES
    assert record['qualification_decision'] == 'pending_human_review'
    assert record['source_integrity'] == 'verified_exact_original_corpus'
    assert record['source_doc_id'] and record['source_full_sha256']
    assert record['v3_material_type_provisional'] != 'QH' or record['relation_grounding'] == 'partial_relation'
    assert record['v3_material_type_provisional'] not in ('ID','GD') or record['relation_grounding'] != 'verified_relation'
