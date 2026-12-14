"""Modulo recipe, display integration, and unchanged numerical verification."""
import unittest

from PythonToComputationGraph import (
    build_program_graph, build_computation_graph, computation_graph_to_dot,
    GraphConstructionError,
)
from PythonToComputationGraph.operations import OPERATIONS, mod
from ExecutionTracing.program_overlay import build_program_overlay
from CriticalOperationDetection import identify_critical_operations
from Verify import verify_candidate_intervals


SOURCE = 'def mod(a, b):\n return a % b'


class ModOperationTests(unittest.TestCase):
    def test_registered_as_operator_not_function(self):
        self.assertIs(OPERATIONS['%'], mod.OPERATION)
        self.assertNotIn('mod', OPERATIONS)
        from PythonToComputationGraph.graph_builder import _CALLS
        self.assertNotIn('%', _CALLS)

    def test_domain_and_formula_use_the_supplied_operand_expressions(self):
        nodes, paths = mod.internal_branches('x + 2', 'y - 1')
        labels = {key: label for key, label, _ in nodes}
        self.assertEqual(labels['domain'], '(y - 1) == 0')
        self.assertEqual(labels['quotient'], 'q = (x + 2) / (y - 1)')
        self.assertEqual(labels['integer'], 'k = floor(q)')
        self.assertEqual(labels['product'], 'p = (y - 1) * k')
        self.assertEqual(labels['positive'], 'f(x) = (x + 2) - p')
        self.assertIn('modulo by zero', labels['error'])
        self.assertIn(('domain', 'error', 'True', 'negative'), paths)

    def test_static_internal_view_and_nominal_values_for_both_signs(self):
        static = build_program_graph(SOURCE, ['a', 'b'], 'mod')
        snapshot = repr(static)
        for a, b in ((5, 2), (-5, 2), (5, -2), (-5, -2), (0, 2), (6, 2), (5.5, 2)):
            with self.subTest(a=a, b=b):
                executed = build_computation_graph(SOURCE, {'a': a, 'b': b}, 'mod')
                owner = next(node for node in executed['nodes'] if node.get('label') == '%')
                self.assertEqual(owner['value'], a % b)
                overlay = build_program_overlay(static, executed)
                dot = computation_graph_to_dot(static, simplified=False, execution_overlay=overlay)
                self.assertIn('(b) == 0', dot)
                self.assertIn('q = (a) / (b)', dot)
                self.assertIn('k = floor(q)', dot)
                self.assertIn('p = (b) * k', dot)
                self.assertIn('f(x) = (a) - p', dot)
                self.assertIn('_mod_domain', dot)
                self.assertNotIn('_%_', dot)
                self.assertIn('modulo by zero', dot)
        self.assertEqual(repr(static), snapshot)
        simplified = computation_graph_to_dot(static, simplified=True)
        self.assertNotIn('floor(', simplified)

    def test_zero_denominator_remains_a_domain_error(self):
        build_program_graph(SOURCE, ['a', 'b'], 'mod')
        with self.assertRaises((GraphConstructionError, ValueError, ArithmeticError)):
            build_computation_graph(SOURCE, {'a': 5, 'b': 0}, 'mod')

    def test_composed_expression_and_boundary_records(self):
        source = 'def f(a,b):\n c=(a+2) % b\n return c+1'
        static = build_program_graph(source, ['a', 'b'], 'f')
        dot = computation_graph_to_dot(static, simplified=False)
        self.assertIn('c = (', dot)
        self.assertIn('floor(', dot)
        executed = build_computation_graph(source, {'a': 3, 'b': 2}, 'f')
        records = identify_critical_operations(executed)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['operation'], '%')
        self.assertEqual(len(records[0]['boundaries']), 2)

    def test_interval_verification_remains_unchanged(self):
        graph = build_computation_graph(SOURCE, {'a': 5, 'b': 2}, 'mod')
        result = verify_candidate_intervals(graph, {'a': {'intervals': [
            {'lower': 4.5, 'upper': 5.5}]}}, max_subdivisions=0, seconds=5)
        row = result['inputs']['a']['intervals'][0]
        self.assertEqual((row['status'], row['nominal_path']), ('CERTIFIED', 'YES'))
