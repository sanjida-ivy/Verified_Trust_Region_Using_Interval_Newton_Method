"""Exercise the button's common entry point with full-system counterexamples."""
import contextlib
import io
import unittest
from unittest.mock import patch

import sympy as sp

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from Apply_Interval_Newton_Method.joint_newton import _root_vectors, isolate_boundary_boxes
from Apply_Interval_Newton_Method.vector_newton import box_intervals
from ExecutionTracing.runtime import BudgetExceeded


class GeneralizedFrameworkTests(unittest.TestCase):
    def run_case(self, source, nominal, bounds, **kwargs):
        graph = build_computation_graph(source, nominal, 'f')
        with contextlib.redirect_stdout(io.StringIO()):
            return apply_generalized_interval_newton(identify_critical_operations(graph), graph,
                bounds, max_seconds=10, max_subdivisions=kwargs.pop('max_subdivisions', 8),
                max_iterations=8, hard_timeout=kwargs.pop('hard_timeout', False), **kwargs)

    def test_screenshot_inconsistent_system_never_certifies(self):
        r = self.run_case('def f(x):\n return x, x-1', {'x': 0}, {'x': (-2, 2)})
        out = r['output_root_results']
        self.assertEqual(out['status'], 'NO_ROOT')
        self.assertTrue(out['search_complete'])
        self.assertFalse(out['certified_boxes'])
        self.assertEqual(r['newton_framework']['jacobian_shape'], [2, 1])

    def test_square_and_supervised_workers(self):
        r = self.run_case('def f(x,y):\n return x-1, y-2', {'x': 0, 'y': 0},
                          {'x': (-3, 3), 'y': (-3, 3)}, hard_timeout=True)
        self.assertEqual(r['output_root_results']['status'], 'VERIFIED_ROOT')
        self.assertEqual(r['newton_framework']['output_method'], 'Matrix Interval Newton')

    def test_underdetermined_keeps_interval_parameter(self):
        r = self.run_case('def f(x,p):\n return x*x-p', {'x': 1.5, 'p': 2.5},
                          {'x': (1, 2), 'p': (0, 5)})
        patch = r['output_root_results']['certified_boxes'][0]
        self.assertEqual(patch['status'], 'VERIFIED_PATCH')
        self.assertEqual(patch['parameter_variables'], ['x'])
        self.assertFalse(patch['unique'])

    def test_extra_polynomial_equation_requires_exact_compatibility(self):
        r = self.run_case('def f(x):\n return x*x-2, x*(x*x-2)', {'x': 1.5}, {'x': (1, 2)})
        out = r['output_root_results']
        self.assertTrue(out['certified_boxes'])
        self.assertEqual(out['certified_boxes'][0]['existence_certificate']['kind'],
                         'SUBSYSTEM_WITH_EXACT_IDENTITIES')

    def test_singular_nonisolated_system_remains_unresolved(self):
        r = self.run_case('def f(x,y):\n return x*x, 2*x*x', {'x': 0, 'y': 0},
                          {'x': (-1, 1), 'y': (-1, 1)}, max_subdivisions=0)
        self.assertEqual(r['output_root_results']['status'], 'UNRESOLVED')
        self.assertFalse(r['output_root_results']['certified_boxes'])
        self.assertTrue(r['output_root_results']['unresolved_boxes'])

    def test_actual_krawczyk_fallback_is_recorded(self):
        r = self.run_case('def f(x):\n return x*x-2', {'x': 1.5}, {'x': (0, 2)})
        self.assertEqual(r['output_root_results']['status'], 'VERIFIED_ROOT')
        self.assertIn('KRAWCZYK', r['newton_framework']['operators_observed'])

    def test_separate_boundaries_are_not_forced_to_have_a_common_zero(self):
        r = self.run_case('def f(x):\n return 1/x+1/(x-1)', {'x': 2}, {'x': (-2, 3)})
        roots = r['boundary_coverage_results']['root_vectors']
        self.assertEqual({tuple(row['box']['x']) for row in roots}, {('0', '0'), ('1', '1')})
        self.assertTrue(all(not row['root_verified'] for row in roots))

    def test_deadline_between_equations_retains_unprocessed_boundary_domain(self):
        x = sp.Symbol('x', real=True)
        initial = box_intervals({'x': (-2, 3)})
        first = isolate_boundary_boxes(x, [x], initial)
        with patch('Apply_Interval_Newton_Method.joint_newton.boundary_equations', return_value=[x, x-1]), \
             patch('Apply_Interval_Newton_Method.joint_newton.isolate_boundary_boxes',
                   side_effect=[first, BudgetExceeded({'reason': 'Test phase deadline'})]):
            result = _root_vectors([{}], {}, initial, {'x': x}, tolerance=1e-8,
                max_iterations=5, max_subdivisions=8, max_seconds=10)
        self.assertTrue(result['incomplete'])
        pending = [row for row in result['root_vectors'] if row['equation'] == 'x - 1']
        self.assertEqual(pending[0]['box'], {'x': ['-2', '3']})
        self.assertEqual(pending[0]['status'], 'UNRESOLVED')
        self.assertTrue(any(row['box'] == {'x': ['0', '0']} for row in result['root_vectors']))

    def test_extraction_failure_retains_full_domain_in_union(self):
        x = sp.Symbol('x', real=True)
        with patch('Apply_Interval_Newton_Method.joint_newton.boundary_equations',
                   side_effect=ValueError('Unsupported boundary family')):
            result = _root_vectors([{}], {}, box_intervals({'x': (-2, 3)}), {'x': x},
                tolerance=1e-8, max_iterations=5, max_subdivisions=8, max_seconds=10)
        self.assertTrue(result['incomplete'])
        self.assertEqual(result['root_vectors'][0]['box'], {'x': ['-2', '3']})
        self.assertEqual(result['root_vectors'][0]['status'], 'UNRESOLVED')
        self.assertFalse(result['boundary_searches'][0]['search_complete'])


if __name__ == '__main__':
    unittest.main()
