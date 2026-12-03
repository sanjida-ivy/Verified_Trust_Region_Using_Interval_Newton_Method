import unittest
from PythonToComputationGraph import build_computation_graph
from Verify import verify_candidate_intervals


def group(*bounds):
    return {'intervals': [{'lower': lo, 'upper': hi} for lo, hi in bounds]}


class VerifyCandidatesTests(unittest.TestCase):
    def check(self, source, intervals, nominal=None, **options):
        graph = build_computation_graph(source, nominal or {'x': 2}, 'f')
        return verify_candidate_intervals(graph, intervals, **options)

    def test_all_intervals_including_other_branch(self):
        result = self.check('def f(x):\n if x>0:\n  return 1/x\n return abs(x)',
                            {'x': group((-3, -1), (1, 3))})
        rows = result['inputs']['x']['intervals']
        self.assertEqual([r['status'] for r in rows], ['CERTIFIED', 'CERTIFIED'])
        self.assertEqual([r['nominal_path'] for r in rows], ['NO', 'YES'])
        self.assertEqual([r['contains_nominal'] for r in rows], [False, True])
        self.assertEqual(result['totals']['CERTIFIED'], 2)

    def test_unsafe_midpoint_between_old_samples(self):
        result = self.check('def f(x):\n return 1/(x-1.5)', {'x': group((1, 2))})
        row = result['inputs']['x']['intervals'][0]
        self.assertEqual(row['status'], 'UNSAFE')
        self.assertEqual(row['counterexample']['x'], '3/2')

    def test_safe_samples_cannot_certify_hidden_pole(self):
        result = self.check('def f(x):\n return 1/(x-1.3)', {'x': group((1, 2))}, max_subdivisions=0)
        self.assertEqual(result['inputs']['x']['intervals'][0]['status'], 'UNKNOWN')

    def test_safety_allows_sqrt_endpoint_and_selector_kink(self):
        for source in ('import math\ndef f(x):\n return math.sqrt(x)',
                       'def f(x):\n return min(3, 2*x)+abs(x)'):
            with self.subTest(source=source):
                row = self.check(source, {'x': group((0, 4))})['inputs']['x']['intervals'][0]
                self.assertEqual(row['status'], 'CERTIFIED', row)

    def test_budget_fails_closed_and_fixed_range_is_certified(self):
        row = self.check('def f(x):\n return x', {'x': group((1, 3))}, max_samples=1)['inputs']['x']['intervals'][0]
        self.assertEqual(row['status'], 'UNKNOWN')
        row = self.check('def f(x):\n for i in range(2):\n  x=x+1\n return x',
                         {'x': group((1, 3))}, max_subdivisions=0)['inputs']['x']['intervals'][0]
        self.assertEqual(row['status'], 'CERTIFIED', row)

    def test_direct_truth_guard_does_not_hide_unsafe_branch(self):
        row = self.check('def f(x):\n if x:\n  return 1\n return 1/(x+0)',
                         {'x': group((-1, 1))})['inputs']['x']['intervals'][0]
        self.assertEqual(row['status'], 'UNSAFE')

    def test_missing_candidates_and_reversed_bounds(self):
        result = self.check('def f(x):\n return x', {})
        self.assertTrue(result['inputs']['x']['reason'])
        row = self.check('def f(x):\n return x', {'x': group((3, 1))})['inputs']['x']['intervals'][0]
        self.assertEqual(row['status'], 'UNKNOWN')

    def test_coordinate_slices_do_not_claim_joint_box(self):
        result = self.check('def f(x,y):\n return 1/(x-y)',
            {'x': group((1, 3)), 'y': group((-1, 1))}, {'x': 2, 'y': 0})
        self.assertEqual(result['totals']['CERTIFIED'], 2)
        self.assertIn('Joint combinations are not certified', result['scope'])

    def test_subdivision_can_resolve_dependency_overestimation(self):
        row = self.check('def f(x):\n return 1/(x-x+0.3)',
                         {'x': group((0, 1))})['inputs']['x']['intervals'][0]
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertGreater(len(row['certified_pieces']), 1)

    def test_nominal_sine_example_coordinate_intervals(self):
        source = 'import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n  return 1/c+min(3,2*c)\n return abs(c)'
        result = self.check(source, {'x': group((0.52359977560526294,2.617992875712519)),
            'p': group((-0.59070157317431826,0.90929642682568168))}, {'x':2, 'p':0.5})
        self.assertEqual(result['totals']['CERTIFIED'], 2, result)

    def test_results_display_rows_details_and_scope(self):
        from unittest.mock import patch
        from UI.verification_view import render_interval_verification
        checked = self.check('def f(x): return 1/x',
            {'x': group((-2, -1), (-1, 1), (1, 3))}, max_subdivisions=0)
        with patch('UI.verification_view.st') as ui:
            render_interval_verification(checked)
        rows = ui.dataframe.call_args.args[0]
        self.assertEqual([row['Safety'] for row in rows], ['Verified', 'Unsafe', 'Verified'])
        ui.expander.assert_not_called()
        ui.json.assert_not_called()
        ui.markdown.assert_any_call('**x: verified intervals on the nominal path**')
        self.assertTrue(any(str(call.args[0]).startswith('- ') for call in ui.markdown.call_args_list))
        ui.caption.assert_any_call(checked['scope'])

    def test_summary_includes_all_safe_nominal_path_intervals(self):
        from unittest.mock import patch
        from UI.verification_view import render_interval_verification
        checked = self.check('def f(x): return 1/x',
            {'x': group((-3, -1), (-1, 1), (1, 3), (4, 5))}, max_subdivisions=0)
        # The negative and distant positive intervals do not contain x=2.
        with patch('UI.verification_view.st') as ui:
            render_interval_verification(checked)
        lists = [call.args[0] for call in ui.markdown.call_args_list
                 if call.args and str(call.args[0]).startswith('- ')]
        self.assertEqual(len(lists), 1)
        self.assertEqual(len(lists[0].splitlines()), 3)
        self.assertIn('[-3, -1]', lists[0])
        self.assertIn('[4, 5]', lists[0])
        ui.caption.assert_any_call('3 of 4 candidate intervals: Safety = Verified and Nominal path = Yes.')
