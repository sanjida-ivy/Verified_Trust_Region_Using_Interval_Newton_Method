"""Expanded operations must remain connected inside larger expressions."""
import copy
import re
import unittest

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from ExecutionTracing.program_overlay import build_program_overlay


class ComposedInternalGraphTests(unittest.TestCase):
    def assert_all_edges_have_visible_nodes(self, dot):
        declared = set(re.findall(r'^(\w+) \[label=', dot, re.MULTILINE))
        edges = re.findall(r'^(\w+) -> (\w+) \[', dot, re.MULTILINE)
        self.assertTrue(edges)
        self.assertFalse({node for edge in edges for node in edge}-declared)

    def test_abs_division_sqrt_chain_uses_expanded_results(self):
        source = '''from math import sqrt
def f(x):
    a = x + 2
    abs_value = abs(a)
    r = 1 / abs_value
    y = r + sqrt(x)
    return y
'''
        graph = build_program_graph(source, ['x'], 'f')
        before = copy.deepcopy(graph)
        executed = build_computation_graph(source, {'x': 4}, 'f')
        overlay = build_program_overlay(graph, executed)
        for styled in (None, overlay):
            dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=styled)
            self.assertNotIn('abs(', dot)
            self.assertNotIn('sqrt(', dot)
            self.assertIn('abs_value = a', dot)
            self.assertIn('abs_value = -(a)', dot)
            self.assertIn('1 / abs_value', dot)
            self.assertIn('r + t1', dot)
            self.assertIn('t1 = (x) ** (1/2)', dot)
            self.assert_all_edges_have_visible_nodes(dot)
            nodes = {node['id']: node for node in graph['nodes']}
            argument = next(node['id'] for node in graph['nodes'] if node['label'] == 'a')
            owner = next(node for node in graph['nodes'] if node.get('operation') == 'abs')
            selector = owner['piecewise_result']
            negative = nodes[selector]['operands'][1]
            self.assertIn(f'{argument} -> {negative} [', dot)
            self.assertIn(f'{argument} -> {selector}_false [', dot)
            self.assertNotRegex(dot, rf'^{owner["id"]} \[label=')
        self.assertEqual(graph, before)
        self.assertIn('abs(a)', computation_graph_to_dot(graph, simplified=True))

    def test_nested_calls_do_not_leave_hidden_call_nodes_or_labels(self):
        for expression in ('sqrt(abs(x+2))', 'abs(sqrt(x))',
                           'abs(abs(x))', 'sqrt(sqrt(x))', 'sqrt(abs(x)) + abs(sqrt(x))'):
            with self.subTest(expression=expression):
                source = f'from math import sqrt\ndef f(x):\n return {expression}'
                graph = build_program_graph(source, ['x'], 'f')
                dot = computation_graph_to_dot(graph, simplified=False)
                self.assertNotIn('abs(', dot)
                self.assertNotIn('sqrt(', dot)
                self.assert_all_edges_have_visible_nodes(dot)

    def test_negative_abs_path_and_downstream_output_stay_highlighted(self):
        source = 'from math import sqrt\ndef f(x):\n a=x-2\n b=abs(a)\n return 1/b+sqrt(x)'
        graph = build_program_graph(source, ['x'], 'f')
        executed = build_computation_graph(source, {'x': 1}, 'f')
        overlay = build_program_overlay(graph, executed)
        owner = next(node for node in graph['nodes'] if node.get('operation') == 'abs')
        selector = next(node for node in graph['nodes'] if node['id'] == owner['piecewise_result'])
        negative = selector['operands'][1]
        self.assertIn(negative, overlay['nodes'])
        dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay)
        self.assertRegex(dot, rf'{negative} -> {selector["id"]} \[.*color="#15803D"')
        self.assert_all_edges_have_visible_nodes(dot)

    def test_standalone_abs_keeps_both_branches(self):
        graph = build_program_graph('def f(x):\n result=abs(x)\n return result', ['x'], 'f')
        dot = computation_graph_to_dot(graph, simplified=False)
        self.assertIn('f(x) = x', dot)
        self.assertIn('f(x) = -(x)', dot)
        self.assert_all_edges_have_visible_nodes(dot)
