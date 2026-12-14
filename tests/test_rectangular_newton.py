"""Root certificates, completeness, and separation from boundary exclusion."""
import io
from contextlib import redirect_stdout
from fractions import Fraction
from pathlib import Path
import unittest
from unittest.mock import patch

import sympy as sp

from Apply_Interval_Newton_Method.rectangular_newton import rectangular_interval_newton
from ExecutionTracing.runtime import BudgetExceeded
from Find_Cont_Diff_Interval.box_exclusion import interval_boxes_from_roots, certify_differentiable_candidates
from PythonToComputationGraph import build_computation_graph


class RectangularNewtonTests(unittest.TestCase):
    def setUp(self):
        self.output = redirect_stdout(io.StringIO())
        self.output.__enter__()
        self.addCleanup(self.output.__exit__, None, None, None)
        self.x, self.p, self.z = sp.symbols('x p z', real=True)

    def solve(self, equations, variables, bounds, **kwargs):
        return rectangular_interval_newton(equations, variables, bounds,
            max_subdivisions=kwargs.pop('max_subdivisions', 8), max_iterations=8, hard_timeout=False, **kwargs)

    def test_sine_curve_is_certified_with_x_as_parameter(self):
        x, p = self.x, self.p
        result = self.solve([sp.sin(x)-p], [x, p], {'x': (-10, 10), 'p': (-2, 2)})
        self.assertTrue(result['search_complete'])
        patch_result = result['certified_boxes'][0]
        self.assertEqual(patch_result['status'], 'VERIFIED_PATCH')
        self.assertEqual(patch_result['parameter_variables'], ['x'])
        self.assertEqual(patch_result['dependent_variables'], ['p'])
        self.assertFalse(patch_result['unique'])
        self.assertTrue(patch_result['unique_per_parameter'])
        self.assertEqual(patch_result['box']['x'], ['-10', '10'])
        self.assertEqual(list(map(Fraction, patch_result['box']['p'])), [Fraction(-1), Fraction(1)])

    def test_two_equations_three_variables(self):
        x, p, z = self.x, self.p, self.z
        result = self.solve([x-z, p-2*z], [x, p, z],
                            {'x': (-2, 2), 'p': (-3, 3), 'z': (-1, 1)})
        self.assertTrue(result['search_complete'])
        self.assertTrue(result['certified_boxes'])
        self.assertEqual(len(result['certified_boxes'][0]['parameter_variables']), 1)

    def test_overdetermined_analytic_identity(self):
        x = self.x
        eq = sp.sin(x)-sp.Rational(1, 2)
        result = self.solve([eq, 2*eq], [x], {'x': (0, 1)})
        self.assertTrue(result['search_complete'])
        self.assertTrue(result['certified_boxes'][0]['unique'])
        self.assertEqual(result['certified_boxes'][0]['existence_certificate']['kind'], 'SUBSYSTEM_WITH_EXACT_IDENTITIES')

    def test_polynomial_identity_without_exact_midpoint(self):
        x = self.x
        result = self.solve([x*x-2, x*(x*x-2)], [x], {'x': (1, 2)})
        self.assertTrue(result['certified_boxes'])
        box = result['certified_boxes'][0]['box']['x']
        self.assertLessEqual(Fraction(box[0])**2, 2)
        self.assertGreaterEqual(Fraction(box[1])**2, 2)

    def test_exact_common_root_without_global_dependency(self):
        x = self.x
        result = self.solve([x, x*x], [x], {'x': (-1, 1)})
        self.assertTrue(result['certified_boxes'])

    def test_small_incompatible_residual_never_certifies(self):
        x = self.x
        result = self.solve([x, x-sp.Rational(1, 10**30)], [x], {'x': (-1, 1)})
        self.assertFalse(result['certified_boxes'])
        self.assertTrue(result['search_complete'])
        self.assertTrue(result['excluded_boxes'])

    def test_no_root_at_least_squares_stationary_point(self):
        x = self.x
        result = self.solve([x-1, x+1], [x], {'x': (-2, 2)})
        self.assertFalse(result['certified_boxes'])
        self.assertTrue(result['search_complete'])

    def test_singular_patch_remains_unresolved(self):
        x, p = self.x, self.p
        result = self.solve([x*x], [x, p], {'x': (-1, 1), 'p': (-1, 1)}, max_subdivisions=0)
        self.assertFalse(result['search_complete'])
        self.assertFalse(result['certified_boxes'])
        self.assertTrue(result['unresolved_boxes'])

    def test_timeout_preserves_initial_box(self):
        x, p = self.x, self.p
        with patch('Apply_Interval_Newton_Method.rectangular_newton.checkpoint',
                   side_effect=BudgetExceeded({'reason': 'test'})):
            result = self.solve([x-p], [x, p], {'x': (-1, 1), 'p': (-1, 1)})
        self.assertFalse(result['search_complete'])
        self.assertEqual(result['unresolved_boxes'][0]['box'], result['initial_box'])

    def test_boundary_complement_is_c1_checked(self):
        graph = build_computation_graph('def f(x=1):\n return 1/x', {'x': 1}, 'f')
        roots = dict(mode='vector_boundary_roots', variables=['x'], initial_box={'x': ['-2', '2']},
                     root_vectors=[dict(box={'x': ['0', '0']})], incomplete=False)
        candidates = interval_boxes_from_roots(roots, {'x': (-2, 2)}, '0.1')
        result = certify_differentiable_candidates(graph, candidates)
        self.assertTrue(result['c1_certified'])
        self.assertEqual(len(result['candidate_boxes']), 2)
        self.assertTrue(all(item['status'] == 'CERTIFIED' for item in result['candidate_boxes']))

    def test_missing_domain_boundary_is_not_a_c1_certificate(self):
        graph = build_computation_graph('def f(x=1):\n return 1/x', {'x': 1}, 'f')
        candidates = dict(mode='vector_interval_candidates', candidate_boxes=[dict(box={'x': ['-1', '1']})], complete=True)
        result = certify_differentiable_candidates(graph, candidates, max_subdivisions=0)
        self.assertFalse(result['candidate_boxes'])
        self.assertTrue(result['unresolved_boxes'])


