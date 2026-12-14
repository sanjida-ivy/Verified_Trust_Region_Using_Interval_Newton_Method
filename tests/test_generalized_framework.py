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

    def test_smooth_outputs_are_not_searched(self):
        r = self.run_case('def f(x):\n return x, x-1', {'x': 0}, {'x': (-2, 2)})
        self.assertNotIn('output_root_results', r)
        self.assertEqual(r['newton_results']['R'], [])

    def test_conditional_sine_searches_only_switching_boundary(self):
        r = self.run_case('import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n  return c\n return c+1',
            {'x': 2.0, 'p': 0.5}, {'x': (1.9, 2.1), 'p': (0, 2)})
        self.assertNotIn('output_root_results', r)
        equations = set(r['newton_results']['equations'])
        self.assertEqual(len(equations), 1)
        self.assertTrue(all('sin(x)' in equation for equation in equations))

    def test_full_budget_is_forwarded_to_simultaneous_search(self):
        with patch('Apply_Interval_Newton_Method.generalized_framework.apply_recorded_system',
                   return_value={'status':'COMPLETE','R':[],'U':[]}) as search:
            apply_generalized_interval_newton([], {'nominal_inputs':{}}, {}, max_seconds=20)
        self.assertEqual(search.call_args.kwargs['max_seconds'], 20)

    def test_disjoint_boundaries_have_no_simultaneous_common_root(self):
        r = self.run_case('def f(x):\n return 1/x+1/(x-1)', {'x': 2}, {'x': (-2, 3)})
        self.assertEqual(r['newton_results']['status'], 'COMPLETE')
        self.assertEqual(r['newton_results']['R'], [])
        self.assertEqual(r['newton_results']['U'], [])
        self.assertIsNone(r['boundary_coverage_results']['final_boundary_matrix'])
        self.assertEqual(r['boundary_coverage_results']['boundary_semantics'], 'simultaneous_common_zeros')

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
