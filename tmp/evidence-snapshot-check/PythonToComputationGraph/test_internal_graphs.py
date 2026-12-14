"""Stored operation definitions drive both graph views without changing execution."""
import copy
import json
import re
import unittest
from unittest.mock import patch

from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot
from PythonToComputationGraph.operations import mod
from ExecutionTracing.program_overlay import build_program_overlay


class StoredInternalGraphTests(unittest.TestCase):
    def assert_visible_edges(self, dot):
        declared = set(re.findall(r'^(\w+) \[label=', dot, re.MULTILINE))
        linked = {key for edge in re.findall(r'^(\w+) -> (\w+) \[', dot, re.MULTILINE) for key in edge}
        self.assertFalse(linked - declared)

    def test_build_stores_modulo_arithmetic_and_correct_dependencies_without_execution(self):
        with patch('ExecutionTracing.runtime.evaluate_operation', side_effect=AssertionError('No execution')):
            graph = build_program_graph('def f(a,b):\n return a % b', ['a', 'b'], 'f')
        owner = next(node for node in graph['nodes'] if node['label'] == '%')
        description = graph['operation_internals'][owner['id']]
        nodes = {node['id']: node for node in description['nodes']}
        self.assertEqual([nodes[key]['operation'] for key in ('quotient','integer','product','positive')],
                         ['/', 'floor', '*', '-'])
        self.assertEqual(nodes['domain']['operands'], ['argument_1'])
        self.assertEqual(nodes['quotient']['operands'], ['argument_0', 'argument_1'])
        self.assertEqual(nodes['product']['operands'], ['argument_1', 'integer'])
        self.assertEqual(nodes['positive']['operands'], ['argument_0', 'product'])
        self.assertEqual(json.loads(json.dumps(graph)), graph)

    def test_renderer_uses_stored_recipe_and_preserves_input_graph(self):
        graph = build_program_graph('def f(a,b):\n return a % b', ['a','b'], 'f')
        before = copy.deepcopy(graph)
        with patch.object(mod, 'internal_branches', side_effect=AssertionError('Use stored structure')):
            internal = computation_graph_to_dot(graph, simplified=False)
        self.assertIn('q = (a) / (b)', internal)
        self.assertIn('k = floor(q)', internal)
        self.assert_visible_edges(internal)
        high = computation_graph_to_dot(graph, simplified=True)
        self.assertNotIn('floor(q)', high)
        self.assertNotIn('_mod_domain', high)
        self.assertEqual(graph, before)

    def test_abs_and_guarded_functions_share_stored_descriptions(self):
        for expression, names, expected in (
            ('abs(x)', ['x'], 'expanded'),
            ('math.log(x)', ['x'], 'guarded'),
            ('math.log(x,b)', ['x','b'], 'guarded'),
            ('math.sqrt(x)', ['x'], 'guarded'),
            ('math.asin(x)', ['x'], 'guarded'),
            ('math.acos(x)', ['x'], 'guarded'),
        ):
            with self.subTest(expression=expression):
                source = f'import math\ndef f('+','.join(names)+'):\n return '+expression
                graph = build_program_graph(source, names, 'f')
                description = next(iter(graph['operation_internals'].values()))
                self.assertEqual(description['mode'], expected)
                self.assertTrue(description['nodes'])
                self.assert_visible_edges(computation_graph_to_dot(graph, simplified=False))

    def test_composed_and_loop_internal_graphs_have_no_dangling_edges(self):
        source = ('import math\ndef f(a,b):\n y=0\n for i in range(2):\n'
                  '  c=abs(a+i) % b\n  d=(a+i) % (b+1)\n'
                  '  y=y+math.log(c+1,2)+math.sqrt(d+1)\n return y')
        graph = build_program_graph(source, ['a','b'], 'f')
        executed = build_computation_graph(source, {'a':-2,'b':3}, 'f')
        overlay = build_program_overlay(graph, executed)
        for view in (None, overlay):
            dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=view)
            self.assert_visible_edges(dot)
            self.assertNotIn('abs(', dot)
            self.assertNotIn('_arg', dot)
        self.assertEqual(sum(d['operation']=='%' for d in executed['operation_internals'].values()), 4)

    def test_nominal_trace_remains_atomic_for_modulo(self):
        graph = build_computation_graph('def f(a,b):\n return a % b', {'a':-2,'b':3}, 'f')
        events = [event for event in graph['execution_trace'] if event['event']=='operation']
        self.assertEqual([event['label'] for event in events], ['%'])
        self.assertEqual(graph['nodes'][-1]['value'], 1)
        self.assertTrue(graph['operation_internals'])

    def test_missing_primitive_recipe_stays_atomic(self):
        graph = build_program_graph('import math\ndef f(x):\n return math.sin(x)', ['x'], 'f')
        self.assertFalse(graph['operation_internals'])
        self.assertIn('math.sin(x)', computation_graph_to_dot(graph, simplified=False))

    def test_high_level_loop_view_does_not_leak_operation_internals(self):
        from UI.loop_graph import loop_graph_to_dot
        source = 'def f(x):\n for i in range(2):\n  x=abs(x+i)\n return x'
        graph = build_program_graph(source, ['x'], 'f')
        before = copy.deepcopy(graph)
        high = loop_graph_to_dot(graph, {2})
        self.assertIn('abs(x+i)', high)
        self.assertNotIn('piecewise selection', high)
        self.assertNotIn('(x + i) < 0', high)
        self.assertIn('< 0', computation_graph_to_dot(graph, simplified=False))
        self.assertEqual(graph, before)


class InternalGraphUITests(unittest.TestCase):
    def test_build_button_supplies_distinct_high_level_and_internal_views(self):
        import contextlib
        import io
        from pathlib import Path
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'UI' / 'streamlit_app.py'),
                                default_timeout=20)
        app.session_state['input_source'] = (
            'def mod(a,b):\n return a % b\na=-2\nb=3\nresult=mod(a,b)')
        with patch('UI.graph_viewer.render_graph') as render, contextlib.redirect_stdout(io.StringIO()):
            app.run()
            app.button(key='prepare').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertIsNone(app.session_state['nominal_graph'])
        self.assertTrue(app.session_state['computation_graph']['operation_internals'])
        views = {call.kwargs['key']:call.args[0] for call in render.call_args_list}
        self.assertIn('k = floor(q)', views['internal_graph_viewer'])
        self.assertNotIn('floor(q)', views['visual_graph_viewer'])
