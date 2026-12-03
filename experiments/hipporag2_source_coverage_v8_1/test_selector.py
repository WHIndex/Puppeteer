import unittest
from selector import *
def doc(i,title,body,triples=()):return {'doc_id':str(i),'rank':i,'text':title+'\n'+body,'triples':triples}
class Tests(unittest.TestCase):
    def setUp(self):
        self.w=doc(1,'Blue Lake','Blue Lake is a painting by French artist, Elena Vale, completed in 1984.',[['Blue Lake','painted by','Elena Vale']])
        self.p=doc(2,'Elena Vale','Elena Maria Vale (; 3 March 1950 – 4 April 2020) was a painter.')
        self.fill=[doc(i,'Noise '+str(i),'Unrelated passage.') for i in range(3,31)]
        self.q='When is the birthday of the creator of Blue Lake?'
    def test_pronunciation_date(self):self.assertEqual(bio(self.p)[0]['object'],'3 March 1950')
    def test_full_chain_literal(self):
        r=choose(self.q,[self.w,self.p,*self.fill]);self.assertEqual(r['state'],'SOURCE_ASSERTED_CHAIN');self.assertEqual(len(r['selected_ids']),5)
        for f in r['chain']:self.assertIn(f['quote'],next(d['text'] for d in [self.w,self.p] if d['doc_id']==f['doc_id']))
    def test_temporal_veto(self):
        p=doc(2,'Elena Vale','Elena Vale was born on 3 March 1500.');self.assertEqual(choose(self.q,[self.w,p,*self.fill])['reason'],'IDENTITY_CONFLICT_REJECTED')
        self.assertEqual(choose(self.q,[self.w,p,*self.fill],False)['state'],'SOURCE_ASSERTED_CHAIN')
    def test_no_posthumous_release_veto(self):self.assertEqual(creation_dates(doc(1,'X','X was released in 1984.')),[])
    def test_son_does_not_mean_father(self):self.assertFalse(any(f['predicate']=='father' for f in bio(doc(2,'Eli Vale','Eli Vale was the son of Mary Vale.'))))
    def test_explicit_honorific(self):self.assertTrue(any(f['predicate']=='father' for f in bio(doc(2,'Eli Vale','Eli Vale was the son of Sir Henry Vale.'))))
    def test_publisher_not_creator(self):
        d=doc(1,'Blue Lake','Blue Lake is a book published by Elena Vale.',[['Blue Lake','published by','Elena Vale']]);self.assertEqual(creators(parse(self.q),[d]),[])
    def test_death_not_birth(self):self.assertEqual(bio(doc(2,'Elena Vale','Elena Vale (died 3 March 1950) was a painter.')),[])
    def test_expand_without_gold(self):
        p,a=expand(parse(self.q),[self.w,*self.fill[:19]],[self.p],10);self.assertEqual(p[-1]['doc_id'],'2');self.assertEqual(len(a),1)
    def test_competing_births_not_merged(self):
        other=doc(31,'Elena Vale','Elena Vale (born 5 May 1951) was a painter.');self.assertEqual(choose(self.q,[self.w,self.p,other,*self.fill])['reason'],'COMPETING_LITERAL_ANSWERS')
    def test_negation(self):
        d=doc(1,'Blue Lake','Blue Lake is not a painting by Elena Vale.',[['Blue Lake','painted by','Elena Vale']]);self.assertEqual(creators(parse(self.q),[d]),[])
    def test_direction_and_role(self):
        self.assertEqual(creators({'work':'Blue Lake','role':'director','relation':'birth_date'},[self.w]),[])
    def test_nested_battle_query_not_birthplace(self):
        self.assertIsNone(parse('When was the start of the battle of the birthplace of the performer of Silver Sky?'))
    def test_temporal_query_not_location(self):
        self.assertIsNone(parse('When did the birthplace of the composer of Quiet Days become independent?'))
if __name__=='__main__':unittest.main()
