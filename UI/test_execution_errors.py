"""User-facing alerts must not contain serialized worker tracebacks."""
import json
import contextlib
import io
import unittest
from UI.execution_errors import execution_error_message, failed_operation_details, failed_operation_node_ids, failed_execution_overlay
from PythonToComputationGraph import build_program_graph, build_computation_graph, computation_graph_to_dot, GraphConstructionError


class ExecutionErrorTests(unittest.TestCase):
    def test_failed_sqrt_keeps_partial_path_and_highlights_negative_branch(self):
        from PythonToComputationGraph import build_graph
        source = 'import math\ndef f(x):\n a = x + 0\n return math.sqrt(a)'
        graph = build_program_graph(source, ['x'], 'f')
        with self.assertRaises(ValueError) as caught:
            build_graph(source, {'x': -16}, 'f', hard_timeout=True)
        details = failed_operation_details(caught.exception)
        overlay = failed_execution_overlay(graph, details)
        target = next(iter(failed_operation_node_ids(graph, details)))
        self.assertIn(target, overlay['nodes'])
        self.assertNotIn(target, overlay['values'])
        self.assertTrue(any(edge[1] == target for edge in overlay['edges']))
        self.assertIn(-16, overlay['values'].values())
        dot = computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay,
                                       critical_node_ids={target})
        self.assertIn(f'{target}_sqrt_domain -> {target}_sqrt_at_zero [xlabel="True", color="#15803D"', dot)
        self.assertIn(f'{target}_sqrt_at_zero -> {target}_sqrt_error [xlabel="False", color="#15803D"', dot)
        self.assertNotIn(f'{target}_sqrt_positive -> {target} [xlabel="", color="#15803D"', dot)
        result_line = next(line for line in dot.splitlines() if line.startswith(f'{target} [label='))
        self.assertIn('fillcolor="#E2E8F0"', result_line)
        for output in graph['outputs']:
            output_line = next(line for line in dot.splitlines() if line.startswith(f'{output} [label='))
            self.assertIn('fillcolor="#E2E8F0"', output_line)

    def test_worker_preserves_division_failure_metadata(self):
        from PythonToComputationGraph import build_graph
        source = 'def f(x):\n return 1/x'
        graph = build_program_graph(source, ['x'], 'f')
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(ValueError) as caught:
                build_graph(source, {'x': 0}, 'f', hard_timeout=True)
        details = failed_operation_details(caught.exception)
        self.assertEqual(details['operation'], '/')
        self.assertEqual(len(failed_operation_node_ids(graph, details)), 1)

    def test_operation_failures_identify_the_exact_static_node(self):
        cases = [('math.log(x)', -1, 'log'), ('math.asin(x)', 2, 'asin'),
                 ('math.acos(x)', 2, 'acos'), ('1/x', 0, '/'),
                 ('x ** -1', 0, '**'), ('1 // x', 0, '//'), ('1 % x', 0, '%'),
                 ('math.sqrt(x) + 1', -1, 'sqrt')]
        for expression, value, operation in cases:
            with self.subTest(expression=expression):
                source = f'import math\ndef f(x):\n return {expression}'
                graph = build_program_graph(source, ['x'], 'f')
                with self.assertRaises(GraphConstructionError) as caught:
                    build_computation_graph(source, {'x': value}, 'f')
                details = failed_operation_details(caught.exception)
                self.assertEqual(details['operation'], operation)
                ids = failed_operation_node_ids(graph, details)
                self.assertEqual(len(ids), 1)
                rendered = computation_graph_to_dot(graph, simplified=False, critical_node_ids=ids)
                self.assertIn('#FDBA74', rendered)

    def test_augmented_division_failure_identifies_operation(self):
        source = 'def f(x):\n y = 1\n y /= x\n return y'
        graph = build_program_graph(source, ['x'], 'f')
        with self.assertRaises(GraphConstructionError) as caught:
            build_computation_graph(source, {'x': 0}, 'f')
        self.assertEqual(len(failed_operation_node_ids(graph, failed_operation_details(caught.exception))), 1)

    def test_failed_sqrt_identifies_only_the_failing_call(self):
        source = 'import math\nx = -1\na = math.sqrt(16)\nresult = math.sqrt(x)\n'
        graph = build_program_graph(source, [], None)
        with self.assertRaises(GraphConstructionError) as caught:
            build_computation_graph(source, {}, None)
        details = failed_operation_details(caught.exception)
        self.assertIsNotNone(details)
        self.assertEqual(details['condition'], 'x <= 0')
        worker_error = ValueError(json.dumps({'failed_operation': details, 'reason': str(caught.exception)}))
        ids = failed_operation_node_ids(graph, failed_operation_details(worker_error))
        self.assertEqual(len(ids), 1)
        target = next(iter(ids))
        internal = computation_graph_to_dot(graph, simplified=False, critical_node_ids=ids)
        self.assertIn(f'{target}_sqrt_domain [label="(x) <= 0", shape=diamond, fillcolor="#FDBA74"]', internal)
        self.assertEqual(internal.count('#FDBA74'), 1)
        visual = computation_graph_to_dot(graph, critical_node_ids=ids)
        self.assertEqual(visual.count('#FDBA74'), 1)

    def test_worker_negative_sqrt(self):
        error = ValueError(json.dumps({
            'exception_type': 'GraphConstructionError',
            'reason': 'Nominal evaluation failed: Square-root argument is strictly negative throughout the box.',
            'traceback': 'Traceback (most recent call last): private implementation details',
        }))
        message = execution_error_message(error)
        self.assertIn('Domain error', message)
        self.assertIn('x >= 0', message)
        self.assertNotIn('Traceback', message)
        self.assertNotIn('GraphConstructionError', message)

    def test_direct_errors_and_timeouts(self):
        self.assertEqual(execution_error_message(ValueError('Enter finite nominal values for every input.')),
                         'Enter finite nominal values for every input.')
        self.assertIn('Domain error', execution_error_message(ValueError('Nominal evaluation failed: division by zero')))
        self.assertIn('time limit', execution_error_message(ValueError(json.dumps({'reason': 'Execution deadline exceeded.', 'stderr': 'details'}))))

    def test_malformed_diagnostics_do_not_leak(self):
        for value in ('{"traceback": broken', json.dumps({'reason': {'traceback': 'private'}})):
            message = execution_error_message(ValueError(value))
            self.assertNotIn('traceback', message)
            self.assertNotIn('private', message)


if __name__ == '__main__':
    unittest.main()
