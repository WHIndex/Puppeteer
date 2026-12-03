import unittest

from .run import classify_record, unique_rows


class AggregationTests(unittest.TestCase):
    def test_unknown_material_is_not_negative(self):
        self.assertEqual(classify_record('VALID','VALID','COMPLETE',None),'MATERIAL_VALIDITY_UNRESOLVED')
        self.assertEqual(classify_record('VALID','VALID','COMPLETE',False),'HISTORICAL_COMPLETE_IR_MATERIAL_NOT_QUALIFIED')

    def test_unknown_ir_status_not_qualified(self):
        self.assertEqual(classify_record('VALID','VALID','PENDING',True),'IR_STATUS_UNRESOLVED')

    def test_duplicate_rows_fail_before_overwrite(self):
        with self.assertRaisesRegex(RuntimeError,'DUPLICATE_TIER_KEY'):
            unique_rows([{'id':'q','value':1},{'id':'q','value':2}],lambda r:r['id'],'TIER')

    def test_valid_row_order_and_values_preserved(self):
        rows=[{'id':'q2','value':2},{'id':'q1','value':1}]
        result=unique_rows(rows,lambda r:r['id'],'TIER')
        self.assertEqual(list(result.values()),rows)


if __name__=='__main__':unittest.main(verbosity=2)
