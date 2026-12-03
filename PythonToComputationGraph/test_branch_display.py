import unittest

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from PythonToComputationGraph.graph_renderer import readable_branches
from ExecutionTracing.program_overlay import build_program_overlay


class BranchDisplayTests(unittest.TestCase):
    def test_one_marker_per_outcome_and_no_repeated_return_guards(self):
        source = 'def f(x):\n a = x + 2\n if a > 0:\n  return 1 / a\n else:\n  return a + 1\n'
        graph = build_program_graph(source, ['x'], 'f')
        before = repr(graph)
        visual, _ = readable_branches(graph)
        markers = [n for n in visual['nodes'] if n['kind'] == 'branch']
        self.assertEqual({n['label'] for n in markers}, {'True', 'False'})
        self.assertEqual(len(markers), 2)
        by_id = {n['id']: n for n in visual['nodes']}
        for edge in visual['edges']:
            if edge['kind'] == 'control' and by_id[edge['source']]['kind'] == 'branch':
                self.assertEqual(by_id[edge['target']]['kind'], 'operation')
        self.assertEqual(repr(graph), before)
        for value, chosen in ((0, 'True'), (-3, 'False')):
            overlay = build_program_overlay(graph, build_computation_graph(source, {'x': value}, 'f'))
            _, styled = readable_branches(graph, overlay)
            self.assertEqual([n['label'] for n in markers if n['id'] in styled['nodes']], [chosen])
        for simplified in (True, False):
            dot = computation_graph_to_dot(graph, simplified=simplified)
            self.assertEqual(dot.count('label="True"'), 1)
            self.assertEqual(dot.count('label="False"'), 1)

    def test_nested_branches_and_independent_computations_are_retained(self):
        source = '''def f(x):
    if x > 0:
        a = x + 1
        b = x * 2
        if a > 2:
            return a + b
        return b
    return 0
'''
        graph = build_program_graph(source, ['x'], 'f')
        visual, _ = readable_branches(graph)
        operations = {n['id'] for n in graph['nodes'] if n['kind'] == 'operation'}
        self.assertTrue(operations <= {n['id'] for n in visual['nodes']})
        first = next(n['id'] for n in graph['nodes'] if n.get('expression') == 'x > 0')
        marker = 'branch_' + first + '_true'
        roots = {e['target'] for e in visual['edges'] if e['source'] == marker}
        self.assertTrue({n['id'] for n in graph['nodes'] if n.get('expression') in ('x + 1', 'x * 2')} <= roots)


if __name__ == '__main__':
    unittest.main()
