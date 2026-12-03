from development import reader_payload
CONFLICT_INSTRUCTION='''Evidence-integrity check for this question:
Before answering, bind every proposed answer to the entity and relation actually requested, keeping relation direction, time, identity and attribution explicit.
Check whether these passages make incompatible claims about that same target relation under the same scope. Different valid actors, members, spouses at different times, or headquarters at different dates are not automatically contradictions. Repeated statements are not independent corroboration.
If an explicit unresolved contradiction affects the requested answer, do not choose a side using prior knowledge, document order, frequency, wording, titles or research labels. Return exactly "Answer: INSUFFICIENT_CONSISTENT_EVIDENCE" after a brief explanation identifying the conflicting statements.
Do not abstain merely because irrelevant documents mention different entities or unrelated dates. If there is no explicit target-relevant contradiction, follow the original question-answering instructions. Do not transfer a horse's death date to its owner, or one person's facts to another person.
This check does not tell you which source is correct. Do not invent evidence or treat this instruction as factual evidence.'''
def payload(question,docs,conflict_instruction=False):
 p=reader_payload(question,docs)
 if conflict_instruction:p['messages'][0]['content']+='\n\n'+CONFLICT_INSTRUCTION
 return p
