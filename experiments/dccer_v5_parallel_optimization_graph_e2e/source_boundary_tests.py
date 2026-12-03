import copy,unittest
from .source_boundary import resolve_boundary,repair_source_boundary,_distinct

class Boundaries(unittest.TestCase):
    def test_country_projection_contract_preserved(self):
        r=resolve_boundary('Chinese','COUNTRY','She is a Chinese filmmaker.','country',{})
        self.assertEqual(r['value'],'Chinese');self.assertEqual(r['canonical'],'china')
    def test_observable_person_title(self):
        span='The father is film director Alain Poiré.'
        r=resolve_boundary('film director Alain Poiré','PERSON',span,'father',{'docs':['Alain Poiré\nAlain Poiré was a producer.']})
        self.assertEqual(r['value'],'Alain Poiré')
    def test_ordinal_person_not_number(self):
        r=resolve_boundary('John Lyon, 3rd Lord Glamis','PERSON','He was the son of John Lyon, 3rd Lord Glamis.','father',{})
        self.assertEqual(r['status'],'RESOLVED')
    def test_location_family_tail(self):
        r=resolve_boundary('Medellín, Spain, to a family of lesser nobility','LOCATION','Born in Medellín, Spain, to a family of lesser nobility.','place_of_birth',{})
        self.assertEqual(r['value'],'Medellín, Spain')
    def test_location_following_event(self):
        r=resolve_boundary('Taipei, but later moved to Los Angeles with her family','LOCATION','She was born in Taipei, but later moved to Los Angeles with her family.','place_of_birth',{})
        self.assertEqual(r['value'],'Taipei')
    def test_two_children_remain_ambiguous(self):
        span='She has daughters Alia Bhatt and Shaheen Bhatt.'
        r=resolve_boundary('Alia Bhatt and Shaheen Bhatt','PERSON',span,'child',{'docs':['Alia Bhatt\nActor.','Shaheen Bhatt\nWriter.']})
        self.assertNotEqual(r['status'],'RESOLVED')
    def test_restore_source_nonascii(self):
        r=resolve_boundary('volker schl ndorff','PERSON','She married Volker Schlöndorff.','spouse',{})
        self.assertEqual(r['value'],'Volker Schlöndorff')
    def test_no_hidden_name_completion(self):
        r=resolve_boundary('Capt','PERSON','He was the son of Capt.','father',{})
        self.assertEqual(r['status'],'UNCERTAIN')
    def test_family_clause_name_independent(self):
        for person,relative in [('Ada Example','Evan Example'),('Nora Sample','Mira Sample')]:
            value=f'{person}, daughter of {relative}'
            r=resolve_boundary(value,'PERSON',f'Her mother was {value}.','mother',{})
            self.assertEqual(r['value'],person)
    def test_second_name_without_relation_not_silently_removed(self):
        for other in ['Patrizia','Nora']:
            value=f'Ada Example, {other} Example'
            r=resolve_boundary(value,'PERSON',f'Names: {value}.','mother',{})
            self.assertEqual(r['value'],value)
    def test_date_overlap_uncertain(self):
        year=resolve_boundary('1950','DATE');day=resolve_boundary('4 May 1950','DATE')
        self.assertEqual(_distinct(year,day),'UNCERTAIN')
        self.assertEqual(_distinct(day,year),'UNCERTAIN')
    def test_date_disjoint_and_same(self):
        a=resolve_boundary('4 May 1950','DATE');b=resolve_boundary('5 May 1950','DATE')
        self.assertEqual(_distinct(a,b),'DISTINCT');self.assertEqual(_distinct(a,a),'EQUIVALENT')
    def test_structural_edges_immutable(self):
        edge={'subject':'A','predicate':'father','object':'film director B Name','original_span':'His father was film director B Name.'}
        p={'operation':{'kind':'SINGLE_CHAIN','operator':'PROJECT','output_type':'PERSON'},'branches':[{'anchor':'A','edges':[edge]}],'alternative':{'entity':'Other Person','source_span':'His father was Other Person.','type':'PERSON','ready':True}}
        old=copy.deepcopy(p);r=repair_source_boundary(p,'Who is the father of A?',{})
        self.assertEqual(p,old);self.assertEqual(r['branches'],p['branches'])

if __name__=='__main__':unittest.main()
