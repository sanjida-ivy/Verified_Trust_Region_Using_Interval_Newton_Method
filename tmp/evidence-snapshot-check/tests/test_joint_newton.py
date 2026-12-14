"""The existing Newton action returns joint boxes and interval matrices."""
from fractions import Fraction
from unittest import TestCase
from unittest.mock import patch, MagicMock

import sympy as sp

from Apply_Interval_Newton_Method.joint_newton import boundary_newton_box, apply_joint_interval_newton
from CriticalOperationDetection import identify_critical_operations
from PythonToComputationGraph import build_computation_graph
from ExecutionTracing.runtime import BudgetExceeded


class JointNewtonTests(TestCase):
    def test_multiple_boundary_roots_are_found_by_split_and_retry(self):
        graph, records = self.graph('def f(x0,x1):\n return x0/(x1*x1-1)', {'x0': 2, 'x1': 2})
        result = apply_joint_interval_newton(records, graph,
            {'x0': (-10, 10), 'x1': (-10, 10)}, roots_only=True, max_subdivisions=32)
        self.assertFalse(result['incomplete'])
        self.assertGreater(result['subdivisions'], 0)
        self.assertGreater(len(result['newton_checks']), 1)
        self.assertTrue(any(check['disposition'] == 'SUBDIVIDED' for check in result['newton_checks']))
        self.assertEqual([root['box'] for root in result['root_vectors']],
                         [{'x0': ['-10', '10'], 'x1': ['-1', '-1']},
                          {'x0': ['-10', '10'], 'x1': ['1', '1']}])
        self.assertTrue(all(check['initial_box']['x0'] == ['-10', '10'] for check in result['newton_checks']))

    def test_root_subdivision_limit_retains_unknowns(self):
        graph, records = self.graph('def f(x0,x1):\n return x0/(x1*x1-1)', {'x0': 2, 'x1': 2})
        result = apply_joint_interval_newton(records, graph,
            {'x0': (-10, 10), 'x1': (-10, 10)}, roots_only=True, max_subdivisions=0)
        self.assertTrue(result['incomplete'])
        self.assertEqual(result['subdivisions'], 0)
        self.assertEqual(result['root_vectors'][0]['status'], 'UNRESOLVED')
        self.assertEqual(result['root_vectors'][0]['box'], result['initial_box'])

    def test_root_timeout_keeps_the_unfinished_box(self):
        from Apply_Interval_Newton_Method.joint_newton import isolate_boundary_boxes
        x0, x1 = sp.symbols('x0 x1', real=True)
        with patch('Apply_Interval_Newton_Method.joint_newton.checkpoint',
                   side_effect=BudgetExceeded({'reason': 'Test timeout'})):
            result = isolate_boundary_boxes(x1*x1-1, [x0, x1], {'x0': (-10, 10), 'x1': (-10, 10)})
        self.assertFalse(result['search_complete'])
        self.assertEqual(result['unresolved_boxes'][0]['box'], {'x0': ['-10', '10'], 'x1': ['-10', '10']})

    def test_sine_root_vectors_skip_region_search_and_retain_coupling(self):
        source = ('import math\ndef f(x,p):\n c=math.sin(x)-p\n'
                  ' if c>=0:\n  y=1/c+min(3,2*c)\n else:\n  y=abs(c)\n return y')
        graph, records = self.graph(source, {'x': 2, 'p': 0.5})
        with patch('Apply_Interval_Newton_Method.joint_newton.verify_execution_box',
                   side_effect=AssertionError('The roots button must not run a differentiability search.')):
            result = apply_joint_interval_newton(records, graph,
                {'x': (-100, 100), 'p': (-100, 100)}, roots_only=True)
        self.assertEqual(result['mode'], 'vector_boundary_roots')
        self.assertEqual(len(result['root_vectors']), 2)
        self.assertEqual(result['root_vectors'][0]['vector'], [['-100', '100'], ['-1', '1']])
        self.assertFalse(result['incomplete'])
        from UI import vector_results
        ui = MagicMock()
        with patch.object(vector_results, 'st', ui):
            vector_results.render_vector_results(result)
        self.assertEqual(ui.latex.call_count, 2)
        ui.dataframe.assert_not_called()
        ui.json.assert_not_called()
        ui.warning.assert_not_called()

    def graph(self, source, nominal):
        graph = build_computation_graph(source, nominal, 'f')
        return graph, identify_critical_operations(graph)

    def test_newton_residual_retains_other_inputs_full_ranges(self):
        x, y = sp.symbols('x y', real=True)
        result = boundary_newton_box(x+y-3, [x, y], {'x': (0, 4), 'y': (0, 1)})
        self.assertEqual(result['box'], {'x': ['2', '3'], 'y': ['0', '1']})
        # Both endpoints of the coupled surface survive; fixing y to its
        # midpoint would instead incorrectly collapse x to 2.5.
        self.assertFalse(result['root_verified'])
        self.assertEqual(result['gradient'], [['1', '1'], ['1', '1']])

    def test_nonlinear_boundary_enclosure_preserves_known_surface_points(self):
        x, y = sp.symbols('x y', real=True)
        result = boundary_newton_box(x*x+y-4, [x, y], {'x': (1, 2), 'y': (0, 3)})
        for point in [(1, 3), (2, 0), (Fraction(3, 2), Fraction(7, 4))]:
            for name, value in zip(['x', 'y'], point):
                lo, hi = map(Fraction, result['box'][name])
                self.assertLessEqual(lo, value)
                self.assertGreaterEqual(hi, value)

    def test_different_boundaries_are_not_solved_as_their_intersection(self):
        graph, records = self.graph('def f(x,y):\n return 1/(x-1)+1/(y-2)', {'x': 0, 'y': 0})
        result = apply_joint_interval_newton(records, graph, {'x': (0, 3), 'y': (0, 3)},
                                             max_subdivisions=0)
        self.assertEqual(result['jacobian_shape'], [2, 2])
        self.assertEqual(result['jacobian_matrix'], [[['1', '1'], ['0', '0']],
                                                    [['0', '0'], ['1', '1']]])
        self.assertEqual(result['newton_checks'][0]['box'], {'x': ['1', '1'], 'y': ['0', '3']})
        self.assertEqual(result['newton_checks'][1]['box'], {'x': ['0', '3'], 'y': ['2', '2']})

    def test_safe_coordinate_slices_do_not_certify_an_unsafe_joint_box(self):
        graph, records = self.graph('def f(x,y):\n return 1/(1-x-y)', {'x': 0, 'y': 0})
        result = apply_joint_interval_newton(records, graph, {'x': (0, '0.6'), 'y': (0, '0.6')},
                                             max_subdivisions=0)
        self.assertEqual(result['interval_box_status'], 'UNRESOLVED')
        self.assertFalse(result['certified_boxes'])
        self.assertEqual(len(result['interval_box_matrix']), 2)

    def test_any_number_of_metrics_returns_n_dimensional_box(self):
        graph, records = self.graph('def f(x,y):\n return x+y, x-y, x*y', {'x': 1, 'y': 2})
        result = apply_joint_interval_newton(records, graph, {'x': ('0.9', '1.1'), 'y': ('1.9', '2.1')})
        self.assertEqual(result['dimension'], 2)
        self.assertEqual(result['interval_box_status'], 'CERTIFIED')
        self.assertEqual(result['interval_box_matrix'], [['9/10', '11/10'], ['19/10', '21/10']])
        self.assertEqual(result['jacobian_shape'], [0, 2])

    def test_nominal_neighborhood_is_explored_first(self):
        graph, records = self.graph('def f(x,y):\n return abs(x)+y', {'x': 1, 'y': 1})
        result = apply_joint_interval_newton(records, graph, {'x': (-2, 2), 'y': (0, 2)},
                                             max_subdivisions=2)
        self.assertEqual(result['interval_box_status'], 'CERTIFIED')
        self.assertTrue(result['unresolved_boxes'])
        self.assertFalse(result['search_complete'])
        self.assertLessEqual(Fraction(result['interval_box']['x'][0]), 1)
        self.assertGreaterEqual(Fraction(result['interval_box']['x'][1]), 1)

    def test_timeout_preserves_complete_domain_and_matrix_shape(self):
        graph, records = self.graph('def f(x,y):\n return 1/(x-y)', {'x': 1, 'y': 2})
        with patch('Apply_Interval_Newton_Method.joint_newton.checkpoint',
                   side_effect=BudgetExceeded({'reason': 'Test timeout'})):
            result = apply_joint_interval_newton(records, graph, {'x': (0, 3), 'y': (0, 3)}, hard_timeout=False)
        self.assertFalse(result['search_complete'])
        self.assertEqual(result['unresolved_boxes'][0]['box'], result['initial_box'])
        self.assertEqual(len(result['jacobian_matrix']), result['jacobian_shape'][0])

    def test_result_view_displays_box_vector_and_interval_jacobian(self):
        from UI import vector_results
        graph, records = self.graph('def f(x,y):\n return 1/(x-y)', {'x': 1, 'y': 2})
        result = apply_joint_interval_newton(records, graph, {'x': ('0.9', '1.1'), 'y': ('1.9', '2.1')})
        ui = MagicMock()
        with patch.object(vector_results, 'st', ui):
            vector_results.render_vector_results(result)
        ui.latex.assert_called_once()
        self.assertIn('bmatrix', ui.latex.call_args.args[0])
        descriptions = [call.kwargs['alt'] for call in ui.dataframe.call_args_list]
        self.assertIn('N-dimensional interval box in input order', descriptions)
        self.assertIn('Interval Jacobian over the complete input domain', descriptions)
