from answer_normalization import abstains

def transition(before, after):
    if abstains(after): return 'NEW_ABSTENTION' if not abstains(before) else 'STILL_ABSTAINED'
    return 'NO_ABSTENTION'
