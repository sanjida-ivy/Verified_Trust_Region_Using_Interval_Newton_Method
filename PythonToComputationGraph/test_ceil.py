"""Ceil expansion and execution projection regressions."""
import math
import unittest

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from ExecutionTracing.program_overlay import build_program_overlay
from CriticalOperationDetection import identify_critical_operations, validate_detection_result
from PythonToComputationGraph.graph_renderer import expanded_ceil_view, nominal_critical_node_ids


class CeilTests(unittest.TestCase):
    def test_views_replace_call_and_preserve_downstream_edges(self):
        source = 'import math\ndef f(x):\n a = math.ceil(x)\n return a * 2\n'
        graph = build_program_graph(source, ['x'], 'f')
        before = repr(graph)
        owner = next(n for n in graph['nodes'] if n.get('operation') == 'ceil')
        result = owner['piecewise_result']
        view, _, _ = expanded_ceil_view(graph, None, [])
        self.assertNotIn(owner['id'], {n['id'] for n in view['nodes']})
        assignment = next(n for n in graph['nodes'] if n['kind'] == 'assignment')
        self.assertTrue(any(e['source'] == result and e['target'] == assignment['id']
                            for e in view['edges']))
        self.assertIn('math.ceil', computation_graph_to_dot(graph))
        self.assertNotIn('math.ceil', computation_graph_to_dot(graph, simplified=False))
        self.assertEqual(repr(graph), before)

    def test_nominal_criticality_and_internal_boundary_highlights(self):
        source = 'import math\ndef f(x):\n return math.ceil(x)\n'
        graph = build_program_graph(source, ['x'], 'f')
        for value in (-2, -1.25, 0, 0.25, 2):
            with self.subTest(value=value):
                executed = build_computation_graph(source, {'x': value}, 'f')
                records = identify_critical_operations(executed)
                self.assertEqual(len(records), 1)  # Keep region boundaries even off the boundary.
                validate_detection_result(records, executed)
                at_integer = value == int(value)
                self.assertEqual(records[0]['nominal_differentiable'], not at_integer)
                overlay = build_program_overlay(graph, executed)
                critical = nominal_critical_node_ids(records, overlay['runtime_to_program'])
                visual = computation_graph_to_dot(graph, critical_node_ids=critical, execution_overlay=overlay)
                internal = computation_graph_to_dot(graph, simplified=False, critical_node_ids=critical,
                                                     execution_overlay=overlay)
                self.assertEqual('#FDBA74' in visual, at_integer)
                self.assertEqual('#FDBA74' in internal, at_integer)
                self.assertNotIn('math.ceil', internal)
                view, _, highlights = expanded_ceil_view(graph, overlay, critical)
                marked = [n['label'] for n in view['nodes'] if n['id'] in highlights]
                self.assertCountEqual(marked, ['%', '%'] if at_integer else [])

    def test_nested_calls_and_loop_occurrences(self):
        source = 'import math\ndef f(x):\n for i in range(3):\n  a = math.ceil(x+i) + math.ceil(x)\n return a\n'
        graph = build_program_graph(source, ['x'], 'f')
        executed = build_computation_graph(source, {'x': 0.5}, 'f')
        records = identify_critical_operations(executed)
        overlay = build_program_overlay(graph, executed)
        self.assertEqual(len(records), 6)
        dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay)
        self.assertNotIn('math.ceil', dot)
        self.assertIn('3 evaluations', dot)

    def test_piecewise_structure_and_selected_values(self):
        source = 'import math\ndef f(x):\n a = math.ceil(x)\n return a\n'
        graph = build_program_graph(source, ['x'], 'f')
        labels = {node['label'] for node in graph['nodes']}
        self.assertTrue({'%', '>=', '+', 'piecewise selection'} <= labels)
        self.assertNotIn('floor', labels)
        dot = computation_graph_to_dot(graph, simplified=False)
        self.assertIn('label="True"', dot)
        self.assertIn('label="False"', dot)
        owner = next(n for n in graph['nodes'] if n.get('piecewise_result'))
        selector = next(n for n in graph['nodes'] if n['id'] == owner['piecewise_result'])
        self.assertEqual(sum(n['label'] == '>=' for n in graph['nodes']), 1)
        self.assertEqual(sum(n.get('operation') == 'select' for n in graph['nodes']), 1)
        for value in (-2.7, -2, -0.1, 0, 0.1, 2, 2.7):
            with self.subTest(value=value):
                executed = build_computation_graph(source, {'x': value}, 'f')
                overlay = build_program_overlay(graph, executed)
                self.assertEqual(overlay['values'][owner['id']], math.ceil(value))
                self.assertEqual(overlay['values'][selector['id']], math.ceil(value))
                selected = [edge[2] for edge in overlay['edges']
                            if edge[1] == selector['id'] and edge[2] in (2, 3)]
                self.assertEqual(selected, [2 if value >= 0 else 3])


if __name__ == '__main__':
    unittest.main()
