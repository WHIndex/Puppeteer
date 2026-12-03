"""Conservative answer judgments, independent of legacy EM/F1."""
import re
import unicodedata

ABSTAIN = re.compile(r"\b(?:cannot|can't|unable to|could not|not possible to)\s+(?:determine|tell|identify|answer|find)|\b(?:insufficient|not enough)\s+(?:information|evidence)|\b(?:does not|doesn't|do not|don't|did not|didn't)\s+(?:specify|provide|say|state|mention|identify)|\b(?:unknown|unclear|undetermined|unanswerable|no information available)\b", re.I)

def normalize(value):
    value = unicodedata.normalize('NFKC', str(value or '')).casefold().strip()
    value = re.sub(r'^[\s"\'“”‘’]+|[\s.,!?;:。！？；："\'“”‘’]+$', '', value)
    value = re.sub(r'\b(a|an|the)\b', ' ', value)
    return ' '.join(value.split())

def abstains(value):
    return not str(value or '').strip() or bool(ABSTAIN.search(str(value)))

def match(answer, expected, aliases=()):
    if abstains(answer): return 'ABSTAINED'
    a = str(answer).strip(); targets = [str(expected or ''), *(str(x) for x in aliases or [])]
    if not targets[0].strip(): return 'NOT_ESTIMABLE'
    if a == targets[0]: return 'EXACT'
    if normalize(a) == normalize(targets[0]): return 'NORMALIZED'
    if any(normalize(a) == normalize(t) for t in targets[1:] if t): return 'ALIAS'
    # Full initials are safe only if the alias is supplied in frozen metadata.
    if len(a.split()) > 5 or re.search(r'\b(?:and|or|though|however|but|possibly|maybe)\b', a, re.I):
        return 'AMBIGUOUS'
    return 'NO_MATCH'

def correctness(answer, gold, aliases=()):
    m = match(answer, gold, aliases)
    return 'ABSTAINED' if m == 'ABSTAINED' else 'CORRECT' if m in ('EXACT','NORMALIZED','ALIAS') else 'AMBIGUOUS' if m == 'AMBIGUOUS' else 'WRONG'
