"""Flat tuple returns remain ordered scalar graph outputs."""
import unittest

from PythonToComputationGraph import build_computation_graph, build_program_graph, computation_graph_to_dot
from PythonToComputationGraph.graph_builder import GraphConstructionError
from ExecutionTracing.program_overlay import build_program_overlay
from ExecutionTracing.runtime import Interval
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method import apply_interval_newton
from Apply_Interval_Newton_Method.verification import verify_execution


class MultipleOutputTests(unittest.TestCase):
    def build(self, source, x=2):
        return build_computation_graph(source, {'x': x}, 'f')

    def test_order_shared_values_and_overlay(self):
        source = 'def f(x):\n y = x*x\n return y, x, y, x+1'
        executed = self.build(source)
        static = build_program_graph(source, ['x'], 'f')
        nodes = {node['id']: node for node in executed['nodes']}
        outputs = [nodes[key] for key in executed['outputs']]
        self.assertEqual([node['value'] for node in outputs], [4, 2, 4, 3])
        self.assertEqual([node['label'] for node in outputs],
                         ['return[0]', 'return[1]', 'return[2]', 'return[3]'])
        overlay = build_program_overlay(static, executed)
        self.assertEqual([overlay['runtime_to_program'][key] for key in executed['outputs']], static['outputs'])
        self.assertTrue(set(static['outputs']).issubset(overlay['nodes']))
        self.assertTrue(computation_graph_to_dot(static, execution_overlay=overlay))
        verify_execution(executed, 'x', Interval(1, 3), {'x': 2})

    def test_branch_returns(self):
        source = 'def f(x):\n if x > 0:\n  return x, x*x\n return -x, x+1'
        static = build_program_graph(source, ['x'], 'f')
        for value, expected in [(2, [2, 4]), (-2, [2, -1])]:
            executed = self.build(source, value)
            nodes = {node['id']: node for node in executed['nodes']}
            self.assertEqual([nodes[key]['value'] for key in executed['outputs']], expected)
            overlay = build_program_overlay(static, executed)
            self.assertEqual(len({overlay['runtime_to_program'][key] for key in executed['outputs']}), 2)

    def test_later_output_critical_boundary_is_verified(self):
        executed = self.build('def f(x):\n return x*x, 1/x')
        records = identify_critical_operations(executed)
        self.assertTrue(records)
        roots = apply_interval_newton(records, executed, {'x': (-2, 2)}, roots_only=True)
        self.assertTrue(any(search['roots'] for search in roots['boundary_searches']))
        verify_execution(executed, 'x', Interval(1, 3), {'x': 2})
        with self.assertRaises((ValueError, ArithmeticError)):
            verify_execution(executed, 'x', Interval(-1, 1), {'x': 2})

    def test_scalar_and_one_element_tuple(self):
        for expression, label in [('x', 'return'), ('(x,)', 'return[0]')]:
            executed = self.build('def f(x):\n return ' + expression)
            self.assertEqual(len(executed['outputs']), 1)
            self.assertEqual(executed['nodes'][-1]['label'], label)

    def test_unsupported_containers_are_rejected(self):
        for expression in ['()', '(x, (x, x))', '(x, [x])', '(x, *x)', '[x, x]']:
            source = 'def f(x):\n return ' + expression
            with self.subTest(expression=expression):
                with self.assertRaises(GraphConstructionError):
                    self.build(source)
                with self.assertRaises(GraphConstructionError):
                    build_program_graph(source, ['x'], 'f')

    def test_conditional_sine_four_outputs(self):
        source = ('import math\ndef f(x):\n p = 0.5\n s = math.sin(x)\n c = s-p\n'
                  ' if c >= 0:\n  y = 1/c + min(3, 2*c)\n else:\n  y = abs(c)\n'
                  ' return y, c, s, c*c')
        executed = self.build(source)
        static = build_program_graph(source, ['x'], 'f')
        self.assertEqual(len(executed['outputs']), 4)
        overlay = build_program_overlay(static, executed)
        self.assertEqual(len({overlay['runtime_to_program'][key] for key in executed['outputs']}), 4)


if __name__ == '__main__':
    unittest.main()
