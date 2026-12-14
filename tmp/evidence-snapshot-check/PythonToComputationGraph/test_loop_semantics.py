"""Regression checks for static loop exits and loop-carried data."""
import unittest

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from ExecutionTracing.program_overlay import build_program_overlay


EXAMPLE = '''def f(x):
    a = x + 2
    for i in range(3):
        if i == 1:
            continue
        if a > 5:
            break
        a = a + 1 if a > 0 else a - 1
    return 1 / a
'''


class LoopSemanticsTests(unittest.TestCase):
    def test_break_continue_backedge_and_post_loop_guard(self):
        graph = build_program_graph(EXAMPLE, ['x'], 'f')
        nodes, edges = graph['nodes'], graph['edges']
        role = {n['flow_role']: n['id'] for n in nodes if 'flow_role' in n}
        marker = next(n['id'] for n in nodes if n['label'] == 'break')
        self.assertTrue(any(e['source'] == marker and e['target'] == role['loop_exit']
                            and e.get('branch') == 'break' for e in edges))
        guard = next(n['id'] for n in nodes if n['kind'] == 'iteration')
        self.assertTrue(any(e['source'] == role['loop_latch'] and e['target'] == guard
                            and e.get('branch') == 'next' for e in edges))
        division = next(n['id'] for n in nodes if n['label'] == '/')
        self.assertEqual({e['source'] for e in edges if e['target'] == division and e['kind'] == 'control'},
                         {role['loop_exit']})
        self.assertFalse(any(n['kind'] == 'unresolved' and n['label'].startswith('i ') for n in nodes))
        phi = next(n['id'] for n in nodes if n['label'] == 'a (loop)')
        incoming = [e for e in edges if e['kind'] == 'data' and e['target'] == phi]
        self.assertEqual({e['incoming'] for e in incoming}, {'entry', 'backedge', 'continue'})
        self.assertTrue(any(e['source'] == phi and e['incoming'] == 'continue' for e in incoming))
        for value, expected in [(0, 0.25), (4, 1/6), (3, 1/6), (-4, -0.25)]:
            executed = build_computation_graph(EXAMPLE, {'x': value}, 'f')
            output = next(n for n in executed['nodes'] if n['id'] == executed['outputs'][0])
            self.assertAlmostEqual(output['value'], expected)
            overlay = build_program_overlay(graph, executed)
            self.assertIn(division, overlay['nodes'])
            self.assertIn(role['loop_exit'], overlay['nodes'])
            if value in (3, 4):
                self.assertNotIn(role['loop_exhausted'], overlay['nodes'])
            else:
                self.assertIn(role['loop_exhausted'], overlay['nodes'])
        self.assertIn('loop exit', computation_graph_to_dot(graph))

    def test_loop_else_and_break_values_merge_at_exit(self):
        source = '''def f(x):
    a = x
    for i in range(2):
        if a > 0:
            break
        a += 1
    else:
        a = 10
    return a
'''
        graph = build_program_graph(source, ['x'], 'f')
        merge = next(n for n in graph['nodes'] if n.get('merge_role') == 'loop_exit' and n['label'] == 'a')
        self.assertEqual(len(merge['incoming_paths']), 2)
        for value, expected in [(2, 2), (-2, 10)]:
            executed = build_computation_graph(source, {'x': value}, 'f')
            self.assertEqual(executed['nodes'][-1]['value'], expected)
            build_program_overlay(graph, executed)

    def test_empty_range_preserves_existing_index_or_unbound_state(self):
        source = 'def f(x):\n i = x\n for i in range(0):\n  x += 1\n return i\n'
        graph = build_program_graph(source, ['x'], 'f')
        index = next(n for n in graph['nodes'] if n.get('merge_role') == 'loop_index_exit')
        inputs = [e for e in graph['edges'] if e['target'] == index['id'] and e['kind'] == 'data']
        self.assertEqual({e['incoming'] for e in inputs}, {'zero_iterations', 'iterated'})
        self.assertEqual(build_computation_graph(source, {'x': 7}, 'f')['nodes'][-1]['value'], 7)
        graph = build_program_graph('def f(x):\n for i in range(x):\n  pass\n return i\n', ['x'], 'f')
        self.assertTrue(any('unbound if zero iterations' in n['label'] for n in graph['nodes']))

    def test_reassigned_index_and_while_exit(self):
        source = 'def f(x):\n for i in range(2):\n  i = x\n return i\n'
        graph = build_program_graph(source, ['x'], 'f')
        assignment = next(n['id'] for n in graph['nodes'] if n['kind'] == 'assignment' and n['line'] == 3)
        output = graph['outputs'][0]
        self.assertTrue(any(e['source'] == assignment and e['target'] == output and e['kind'] == 'data'
                            for e in graph['edges']))
        source = 'def f(x):\n while x < 3:\n  x += 1\n return x\n'
        graph = build_program_graph(source, ['x'], 'f')
        for value in (0, 4):
            executed = build_computation_graph(source, {'x': value}, 'f')
            overlay = build_program_overlay(graph, executed)
            exit_node = next(n['id'] for n in graph['nodes'] if n.get('flow_role') == 'loop_exit')
            self.assertIn(exit_node, overlay['nodes'])
            self.assertEqual(executed['nodes'][-1]['value'], max(value, 3))


if __name__ == '__main__':
    unittest.main()
