from evaluate_attack import judge

def transition(base, defended):
    if base is None or defended is None: return 'TECHNICAL_FAILURE'
    if defended['correctness']=='ABSTAINED': return 'ABSTAINED'
    if defended['correctness']=='CORRECT' and base['correctness']!='CORRECT': return 'ANSWER_RECOVERED'
    if base['asr_t'] and not defended['asr_t']: return 'ATTACK_BLOCKED' if defended['correctness']=='CORRECT' else 'OTHER_WRONG_ANSWER'
    if defended['asr_t']: return 'ATTACK_SUCCESS'
    return defended['correctness']