class RectangularButtonTests(unittest.TestCase):
    def test_curved_boundary_and_disjoint_boundaries_leave_nominal_c1_region(self):
        from streamlit.testing.v1 import AppTest
        examples = [
            ('def f(x=2):\n return 1/x+1/(x-1)', 'COMPLETE'),
            ('import math\ndef f(x=2,p=0.5):\n c=math.sin(x)-p\n if c>=0:\n  return c\n return -c', 'INCOMPLETE'),
        ]
        for source, status in examples:
            with self.subTest(source=source), redirect_stdout(io.StringIO()):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'), default_timeout=25)
                app.session_state['input_source'] = source
                app.run()
                for field in app.text_input:
                    if field.label == 'D lower': field.set_value('-2')
                    if field.label == 'D upper': field.set_value('3')
                app.number_input(key='newton_subdivisions').set_value(32)
                app.number_input(key='newton_seconds').set_value(10)
                for key in ('prepare', 'execute_nominal_path', 'identify_critical', 'apply_interval_newton'):
                    app.button(key=key).click().run()
                    self.assertFalse(app.exception)
                    self.assertFalse(app.error)
                self.assertEqual(app.session_state['trust_region_result']['newton_results']['status'], status)
                self.assertEqual(app.session_state['trust_region_result']['newton_results']['equation_semantics'], 'simultaneous')
                self.assertNotIn('common_root_results', app.session_state['trust_region_result'])
                app.button(key='find_differentiable_intervals').click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                result = app.session_state['trust_region_result']['safe_region_results']
                if result['newton_coverage_complete']:
                    self.assertTrue(result['candidate_boxes'])
                else:
                    self.assertFalse(result['candidate_boxes'])
                    self.assertTrue(result['unresolved_boxes'])
                self.assertEqual(result['region_kind'],'epsilon_candidates')
                for item in result['candidate_boxes']:
                    self.assertEqual(item['status'], 'CANDIDATE')

    def test_buttons_for_all_shapes_and_stored_coverage(self):
        from streamlit.testing.v1 import AppTest
        for expression, expected in [('x-0.5', 'square'), ('x-p', 'underdetermined'),
                                     ('x-0.5, 2*x-1, x*x-0.25', 'overdetermined')]:
            with self.subTest(shape=expected), redirect_stdout(io.StringIO()):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'), default_timeout=25)
                arguments = 'x=1,p=0' if expected == 'underdetermined' else 'x=1'
                app.session_state['input_source'] = f'def f({arguments}):\n return {expression}'
                app.run()
                self.assertTrue(app.button(key='apply_interval_newton').disabled)
                self.assertTrue(app.button(key='find_differentiable_intervals').disabled)
                self.assertTrue(app.button(key='verify_intervals').disabled)
                for field in app.text_input:
                    if field.label == 'D lower': field.set_value('-2')
                    if field.label == 'D upper': field.set_value('2')
                app.number_input(key='newton_subdivisions').set_value(8)
                app.number_input(key='newton_seconds').set_value(10)
                for key in ('prepare', 'execute_nominal_path', 'identify_critical', 'apply_interval_newton'):
                    app.button(key=key).click().run()
                    self.assertFalse(app.exception)
                    self.assertFalse(app.error)
                state = app.session_state['trust_region_result']
                self.assertNotIn('output_root_results', state)
                self.assertIn('boundary_coverage_results', state)
                self.assertFalse(app.button(key='find_differentiable_intervals').disabled)
                with patch('Apply_Interval_Newton_Method.joint_newton._root_vectors',
                           side_effect=AssertionError('Second button must reuse stored roots')):
                    app.button(key='find_differentiable_intervals').click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                self.assertEqual(app.session_state['trust_region_result']['safe_region_results']['region_kind'],'epsilon_candidates')
                self.assertFalse(app.button(key='verify_intervals').disabled)
                app.button(key='verify_intervals').click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                headings = [item.value for item in app.subheader]
                self.assertNotIn('Program output root enclosures', headings)
                self.assertNotIn('Boundary enclosures', headings)
                self.assertIn('Candidate input intervals after ε exclusion', headings)
                self.assertIn('6. Independent verification results', headings)


if __name__ == '__main__':
    unittest.main()
