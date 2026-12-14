"""Proof behavior for coupled systems and joint differentiability boxes."""
import json
import unittest
from fractions import Fraction

import sympy as sp

from PythonToComputationGraph import build_computation_graph
from Apply_Interval_Newton_Method import (
    vector_interval_newton, apply_vector_interval_newton, verify_vector_boxes,
)
from Apply_Interval_Newton_Method.verification import verify_execution, verify_execution_box
from ExecutionTracing.runtime import Interval


class VectorIntervalNewtonTests(unittest.TestCase):
    def setUp(self):
        self.x, self.y = sp.symbols('x y', real=True)

    def test_coupled_linear_system_requires_off_diagonal_pivoting(self):
        x, y = self.x, self.y
        result = vector_interval_newton([y-2, x+y-3], [x, y], {'x': (0, 2), 'y': (1, 3)})
        self.assertEqual(result['status'], 'VERIFIED_ROOT')
        self.assertEqual(result['box'], {'x': ['1', '1'], 'y': ['2', '2']})
        json.dumps(result)

    def test_coupled_nonlinear_unique_root(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x*x+y*y-1, x-y], [x, y],
                                        {'x': ('0.6', '0.8'), 'y': ('0.6', '0.8')})
        self.assertTrue(result['root_verified'])
        self.assertTrue(result['tolerance_reached'])
        for bounds in result['box'].values():
            lo, hi = map(Fraction, bounds)
            self.assertLessEqual(lo*lo, Fraction(1, 2))
            self.assertGreaterEqual(hi*hi, Fraction(1, 2))

    def test_empty_newton_intersection_excludes_root(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x+y-3, x-y], [x, y], {'x': (0, 1), 'y': (0, 1)})
        self.assertEqual(result['status'], 'NO_ROOT')
        self.assertFalse(result['root_verified'])

    def test_singular_system_is_unresolved_even_at_exact_root(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x+y, 2*x+2*y], [x, y], {'x': (-1, 1), 'y': (-1, 1)})
        self.assertEqual(result['status'], 'UNRESOLVED')
        self.assertFalse(result['unique'])

    def test_nonsmooth_and_domain_crossings_fail_closed(self):
        x, y = self.x, self.y
        for expression in [sp.Abs(x), sp.sqrt(x), 1/x, sp.Min(x, y)]:
            with self.subTest(expression=expression):
                result = vector_interval_newton([expression, y], [x, y],
                                                {'x': (-1, 1), 'y': (-1, 1)})
                self.assertEqual(result['status'], 'UNRESOLVED')
                self.assertFalse(result['root_verified'])

    def test_smooth_selector_branch_is_supported(self):
        x, y = self.x, self.y
        result = vector_interval_newton([sp.Abs(x)+y-3, sp.Min(x, y)-1], [x, y],
                                        {'x': ('0.9', '1.1'), 'y': ('1.9', '2.1')})
        self.assertTrue(result['root_verified'])

    def test_rectangular_and_unknown_variables_rejected(self):
        x, y = self.x, self.y
        with self.assertRaises(ValueError):
            vector_interval_newton([x+y], [x, y], {'x': (0, 1), 'y': (0, 1)})
        with self.assertRaises(ValueError):
            vector_interval_newton([x+y], [x], {'x': (0, 1)})

    def test_joint_unsafe_box_is_not_certified_by_safe_slices(self):
        graph = build_computation_graph('def f(x,y):\n return 1/(1-x-y)', {'x': 0, 'y': 0}, 'f')
        interval = Interval(0, Fraction(3, 5))
        verify_execution(graph, 'x', interval, graph['nominal_inputs'])
        verify_execution(graph, 'y', interval, graph['nominal_inputs'])
        with self.assertRaises(ValueError):
            verify_execution_box(graph, {'x': interval, 'y': interval})
        result = apply_vector_interval_newton(graph, {'x': (0, '0.6'), 'y': (0, '0.6')},
                                              max_subdivisions=0)
        self.assertEqual(result['certified_boxes'], [])
        self.assertEqual(len(result['unresolved_boxes']), 1)

    def test_multimetric_graph_joint_box_and_reverification(self):
        graph = build_computation_graph('def f(x,y):\n return x+y, x-y, x*y', {'x': 1, 'y': 2}, 'f')
        bounds = {'x': (0, 2), 'y': (1, 3)}
        result = apply_vector_interval_newton(graph, bounds)
        self.assertTrue(result['search_complete'])
        self.assertEqual(len(result['certified_boxes']), 1)
        self.assertEqual(verify_vector_boxes(graph, result)['boxes'][0]['status'], 'CERTIFIED')
        roots = apply_vector_interval_newton(graph, bounds, task='Coupled roots')
        self.assertEqual(roots['system_type'], 'overdetermined')
        self.assertFalse(roots['certified_boxes'])
        self.assertTrue(roots['search_complete'])

    def test_box_subdivision_retains_unresolved_boundary(self):
        graph = build_computation_graph('def f(x,y):\n return abs(x)+y', {'x': 1, 'y': 1}, 'f')
        result = apply_vector_interval_newton(graph, {'x': (-1, 1), 'y': (0, 1)}, max_subdivisions=5)
        self.assertGreater(len(result['certified_boxes']), 0)
        self.assertGreater(len(result['unresolved_boxes']), 0)
        self.assertFalse(result['search_complete'])

    def test_graph_derived_root_system_and_explicit_system(self):
        graph = build_computation_graph('def f(x,y):\n return x+y-3, x-y+1', {'x': 1, 'y': 2}, 'f')
        for equations in [None, ['x+y-3', 'x-y+1']]:
            result = apply_vector_interval_newton(graph, {'x': (0, 2), 'y': (1, 3)},
                                                  task='Coupled roots', equations=equations)
            self.assertTrue(result['search_complete'])
            self.assertEqual(len(result['certified_boxes']), 1)

    def test_timeout_preserves_initial_box(self):
        from unittest.mock import patch
        from ExecutionTracing.runtime import BudgetExceeded
        graph = build_computation_graph('def f(x,y):\n return x+y', {'x': 1, 'y': 2}, 'f')
        bounds = {'x': (0, 2), 'y': (1, 3)}
        with patch('Apply_Interval_Newton_Method.vector_workflow.checkpoint',
                   side_effect=BudgetExceeded({'reason': 'Test timeout'})):
            result = apply_vector_interval_newton(graph, bounds, hard_timeout=False)
        self.assertFalse(result['search_complete'])
        self.assertEqual(result['unresolved_boxes'][0]['box'], result['initial_box'])

    def test_small_width_never_certifies_singular_root(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x*x, y], [x, y],
                                        {'x': ('-1e-12', '1e-12'), 'y': ('-1e-12', '1e-12')})
        self.assertFalse(result['root_verified'])
        self.assertEqual(result['status'], 'UNRESOLVED')

    def test_graph_derived_root_does_not_ignore_branch_switch(self):
        source = 'def f(x,y):\n if x > 0:\n  return x-1, y\n return x+1, y'
        graph = build_computation_graph(source, {'x': 1, 'y': 0}, 'f')
        result = apply_vector_interval_newton(graph, {'x': (-2, 2), 'y': (-1, 1)},
                                              task='Coupled roots', max_subdivisions=0)
        self.assertEqual(result['certified_boxes'], [])
        self.assertFalse(result['search_complete'])

    def test_sidebar_has_one_joint_workflow_with_derivative_selector(self):
        from unittest.mock import MagicMock, patch
        from UI import LeftSidePanel
        ui = MagicMock()
        ui.number_input.side_effect = lambda label, **options: options['value']
        ui.text_input.side_effect = lambda label, **options: options['value']
        ui.segmented_control.return_value = 'Vector'
        ui.radio.return_value = 'Coupled roots'
        ui.text_area.return_value = 'x+y-3\nx-y+1'
        ui.selectbox.return_value = 'Forward Mode AD'
        ui.button.return_value = False
        with patch.object(LeftSidePanel, 'st', ui):
            request = LeftSidePanel.render_left_side_panel(
                'def f(x=1,y=2):\n return x+y, x-y', 'coupled.py')[0]
        self.assertNotIn('newton_method', request)
        self.assertNotIn('vector_equations', request)
        self.assertNotIn('vector_task', request)
        ui.segmented_control.assert_not_called()
        ui.radio.assert_not_called()
        ui.text_area.assert_not_called()
        self.assertEqual(request['differentiation_method'], 'Forward Mode AD')
        self.assertEqual(set(request['input_domains']), {'x', 'y'})

    def test_vector_result_display_keeps_unknown_boxes_visible(self):
        from unittest.mock import MagicMock, patch
        from UI import vector_results
        graph = build_computation_graph('def f(x,y):\n return abs(x)+y', {'x': 1, 'y': 1}, 'f')
        result = apply_vector_interval_newton(graph, {'x': (-1, 1), 'y': (0, 1)}, max_subdivisions=0)
        ui = MagicMock()
        with patch.object(vector_results, 'st', ui):
            vector_results.render_vector_results(result)
        ui.warning.assert_called_once()
        ui.success.assert_not_called()
        self.assertEqual(ui.dataframe.call_args.kwargs['alt'], 'Unresolved boxes')

    def test_ui_routes_apply_find_and_verify_to_joint_boxes(self):
        from tests.test_ui_integration import VerificationUITests
        case=VerificationUITests()
        case.setUp()
        try:
            app=case.app()
            result=case.finish(app)
            self.assertEqual(result['newton_results']['mode'],'vector_boundary_roots')
            self.assertEqual(result['safe_region_results']['mode'],'vector_interval_candidates')
            self.assertEqual(result['interval_verification']['mode'],'vector_box_verification')
        finally:
            case.doCleanups()


if __name__ == '__main__':
    unittest.main()
