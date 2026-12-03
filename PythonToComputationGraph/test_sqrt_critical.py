"""Square-root nominal criticality without dropping region boundaries."""
import unittest

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from PythonToComputationGraph.graph_renderer import nominal_critical_node_ids
from CriticalOperationDetection import identify_critical_operations, validate_detection_result
from ExecutionTracing.program_overlay import build_program_overlay


class SqrtCriticalTests(unittest.TestCase):
    def test_script_positive_argument_is_not_nominally_critical(self):
        source = 'import math\nx = 16\nresult = math.sqrt(x)\n'
        graph = build_program_graph(source, [], None)
        executed = build_computation_graph(source, {}, None)
        records = identify_critical_operations(executed)
        self.assertEqual(len(records), 1)
        self.assertTrue(records[0]['nominal_differentiable'])
        self.assertFalse(records[0]['critical_at_nominal'])
        validate_detection_result(records, executed)
        overlay = build_program_overlay(graph, executed)
        critical = nominal_critical_node_ids(records, overlay['runtime_to_program'])
        self.assertFalse(critical)
        for simplified in (True, False):
            dot = computation_graph_to_dot(graph, simplified=simplified,
                                           execution_overlay=overlay, critical_node_ids=critical)
            self.assertNotIn('#FDBA74', dot)

    def test_zero_remains_critical_in_both_views(self):
        source = 'import math\ndef f(x):\n return math.sqrt(x)\n'
        graph = build_program_graph(source, ['x'], 'f')
        for value in (0, 0.25, 16):
            with self.subTest(value=value):
                executed = build_computation_graph(source, {'x': value}, 'f')
                records = identify_critical_operations(executed)
                overlay = build_program_overlay(graph, executed)
                critical = nominal_critical_node_ids(records, overlay['runtime_to_program'])
                for simplified in (True, False):
                    dot = computation_graph_to_dot(graph, simplified=simplified,
                                                   execution_overlay=overlay, critical_node_ids=critical)
                    self.assertEqual('#FDBA74' in dot, value == 0)


if __name__ == '__main__':
    unittest.main()
