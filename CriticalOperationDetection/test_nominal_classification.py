"""Nominal classification must not discard symbolic region constraints."""
import unittest

from PythonToComputationGraph import build_computation_graph, build_program_graph, computation_graph_to_dot
from PythonToComputationGraph.graph_renderer import nominal_critical_node_ids
from ExecutionTracing.program_overlay import build_program_overlay
from CriticalOperationDetection import identify_critical_operations, validate_detection_result


class NominalClassificationTests(unittest.TestCase):
    def records(self, expression, x):
        source = f'import math\ndef f(x):\n return {expression}\n'
        graph = build_computation_graph(source, {'x': x}, 'f')
        records = identify_critical_operations(graph)
        validate_detection_result(records, graph)
        return source, graph, records

    def test_smooth_examples_are_not_highlighted(self):
        examples = [('abs(x)', 4), ('math.fabs(x)', -4), ('relu(x)', -4),
                    ('min(x, 10)', 4), ('max(x, 0)', 4), ('min(x, 0, 0)', 4),
                    ('max(x, 0, 0)', -4), ('min(x, x)', 4),
                    ('1/x', 4), ('x//2', 5), ('x%2', 5),
                    ('math.log(x)', 4), ('math.log10(x)', 4), ('math.log(x, 2)', 4),
                    ('math.asin(x)', 0.4), ('math.acos(x)', 0.4), ('math.tan(x)', 4),
                    ('x**0.5', 4), ('pow(x, 0.5)', 4), ('pow(x, 2.0)', -4),
                    ('x > 0', 4), ('x == x', 0)]
        for expression, x in examples:
            with self.subTest(expression=expression):
                source, executed, records = self.records(expression, x)
                if expression != 'pow(x, 2.0)':
                    self.assertTrue(records)
                self.assertTrue(all(r['nominal_differentiable'] for r in records))
                self.assertFalse(nominal_critical_node_ids(records))
                static = build_program_graph(source, ['x'], 'f')
                overlay = build_program_overlay(static, executed)
                critical = nominal_critical_node_ids(records, overlay['runtime_to_program'])
                for simplified in (True, False):
                    dot = computation_graph_to_dot(static, simplified=simplified,
                                                   execution_overlay=overlay, critical_node_ids=critical)
                    self.assertNotIn('#FDBA74', dot)

    def test_real_boundaries_remain_visible(self):
        for expression, x in [('abs(x)', 0), ('math.fabs(x)', 0), ('relu(x)', 0),
                              ('x//2', 4), ('x%2', 4), ('math.asin(x)', 1), ('math.acos(x)', -1)]:
            with self.subTest(expression=expression):
                _, _, records = self.records(expression, x)
                self.assertTrue(records[0]['critical_at_nominal'])
                self.assertFalse(records[0]['nominal_differentiable'])

    def test_active_tie_is_a_candidate_not_a_proven_output_kink(self):
        _, _, records = self.records('min(x, 0)', 0)
        self.assertTrue(records[0]['critical_at_nominal'])
        self.assertIsNone(records[0]['nominal_differentiable'])

    def test_branch_boundaries_and_identical_bodies(self):
        for expression, x, critical in [('x if x > 0 else x', 0, False),
                                        ('x if x > 0 else -x', 0, True),
                                        ('x if x > 0 else -x', 2, False)]:
            with self.subTest(expression=expression):
                _, _, records = self.records(expression, x)
                self.assertEqual(bool(nominal_critical_node_ids(records)), critical)
                if critical:
                    self.assertIsNone(records[0]['nominal_differentiable'])
        source = 'def f(x):\n if x:\n  return x\n else:\n  return x\n'
        records = identify_critical_operations(build_computation_graph(source, {'x': 0}, 'f'))
        self.assertFalse(nominal_critical_node_ids(records))


if __name__ == '__main__':
    unittest.main()
