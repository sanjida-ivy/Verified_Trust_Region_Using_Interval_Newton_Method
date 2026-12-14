import unittest

from ExecutionTracing.nominal_executor import execute_with_nominal_inputs
from ExecutionTracing.program_overlay import build_program_overlay
from PythonToComputationGraph import build_program_graph
from UI.loop_graph import find_loops, iteration_records, iteration_overlay, loop_graph_to_dot, readable_loop_graph
from PythonToComputationGraph.graph_renderer import program_graph_to_dot


class LoopPresentationTests(unittest.TestCase):
    def test_parameter_comparisons_are_decision_diamonds(self):
        source = 'def f(x, b):\n a = x + 2\n while a < b:\n  a = a + 1\n  if a == b:\n   break\n return 1 / a\n'
        graph = build_program_graph(source, ['x', 'b'], 'f')
        dot = loop_graph_to_dot(graph, [3])
        for expression in ('a < b', 'a == b'):
            decision = next(n for n in graph['nodes'] if n['kind'] == 'comparison' and n['expression'] == expression)
            line = next(line for line in dot.splitlines() if line.startswith(decision['id'] + ' ['))
            self.assertIn('shape=diamond', line)
        readable = readable_loop_graph(graph)
        by_expression = {n.get('expression'): n['id'] for n in graph['nodes'] if n['kind'] == 'comparison'}
        condition = by_expression['a < b']
        check = by_expression['a == b']
        phi = next(n['id'] for n in graph['nodes'] if n.get('merge_role') == 'loop_phi')
        final = next(n['id'] for n in readable['nodes'] if n.get('merge_role') == 'loop_exit')
        update = next(n['id'] for n in graph['nodes'] if n['kind'] == 'assignment' and n['line'] == 4)
        edges = readable['edges']
        self.assertTrue(any(e['source'] == check and e['target'] == phi and e.get('branch') == 'False: repeat' for e in edges))
        self.assertFalse(any(e['source'] == check and e['target'] == condition and e.get('branch') == 'False: repeat' for e in edges))
        self.assertTrue(any(e['source'] == phi and e['target'] == condition and e['kind'] == 'data' for e in edges))
        self.assertTrue(any(e['source'] == condition and e['target'] == final and e.get('branch') == 'False' for e in edges))
        self.assertTrue(any(e['source'] == check and e['target'] == final and e.get('branch') == 'True: break' for e in edges))
        self.assertTrue(any(e['source'] == update and e['target'] == phi and e['kind'] == 'data' and 'false' in e['display_label'] for e in edges))
        for value, path in ((phi, 'normal exit'), (update, 'break')):
            self.assertTrue(any(e['source'] == value and e['target'] == final and e.get('display_label') == path for e in edges))
        for bound, expected_source, excluded_source in ((3.5, phi, update), (4, update, phi), (1, phi, update)):
            executed = execute_with_nominal_inputs(source, {'x': 0, 'b': bound}, 'f')
            overlay = build_program_overlay(graph, executed)
            selected = [edge for edge in overlay['edges'] if edge[1] == final]
            self.assertTrue(any(edge[0] == expected_source for edge in selected))
            self.assertFalse(any(edge[0] == excluded_source for edge in selected))

    def test_while_break_readable_layout(self):
        source = 'def f(x):\n a = x + 2\n while a < 4:\n  a = a + 1\n  if a == 4:\n   break\n return 1 / a\n'
        graph = build_program_graph(source, ['x'], 'f')
        before = repr(graph)
        readable = readable_loop_graph(graph)
        self.assertEqual(repr(graph), before)
        self.assertFalse(any(n.get('flow_role') for n in readable['nodes']))
        dot = loop_graph_to_dot(graph, [3])
        for label in ('a (loop merge)', 'a (final)', 'a < 4', 'a == 4', 'True: break', 'False', 'a + 1', 'return 1 / a'):
            self.assertIn(label, dot)
        self.assertNotIn('loop exhausted', dot)
        # All actual computations survive the projection.
        operations = {n['id'] for n in graph['nodes'] if n['kind'] == 'operation'}
        self.assertTrue(operations <= {n['id'] for n in readable['nodes']})

    def test_loop_provenance_is_not_rendered_as_a_multiline_node(self):
        source = 'def f(x):\n for i in range(3):\n  x = x + 1 if x > 0 else x - 1\n return x\n'
        graph = build_program_graph(source, ['x'], 'f')
        # Keep the full source metadata for correspondence, shorten only labels.
        index_assignment = next(n for n in graph['nodes'] if n['kind'] == 'assignment' and n['label'] == 'i')
        self.assertIn('\n', index_assignment['expression'])
        for dot in (program_graph_to_dot(graph), loop_graph_to_dot(graph, [2])):
            self.assertIn('next index', dot)
            self.assertIn('Select value', dot)
            self.assertNotIn('range(3):\\n', dot)

    def test_nested_iterations_are_separate_and_include_control_transfers(self):
        source = '''def f(x):
    a = x
    for i in range(2):
        for j in range(3):
            if j == 0:
                continue
            a += 1
            if j == 2:
                break
    return a
'''
        graph = build_program_graph(source, ['x'], 'f')
        executed = execute_with_nominal_inputs(source, {'x': 1}, 'f')
        records = iteration_records(executed['execution_trace'])
        outer = [r for r in records if r['line'] == 3]
        inner = [r for r in records if r['line'] == 4]
        self.assertEqual(len(outer), 2)
        self.assertEqual(len(inner), 6)
        self.assertEqual(len({r['invocation'] for r in inner}), 2)
        self.assertTrue(any(e['event'] == 'continue' for e in inner[0]['events']))
        self.assertTrue(any(e['event'] == 'break' for e in inner[2]['events']))
        overlay = build_program_overlay(graph, executed)
        selected = iteration_overlay(overlay, outer[0], graph)
        assignment = next(n['id'] for n in graph['nodes'] if n['line'] == 7 and n['kind'] == 'assignment')
        self.assertEqual(selected['values'][assignment], 3)
        collapsed = loop_graph_to_dot(graph, [], overlay)
        self.assertIn('Loop body (collapsed)', collapsed)
        self.assertNotIn('loop_4 [', collapsed)
        expanded = loop_graph_to_dot(graph, [3, 4], selected)
        self.assertIn('updated value', expanded)
        self.assertIn('continue', expanded)
        self.assertIn('break', expanded)
        self.assertEqual(len(find_loops(graph)), 2)

    def test_zero_iterations_and_while_values(self):
        source = '''def f(x):
    while x < 3:
        x += 1
    return x
'''
        graph = build_program_graph(source, ['x'], 'f')
        empty = execute_with_nominal_inputs(source, {'x': 4}, 'f')
        self.assertEqual(iteration_records(empty['execution_trace']), [])
        executed = execute_with_nominal_inputs(source, {'x': 1}, 'f')
        records = iteration_records(executed['execution_trace'])
        self.assertEqual([r['iteration'] for r in records], [1, 2])
        self.assertEqual([r['events'][-1]['value'] for r in records], [2, 3])
        self.assertIn('false', loop_graph_to_dot(graph, [2]).lower())


if __name__ == '__main__':
    unittest.main()
