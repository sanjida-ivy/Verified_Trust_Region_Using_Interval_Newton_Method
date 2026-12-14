"""User-specified formulas, real domains, and internal-view integration."""
import math
import unittest

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot, GraphConstructionError
from ExecutionTracing.program_overlay import build_program_overlay
from CriticalOperationDetection import identify_critical_operations
from PythonToComputationGraph.graph_renderer import nominal_critical_node_ids
from ExecutionTracing.runtime import Interval, VerificationFailure
from Find_Non_Differentiable_Points.interval_ad_rules import propagate


class OperationFormulaTests(unittest.TestCase):
    def test_remainder_formulas_and_nominal_results(self):
        for name in ('floor', 'ceil', 'trunc'):
            source = f'import math\ndef f(x):\n return math.{name}(x)\n'
            graph = build_program_graph(source, ['x'], 'f')
            labels = {n['label'] for n in graph['nodes']}
            self.assertIn('%', labels)
            self.assertNotIn('//', labels)
            self.assertIn('>=', labels)
            for value in (-16, -2.7, -0.2, 0, 0.2, 2.7, 16):
                with self.subTest(name=name, value=value):
                    executed = build_computation_graph(source, {'x': value}, 'f')
                    owner = next(n for n in executed['nodes'] if n.get('operation') == name)
                    self.assertEqual(owner['value'], getattr(math, name)(value))
                    self.assertIs(type(owner['value']), int)
                    overlay = build_program_overlay(graph, executed)
                    critical = nominal_critical_node_ids(identify_critical_operations(executed), overlay['runtime_to_program'])
                    dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay, critical_node_ids=critical)
                    self.assertNotIn(f'math.{name}', dot)
                    expected = value == int(value) and (name != 'trunc' or value != 0)
                    self.assertEqual('#FDBA74' in dot, expected)

    def test_domain_diagrams_and_values(self):
        for expression, values, expected_labels in (
            ('math.sqrt(x)', (0, 0.25, 16), ('<= 0', '** (1/2)', 'f(x) = 0')),
            ('math.log(x)', (0.25, 1, 16), ('<= 0', 'ln(x)')),
            ('math.log(x, 2)', (0.25, 1, 16), ('<= 0', '== 1', 'ln(x)', 'ln(2)', 'ln(x) / ln(b)')),
            ('math.asin(x)', (-1, 0, 1), ('< -1', '> 1', 'arcsin(x)')),
            ('math.acos(x)', (-1, 0, 1), ('< -1', '> 1', 'arccos(x)')),
        ):
            source = f'import math\ndef f(x):\n return {expression}\n'
            graph = build_program_graph(source, ['x'], 'f')
            for value in values:
                with self.subTest(expression=expression, value=value):
                    executed = build_computation_graph(source, {'x': value}, 'f')
                    overlay = build_program_overlay(graph, executed)
                    dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay)
                    for label in expected_labels:
                        self.assertIn(label, dot)
                    self.assertNotIn(expression, dot)

    def test_domain_errors(self):
        for expression, value in [('math.sqrt(x)', -1), ('math.log(x)', 0), ('math.log(x)', -1),
                                   ('math.log(x, 1)', 2), ('math.log(x, -2)', 2),
                                   ('math.asin(x)', 2), ('math.acos(x)', -2)]:
            with self.subTest(expression=expression):
                source = f'import math\ndef f(x):\n return {expression}\n'
                build_program_graph(source, ['x'], 'f')
                with self.assertRaises(GraphConstructionError):
                    build_computation_graph(source, {'x': value}, 'f')

    def test_trunc_alias_script_and_derivative_at_zero(self):
        source = 'from math import trunc as t\nx = -2.7\nresult = t(x)\n'
        graph = build_computation_graph(source, {}, None)
        self.assertEqual(next(n for n in graph['nodes'] if n.get('operation') == 'trunc')['value'], -2)
        value, derivative = propagate('trunc', [(Interval(-0.5, 0.5), Interval.point(1))], coordinate='x')
        self.assertEqual(value.bounds(), (0, 0))
        self.assertEqual(derivative.bounds(), (0, 0))
        with self.assertRaises(VerificationFailure):
            propagate('trunc', [(Interval(0.5, 1.5), Interval.point(1))], coordinate='x')

    def test_invalid_arities(self):
        for call in ('math.log(x, 2, 3)', 'math.sqrt()', 'math.asin(x, x)', 'math.trunc(x, x)'):
            source = f'import math\ndef f(x):\n return {call}\n'
            for build, inputs in ((build_program_graph, ['x']), (build_computation_graph, {'x': 2})):
                with self.subTest(call=call, build=build.__name__), self.assertRaises(GraphConstructionError):
                    build(source, inputs, 'f')


if __name__ == '__main__':
    unittest.main()
