import unittest
from unittest.mock import patch, MagicMock
import sympy as sp

from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from CriticalOperationDetection import identify_critical_operations
from PythonToComputationGraph import build_computation_graph


class CoupledBoundaryTests(unittest.TestCase):
    def solve(self, equations):
        graph = {'nominal_inputs': {'x': 0, 'p': 0}}
        with patch('Apply_Interval_Newton_Method.coupled_boundaries.boundary_equations', return_value=equations):
            return apply_coupled_boundary_newton([], graph, {'x': (-3, 3), 'p': (-3, 3)}, max_subdivisions=2, hard_timeout=False)

    def test_square_system_has_common_root(self):
        x, p = sp.symbols('x p', real=True)
        result = self.solve([x+p-3, x-p+1])
        self.assertEqual(result['status'], 'VERIFIED_ROOT')
        self.assertTrue(result['certified_boxes'])
        self.assertTrue(all(item['root_verified'] for item in result['certified_boxes']))
        self.assertEqual(len(result['newton_checks'][0]['history'][0]['jacobian']), 2)

    def test_inconsistent_sine_boundaries_have_no_common_root(self):
        x, p = sp.symbols('x p', real=True)
        result = self.solve([sp.sin(x)-p, sp.sin(x)-p, 2*p-2*sp.sin(x)+3])
        self.assertEqual(result['status'], 'NO_ROOT')
        self.assertEqual(len(result['equations']), 2)
        self.assertFalse(result['certified_boxes'])

    def test_user_single_boundary_is_nonsquare(self):
        source = ('import math\ndef f(x,p):\n c=math.sin(x)-p\n'
                  ' if c>=0:\n  y=c\n else:\n  y=c*1\n return y')
        graph = build_computation_graph(source, {'x': 2, 'p': .5}, 'f')
        result = apply_coupled_boundary_newton(identify_critical_operations(graph), graph,
                                              {'x': (-10, 10), 'p': (-10, 10)})
        self.assertEqual(result['status'], 'VERIFIED_PATCH')
        self.assertTrue(result['certified_boxes'])
        self.assertEqual(result['jacobian_shape'], [1, 2])

    def test_singular_consistent_system_is_unresolved(self):
        x, p = sp.symbols('x p', real=True)
        result = self.solve([x+p, 2*x+2*p])
        self.assertEqual(result['status'], 'UNRESOLVED')
        self.assertFalse(result['certified_boxes'])
        self.assertTrue(result['unresolved_boxes'])

    def test_joint_result_renders_without_boundary_surface_claims(self):
        from UI import vector_results
        x, p = sp.symbols('x p', real=True)
        result = self.solve([sp.sin(x)-p])
        ui = MagicMock()
        with patch.object(vector_results, 'st', ui):
            vector_results.render_vector_results(result)
        ui.warning.assert_not_called()
        ui.success.assert_called_once()


if __name__ == '__main__':
    unittest.main()
