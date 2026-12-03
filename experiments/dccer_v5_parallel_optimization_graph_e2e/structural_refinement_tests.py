import copy
import unittest
from .structural_refinement import audit_contracts, qualifier_conflict, refine, skeleton


def plan(anchor, subject, predicate='country', obj='Canada', span='', title=None):
    return {'operation':{'kind':'SINGLE_CHAIN','operator':'PROJECT'},'anchors':[{'surface':anchor,'document_id':'anchor-doc','full_exact':True}],
        'branches':[{'anchor':anchor,'edges':[{'subject':subject,'predicate':predicate,'object':obj,'source_title':title or subject,'document_id':'other-doc','original_span':span}]}]}


class Contracts(unittest.TestCase):
    def test_parenthetical_year_conflict(self):
        self.assertTrue(qualifier_conflict('A (1975 film)','A (2015 film)'))

    def test_person_occupation_disambiguation(self):
        self.assertTrue(qualifier_conflict('Robin Green (politician)','Robin Green (actor)'))

    def test_partial_parenthesis_extraction(self):
        self.assertFalse(qualifier_conflict('A (1975 film)','A (1975 film'))

    def test_ordinal_identity(self):
        self.assertTrue(qualifier_conflict('Juan, 2nd Duke','Juan, 7th Duke'))

    def test_compatible_disambiguator_facets(self):
        self.assertFalse(qualifier_conflict('Thomas Fremantle (1765–1819)','Thomas Fremantle (Royal Navy officer)'))

    def test_actual_query_over_stale_anchor(self):
        p=plan('Try Again (Aaliyah song)','Try Again (Dilba song)')
        self.assertFalse(audit_contracts('What country is Try Again (Dilba song) from?',{},p)['identity'])

    def test_country_predicative_not_award_organisation(self):
        p=plan('A','A','country','Danish','A is a Danish Academy Award-winning director.')
        self.assertFalse(audit_contracts('What country is A from?',{},p)['source'])

    def test_title_word_is_not_question_slot(self):
        p=plan('Happy Birthday','Happy Birthday','date_of_birth')
        flags=audit_contracts('What nationality is the performer of Happy Birthday?',{},p)
        self.assertEqual(flags['slot'][0]['expected'],'country')

    def test_country_role_not_name_occurrence(self):
        p=plan('A','A','country','British','A is in British Columbia, Canada.')
        self.assertTrue(audit_contracts('Where is A?',{},p)['source'])

    def test_birth_death_attribution(self):
        p=plan('A','A','place_of_birth','Rome','A was born in Bologna and died in Rome.')
        self.assertTrue(audit_contracts('Where was A born?',{},p)['source'])

    def test_frozen_inputs_and_candidate_count(self):
        bad=plan('A (film)','A (novel)');good=plan('A (film)','A (film)')
        planner={'candidate_plans':[bad,good],'candidate_limit':40}
        decision={'selected':bad,'selected_rank':1,'candidate_scores':[3.,2.]}
        before=copy.deepcopy((planner,decision))
        result=refine('What country is A (film) from?',{},planner,decision,policy='IDENTITY')
        self.assertEqual(result['selected_rank'],2)
        self.assertEqual((planner,decision),before)
        self.assertEqual(len(result['candidate_scores']),2)


if __name__=='__main__':unittest.main()
