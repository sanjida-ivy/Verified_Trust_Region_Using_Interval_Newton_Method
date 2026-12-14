"""Static structure, runtime projection, and explicit UI execution regressions."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch
from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from ExecutionTracing.program_overlay import build_program_overlay


class ProgramGraphTests(unittest.TestCase):
    def test_absolute_value_example_builds_both_paths_before_execution(self):
        source = ('def absolute_value(x):\n    result = abs(x)\n    return result\n\n'
                  'x = -2.0\nresult = absolute_value(x)')
        graph = build_program_graph(source, ['x'], 'absolute_value')
        selector = next(n for n in graph['nodes'] if n.get('operation') == 'select')
        negation = next(n for n in graph['nodes'] if n['label'] == '-')
        full = computation_graph_to_dot(graph, simplified=False)
        self.assertIn('label="True"', full)
        self.assertIn('label="False"', full)
        self.assertIn('(x) < 0', full)
        for value, chosen in [(-2, 2), (2, 3), (0, 3)]:
            with self.subTest(value=value):
                executed = build_computation_graph(source, {'x': value}, 'absolute_value')
                overlay = build_program_overlay(graph, executed)
                selected_edges = [e for e in overlay['edges'] if e[1] == selector['id'] and e[2] in (2, 3)]
                self.assertEqual(len(selected_edges), 1)
                self.assertEqual(selected_edges[0][2], chosen)
                self.assertEqual(negation['id'] in overlay['nodes'], value < 0)
                highlighted = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay)
                self.assertIn('label="True"', highlighted)
                self.assertIn('label="False"', highlighted)

    def test_selector_internals_match_loop_occurrences(self):
        for expression in ('abs(x+i)', 'min(x+i, 0, 2)', 'max(x+i, 0, 2)', 'relu(x+i)'):
            with self.subTest(expression=expression):
                source = f'def f(x):\n for i in range(3):\n  y={expression}\n return y\n'
                graph = build_program_graph(source, ['x'], 'f')
                executed = build_computation_graph(source, {'x': -1}, 'f')
                overlay = build_program_overlay(graph, executed)
                owner = next(n for n in graph['nodes'] if n.get('piecewise_result'))
                self.assertEqual(overlay['counts'][owner['id']], 3)
                self.assertTrue(any(n['id'] in overlay['nodes'] for n in graph['nodes'] if n.get('piecewise_owner')))

    def test_absolute_value_ui_build_shows_false_path_without_execution(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'), default_timeout=20)
        app.session_state['input_source'] = ('def absolute_value(x):\n    result = abs(x)\n    return result\n\n'
                                            'x = -2.0\nresult = absolute_value(x)')
        app.run()
        with patch('PythonToComputationGraph.build_graph', side_effect=AssertionError('Build must not execute')):
            app.button(key='prepare').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertIsNone(app.session_state['nominal_graph'])
        full = app.get('graphviz_chart')[0].proto.spec
        self.assertIn('label="True"', full)
        self.assertIn('label="False"', full)
        self.assertNotIn('#15803D', full)
        app.button(key='execute_nominal_path').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        full = app.get('graphviz_chart')[0].proto.spec
        self.assertIn('label="False"', full)
        self.assertIn('#15803D', full)

    def test_build_does_not_evaluate_and_retains_both_branches(self):
        source = 'def f(x):\n if x > 0:\n  return 1/x\n else:\n  return 1/(x-1)\n'
        graph = build_program_graph(source, ['x'], 'f')
        self.assertEqual(len([n for n in graph['nodes'] if n['label'] == '/']), 2)
        self.assertTrue(all(n['value'] is None for n in graph['nodes']))
        original = copy.deepcopy(graph)
        execution = build_computation_graph(source, {'x': 2}, 'f')
        overlay = build_program_overlay(graph, execution)
        divisions = [n for n in graph['nodes'] if n['label'] == '/']
        self.assertIn(divisions[0]['id'], overlay['nodes'])
        self.assertNotIn(divisions[1]['id'], overlay['nodes'])
        self.assertEqual(graph, original)
        self.assertIn('#15803D', computation_graph_to_dot(graph, execution_overlay=overlay))

    def test_merge_preserves_both_values_and_highlights_selected_edge(self):
        source = 'def f(x):\n if x > 0:\n  y = x+1\n else:\n  y = x-1\n return y*2\n'
        graph = build_program_graph(source, ['x'], 'f')
        merge = next(n for n in graph['nodes'] if n['kind'] == 'merge')
        for value, active_line, inactive_line in [(2, 3, 5), (-2, 5, 3)]:
            overlay = build_program_overlay(graph, build_computation_graph(source, {'x': value}, 'f'))
            self.assertIn(merge['id'], overlay['nodes'])
            self.assertTrue(any(n['id'] in overlay['nodes'] for n in graph['nodes'] if n['line'] == active_line))
            self.assertTrue(all(n['id'] not in overlay['nodes'] for n in graph['nodes'] if n['line'] == inactive_line))

    def test_loop_is_static_and_counts_repeated_execution(self):
        source = 'def f(x):\n y=0\n for i in range(3):\n  y += x\n return y\n'
        graph = build_program_graph(source, ['x'], 'f')
        self.assertEqual(len([n for n in graph['nodes'] if n['kind'] == 'iteration']), 1)
        overlay = build_program_overlay(graph, build_computation_graph(source, {'x': 2}, 'f'))
        addition = next(n for n in graph['nodes'] if n['label'] == '+')
        self.assertEqual(overlay['counts'][addition['id']], 3)
        self.assertEqual(overlay['values'][addition['id']], 6)

    def test_lazy_conditional_maps_false_value(self):
        source = 'def f(x):\n return 1/x if x else 0\n'
        graph = build_program_graph(source, ['x'], 'f')
        overlay = build_program_overlay(graph, build_computation_graph(source, {'x': 0}, 'f'))
        self.assertTrue(all(n['id'] not in overlay['nodes'] for n in graph['nodes'] if n['label'] == '/'))
        selector = next(n for n in graph['nodes'] if n['label'] == 'conditional selection')
        self.assertTrue(any(e[1] == selector['id'] and e[2] == 3 for e in overlay['edges']))

    def test_while_break_keeps_else_visible_but_inactive(self):
        source = ('def f(x):\n y=0\n while y<3:\n  y+=1\n'
                  '  if y>x:\n   break\n else:\n  y=10\n return y\n')
        graph = build_program_graph(source, ['x'], 'f')
        overlay = build_program_overlay(graph, build_computation_graph(source, {'x': 1}, 'f'))
        otherwise = [n for n in graph['nodes'] if n['line'] == 8]
        self.assertTrue(otherwise)
        self.assertTrue(all(n['id'] not in overlay['nodes'] for n in otherwise))
        marker = next(n for n in graph['nodes'] if n['label'] == 'break')
        self.assertIn(marker['id'], overlay['nodes'])

    def test_build_button_does_not_execute_and_execute_highlights(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'), default_timeout=20)
        app.session_state['input_source'] = 'def f(x=0):\n if x:\n  return 1/x\n return 0\n'
        app.run()
        with patch('PythonToComputationGraph.build_graph', side_effect=AssertionError('Build must be static')):
            app.button(key='prepare').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertIsNone(app.session_state['execution_overlay'])
        self.assertIsNone(app.session_state['nominal_graph'])
        graph = copy.deepcopy(app.session_state['computation_graph'])
        self.assertEqual([tab.label for tab in app.tabs], [
            'Internal computation graph', 'Computation graph'])
        full_dot = app.get('graphviz_chart')[0].proto.spec
        for node in graph['nodes']:
            self.assertIn(node['id'] + ' [label=', full_dot)
        for edge in graph['edges']:
            self.assertIn(edge['source'] + ' -> ' + edge['target'] + ' [', full_dot)
        app.button(key='execute_nominal_path').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.session_state['computation_graph'], graph)
        self.assertTrue(app.session_state['execution_overlay']['nodes'])
        self.assertEqual(len(app.get('graphviz_chart')), 2)
        highlighted_dot = app.get('graphviz_chart')[0].proto.spec
        for node in graph['nodes']:
            self.assertIn(node['id'] + ' [label=', highlighted_dot)
        for edge in graph['edges']:
            self.assertIn(edge['source'] + ' -> ' + edge['target'] + ' [', highlighted_dot)
        self.assertIn('#15803D', highlighted_dot)
        app.number_input[0].set_value(2).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['computation_graph'], graph)
        self.assertIsNone(app.session_state['execution_overlay'])
        app.button(key='execute_nominal_path').click().run()
        self.assertFalse(app.error)
        division = next(n for n in graph['nodes'] if n['label'] == '/')
        self.assertIn(division['id'], app.session_state['execution_overlay']['nodes'])

    def test_build_at_invalid_nominal_point_still_succeeds(self):
        graph = build_program_graph('def f(x):\n return 1/x\n', ['x'], 'f')
        self.assertEqual(len(graph['outputs']), 1)

    def test_repeated_comparators_have_distinct_runtime_mapping(self):
        source = 'def f(x):\n return x < 2 < 3\n'
        graph = build_program_graph(source, ['x'], 'f')
        comparisons = [n['id'] for n in graph['nodes'] if n['label'] == '<']
        overlay = build_program_overlay(graph, build_computation_graph(source, {'x': 1}, 'f'))
        self.assertTrue(set(comparisons).issubset(overlay['nodes']))


if __name__ == '__main__':
    unittest.main()
