"""Potential criticality is independent of nominal differentiability."""
import ast
from pathlib import Path
import unittest
from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from PythonToComputationGraph.graph_renderer import potential_critical_node_ids, nominal_critical_node_ids
from CriticalOperationDetection import identify_critical_operations, validate_detection_result
from ExecutionTracing.program_overlay import build_program_overlay


class PotentialCriticalTests(unittest.TestCase):
    def test_abs_negative_two_highlights_both_views(self):
        for source, inputs, entry in [('def f(x):\n return abs(x)\n', {'x': -2}, 'f'),
                                      ('x = -2\nresult = abs(x)\n', {}, None)]:
            with self.subTest(entry=entry):
                static = build_program_graph(source, list(inputs), entry)
                executed = build_computation_graph(source, inputs, entry)
                records = identify_critical_operations(executed)
                validate_detection_result(records, executed)
                self.assertTrue(records[0]['nominal_differentiable'])
                self.assertFalse(records[0]['critical_at_nominal'])
                overlay = build_program_overlay(static, executed)
                ids = potential_critical_node_ids(records, overlay['runtime_to_program'])
                self.assertTrue(ids)
                self.assertFalse(nominal_critical_node_ids(records, overlay['runtime_to_program']))
                for simplified in (True, False):
                    dot = computation_graph_to_dot(static, simplified=simplified, execution_overlay=overlay,
                                                   critical_node_ids=ids)
                    self.assertIn('#FDBA74', dot)
                    if not simplified:
                        self.assertIn('(x) < 0', dot)
                        self.assertIn('argument = 0', dot)
                        self.assertNotIn('(x = -2)', dot)

    def test_other_smooth_nominal_operations_retain_potential_highlights(self):
        for expression in ('math.sqrt(x)', 'math.log(x)', 'math.asin(x/10)',
                           'math.floor(x)', 'math.ceil(x)', 'math.trunc(x)',
                           'min(x, 10)', 'max(x, 0)', 'relu(x)', '1/x'):
            with self.subTest(expression=expression):
                source = f'import math\ndef f(x):\n return {expression}\n'
                graph = build_computation_graph(source, {'x': 2.5}, 'f')
                records = identify_critical_operations(graph)
                self.assertTrue(potential_critical_node_ids(records))
                self.assertTrue(all(not r['critical_at_nominal'] for r in records))

    def test_ui_uses_potential_mapping_and_unfiltered_records(self):
        source = (Path(__file__).resolve().parents[1] / 'UI/UI_body.py').read_text(encoding='utf-8')
        ast.parse(source)
        self.assertIn('graph_renderer.potential_critical_node_ids(critical or [], mapping)', source)
        self.assertNotIn("for record in critical if record.get('critical_at_nominal'", source)


if __name__ == '__main__':
    unittest.main()
