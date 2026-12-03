"""Floor expansion, graph replacement, and nominal criticality."""
import math
import unittest

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from PythonToComputationGraph.graph_renderer import expanded_ceil_view, nominal_critical_node_ids
from ExecutionTracing.program_overlay import build_program_overlay
from CriticalOperationDetection import identify_critical_operations, validate_detection_result


class FloorTests(unittest.TestCase):
    def test_four_cases_values_and_boundary_highlights(self):
        source = 'import math\ndef f(x):\n a = math.floor(x)\n return a + 2\n'
        graph = build_program_graph(source, ['x'], 'f')
        before = repr(graph)
        owner = next(n for n in graph['nodes'] if n.get('operation') == 'floor')
        self.assertEqual(sum(n.get('operation') == 'select' for n in graph['nodes']), 1)
        self.assertIn('math.floor', computation_graph_to_dot(graph))
        for value in (-2.7, -2, -0.2, 0, 0.2, 2, 2.7):
            with self.subTest(value=value):
                executed = build_computation_graph(source, {'x': value}, 'f')
                overlay = build_program_overlay(graph, executed)
                self.assertEqual(overlay['values'][owner['id']], math.floor(value))
                self.assertEqual(overlay['values'][owner['piecewise_result']], math.floor(value))
                records = identify_critical_operations(executed)
                validate_detection_result(records, executed)
                self.assertEqual(records[0]['nominal_differentiable'], value != int(value))
                critical = nominal_critical_node_ids(records, overlay['runtime_to_program'])
                internal = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay,
                                                     critical_node_ids=critical)
                self.assertNotIn('math.floor', internal)
                self.assertNotIn('math.ceil', internal)
                self.assertEqual('#FDBA74' in internal, value == int(value))
                view, _, highlights = expanded_ceil_view(graph, overlay, critical)
                marked = [n['label'] for n in view['nodes'] if n['id'] in highlights]
                self.assertCountEqual(marked, ['%', '%'] if value == int(value) else [])
                ids = {n['id'] for n in view['nodes']}
                self.assertTrue(all(e['source'] in ids and e['target'] in ids for e in view['edges']))
        self.assertEqual(repr(graph), before)

    def test_floor_and_ceil_together_in_loop(self):
        source = ('import math\ndef f(x):\n for i in range(3):\n'
                  '  a = math.floor(x+i) + math.ceil(x)\n return a\n')
        graph = build_program_graph(source, ['x'], 'f')
        executed = build_computation_graph(source, {'x': -0.2}, 'f')
        overlay = build_program_overlay(graph, executed)
        self.assertEqual(len(identify_critical_operations(executed)), 6)
        dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay)
        self.assertNotIn('math.floor', dot)
        self.assertNotIn('math.ceil', dot)


if __name__ == '__main__':
    unittest.main()
