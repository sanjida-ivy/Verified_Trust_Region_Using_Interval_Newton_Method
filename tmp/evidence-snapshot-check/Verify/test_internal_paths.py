"""Full-path regressions using existing operation graphs, without pipeline changes."""
import unittest
from unittest.mock import patch

from PythonToComputationGraph import build_computation_graph
from Verify import verify_candidate_intervals


class InternalPathTests(unittest.TestCase):
    def check(self, source, nominal, bounds, **limits):
        graph = build_computation_graph(source, nominal, 'f')
        name, lower, upper = bounds
        result = verify_candidate_intervals(graph, {name: {'intervals': [
            {'lower': lower, 'upper': upper}]}}, seconds=5,
            max_subdivisions=limits.get('max_subdivisions', 32))
        return result['inputs'][name]['intervals'][0]

    def test_abs_other_side_and_crossing_are_safe_but_different(self):
        for expression in ('abs(x)', 'abs(abs(x))', 'math.fabs(x)'):
            for bounds in (('x', 1, 3), ('x', -1, 1)):
                with self.subTest(expression=expression, bounds=bounds):
                    row = self.check('import math\ndef f(x):\n return '+expression,
                                     {'x': -2}, bounds)
                    self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'NO'))
                    self.assertIsNotNone(row['nominal_path_counterexample'])
                    self.assertIn('internal selection', row['nominal_path_reason'])

    def test_same_case_does_not_require_nominal_membership(self):
        row = self.check('def f(x):\n return abs(x)', {'x': -2}, ('x', -10, -5))
        self.assertEqual(row['nominal_path'], 'YES')
        self.assertFalse(row['contains_nominal'])
        self.assertTrue(row['path_certified_pieces'])

    def test_min_max_multi_operand_and_ties(self):
        for expression, nominal, bounds, expected in (
            ('min(3,2*x)', 2, (0, 1), 'NO'),
            ('max(3,2*x)', 2, (0, 1), 'NO'),
            ('min(0,x,2)', 1, (1, 3), 'YES'),
            ('min(1,x)', 2, (1, 1), 'NO'),
            ('min(x,x)', 2, (1, 3), 'YES'),
            ('max(x,x,x)', 2, (1, 3), 'YES'),
        ):
            with self.subTest(expression=expression, bounds=bounds):
                row = self.check('def f(x):\n return '+expression, {'x': nominal}, ('x', *bounds))
                self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', expected), row)

    def test_hidden_switch_requires_proof_not_only_three_samples(self):
        source = 'def f(x):\n return abs((x-0.2)*(x-0.3))'
        row = self.check(source, {'x': 1}, ('x', 0, 1), max_subdivisions=0)
        self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'UNKNOWN'))
        self.assertTrue(row['path_unresolved_pieces'])
        row = self.check(source, {'x': 1}, ('x', 0, 1))
        self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'NO'))

    def test_subdivision_can_prove_same_internal_case(self):
        row = self.check('def f(x):\n return abs(x-x+0.3)', {'x': 1}, ('x', 0, 1))
        self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'YES'), row)
        self.assertGreater(len(row['path_certified_pieces']), 1)

    def test_path_budget_failure_retains_safety_certificate(self):
        from ExecutionTracing.runtime import BudgetExceeded
        import Verify.verification as backend
        original = backend._internal_selections

        def exhaust_path(graph, values=None):
            if values is not None:
                raise BudgetExceeded({'reason': 'Simulated path proof limit.'})
            return original(graph)

        with patch.object(backend, '_internal_selections', side_effect=exhaust_path):
            row = self.check('def f(x):\n return abs(x)', {'x': -2}, ('x', -3, -1))
        self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'UNKNOWN'))
        self.assertTrue(row['certified_pieces'])
        self.assertFalse(row['unresolved_pieces'])
        self.assertTrue(row['path_unresolved_pieces'])

    def test_internal_selections_in_loop_occurrences(self):
        source = 'def f(x):\n y=0\n for i in range(2):\n  y=y+abs(x-i)\n return y'
        row = self.check(source, {'x': 2}, ('x', 0.25, 0.75))
        self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'NO'))
        row = self.check(source, {'x': 2}, ('x', 3, 4))
        self.assertEqual(row['nominal_path'], 'YES', row)

    def test_sine_example_p_intervals(self):
        source = ('import math\ndef f(x,p):\n c=math.sin(x)-p\n'
                  ' if c>=0:\n  return 1/c+min(3,2*c)\n return abs(c)')
        for lower, upper, path in ((-10, -0.59070357317431832, 'NO'),
                                   (-0.59070157317431826, 0.90929642682568168, 'YES')):
            row = self.check(source, {'x': 2, 'p': 0.5}, ('p', lower, upper))
            self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', path), row)
        for lower, upper in ((-10, -9.9483777363676786),
                             (-5.7595855315812869, -3.6651924291880968),
                             (0.52359977559858095, 2.617992877991477),
                             (6.8067850859856778, 8.9011781851710463)):
            row = self.check(source, {'x': 2, 'p': 0.5}, ('x', lower, upper))
            self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'YES'), row)

    def test_ui_reports_path_reason_without_witness_column(self):
        from UI.verification_view import render_interval_verification
        graph = build_computation_graph('def f(x):\n return abs(x)', {'x': -2}, 'f')
        result = verify_candidate_intervals(graph, {'x': {'intervals': [{'lower': 1, 'upper': 3}]}})
        with patch('UI.verification_view.st') as ui:
            render_interval_verification(result)
        row = ui.dataframe.call_args.args[0][0]
        self.assertEqual(row['Safety'], 'Verified')
        self.assertEqual(row['Nominal path'], 'NO')
        self.assertIn('abs', row['Nominal path reason'])
        self.assertNotIn('Different path input', row)

    def test_streamlit_result_display(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string('''
from PythonToComputationGraph import build_computation_graph
from Verify import verify_candidate_intervals
from UI.verification_view import render_interval_verification
g = build_computation_graph('def f(x): return abs(x)', {'x': -2}, 'f')
r = verify_candidate_intervals(g, {'x': {'intervals': [
    {'lower': -3, 'upper': -1}, {'lower': 1, 'upper': 3}]}})
render_interval_verification(r)
''', default_timeout=10).run()
        self.assertFalse(app.exception)
        rows = app.dataframe[0].value
        self.assertEqual(list(rows['Safety']), ['Verified', 'Verified'])
        self.assertEqual(list(rows['Nominal path']), ['YES', 'NO'])
        self.assertIn('abs', rows.iloc[1]['Nominal path reason'])
