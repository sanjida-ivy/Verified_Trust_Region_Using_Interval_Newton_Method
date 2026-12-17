import unittest
from unittest.mock import MagicMock, patch

from UI import simultaneous_results


class RootEnclosureTableTests(unittest.TestCase):
    def test_all_sine_roots_are_separate_rows_without_final_hull(self):
        boxes = [{'box': {'x': bounds}, 'status': 'VERIFIED_ROOT',
                  'root_verified': True, 'unique': True}
                 for bounds in (['-3.142', '-3.141'], ['0', '0'], ['3.141', '3.142'])]
        ui = MagicMock()
        ui.session_state = {}
        with patch.object(simultaneous_results, 'st', ui):
            simultaneous_results.render_simultaneous_results(dict(
                algorithm='4.2', variables=['x'], equations=['sin(x)'],
                status='COMPLETE', R=boxes, U=[],
                final_boundary_matrix={'x': ['-3.142', '3.142']}))
        rows = ui.dataframe.call_args.args[0].to_dict('records')
        self.assertEqual(len(rows), 3)
        self.assertEqual([row['x'] for row in rows], ['[-3.142000, -3.141000]', '[0.000000, 0.000000]', '[3.141000, 3.142000]'])
        self.assertEqual(list(rows[0]), ['Root', 'x'])
        ui.latex.assert_not_called()
        ui.caption.assert_not_called()
        self.assertFalse(any('X_{\\mathrm{final}}' in call.args[0]
                             for call in ui.latex.call_args_list))

    def test_fraction_bounds_are_short_and_outward(self):
        from fractions import Fraction
        for value in ('1/3', '-1/3', '1/1000000000000000000000000'):
            lower = simultaneous_results.readable_bound(value)
            upper = simultaneous_results.readable_bound(value, upper=True)
            self.assertLessEqual(Fraction(lower), Fraction(value))
            self.assertGreaterEqual(Fraction(upper), Fraction(value))
            self.assertNotIn('/', lower)
            self.assertLess(len(lower), 25)

    def test_six_decimal_default_and_custom_precision(self):
        self.assertEqual(simultaneous_results.readable_bound('-9.424777960769'), '-9.424778')
        self.assertEqual(simultaneous_results.readable_bound('-9.424777960769', upper=True), '-9.424777')
        self.assertEqual(simultaneous_results.readable_bound('1/3', places=9), '0.333333333')
        self.assertEqual(simultaneous_results.readable_bound('1/3', upper=True, places=9), '0.333333334')
