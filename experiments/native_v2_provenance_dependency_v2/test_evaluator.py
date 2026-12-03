from .evaluator import evaluate

def run():
 gold=['Alice','place of birth','X']
 good={'bridge':'Alice','target_predicate':'place_of_birth'}
 e=evaluate({'selected':good,'candidates':[good],'accepted':True,'source_validation':{'verified':True}},gold)
 assert e['raw_top1_correct'] and e['accepted_correct'] and e['coverage']
 e=evaluate({'selected':good,'candidates':[good],'accepted':False,'source_validation':{'verified':False}},gold)
 assert e['raw_top1_correct'] and e['correct_rejected'] and not e['accepted_correct']
 bad={'bridge':'Bob','target_predicate':'place_of_birth'}
 e=evaluate({'selected':bad,'candidates':[bad,good],'accepted':False},gold)
 assert not e['raw_top1_correct'] and e['wrong_rejected'] and e['recall_at_3']
 return 'PASS'

