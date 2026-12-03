import contextlib
import io
import unittest

from Find_Non_Differentiable_Points.boundary_points import find_boundary_points
from UI.workflow import prepare_trust_region
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations


class BoundaryPointTests(unittest.TestCase):
    def solve(self, expression, domain=(-4, 4)):
        return find_boundary_points([{'b_i': expression}], {'x': domain})['x']

    def test_multiple_and_repeated_roots_and_domain_filtering(self):
        self.assertEqual(self.solve('x*x-1'), '{-1, 1}')
        self.assertEqual(self.solve('(x-1)**2'), '{1}')
        self.assertEqual(self.solve('x*x-1', (0, 1)), '{1}')
        self.assertEqual(self.solve('x*x+1'), 'EmptySet')

    def test_unresolved_and_implicit_boundaries(self):
        self.assertIn('unresolved', self.solve('temporary-1'))
        self.assertIn('unresolved', self.solve('x-k'))
        result = find_boundary_points([{'b_i': 'x+y'}], {'x': (-2, 2), 'y': (-2, 2)})
        self.assertTrue(all('unresolved' in value for value in result.values()))

    def test_detector_record_and_terminal_output(self):
        graph = build_computation_graph('def f(x):\n return abs(x-2)', {'x': 3}, 'f')
        records = identify_critical_operations(graph)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = prepare_trust_region(records, nominal_graph=graph, input_domains={'x': (-4, 4)})
        self.assertEqual(result['boundary_points']['x'], '{2}')
        self.assertEqual('Boundary points:\nx: {2}\n', output.getvalue())
        self.assertFalse(result['certified'])

    def test_source_is_not_executed(self):
        self.assertIn('unresolved', self.solve("__import__('os').getcwd()"))

    def test_intermediate_assignments_preserve_each_occurrence(self):
        source = 'def f(x):\n c=x-2\n a=abs(c)\n c=x+1\n return a+abs(c)'
        graph = build_computation_graph(source, {'x': 3}, 'f')
        records = identify_critical_operations(graph)
        result = find_boundary_points(records, {'x': (-4, 4)}, graph)
        self.assertEqual(result['x'], '{-1, 2}')

    def test_loop_occurrences_and_chained_assignments(self):
        source = 'def f(x):\n c=x\n total=0\n for i in range(2):\n  c=c-1\n  total=total+abs(c)\n return total'
        graph = build_computation_graph(source, {'x': 3}, 'f')
        result = find_boundary_points(identify_critical_operations(graph), {'x': (-4, 4)}, graph)
        self.assertEqual(result['x'], '{1, 2}')

    def test_workflow_passes_nominal_graph(self):
        from UI import workflow
        from unittest.mock import patch
        graph = build_computation_graph('def f(x):\n c=x-2\n return abs(c)', {'x': 3}, 'f')
        records = identify_critical_operations(graph)
        with contextlib.redirect_stdout(io.StringIO()):
            with patch.object(workflow, 'find_boundary_points', wraps=find_boundary_points) as backend:
                result = workflow.prepare_trust_region(records, nominal_graph=graph,
                                                      input_domains={'x': (-4, 4)})
        self.assertIs(backend.call_args.kwargs['nominal_graph'], graph)
        self.assertEqual(result['boundary_points']['x'], '{2}')

    def test_conditional_sine_uses_other_nominal_inputs(self):
        source = ('import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n'
                  '  y=1/c+min(3,2*c)\n else:\n  y=abs(c)\n return y')
        graph = build_computation_graph(source, {'x': 2.0, 'p': 0.5}, 'f')
        points = find_boundary_points(identify_critical_operations(graph),
                                      {'x': (0, 4), 'p': (-2, 2)}, graph)
        self.assertEqual(points['x'], '{0.523598775598, 2.61799387799}')
        self.assertEqual(points['p'], '{-0.590702573174, 0.909297426826}')

    def test_plot_data_preserves_numeric_roots_and_nominal_marker(self):
        from UI.boundary_plot import make_boundary_chart
        labels, data = find_boundary_points([{'b_i': 'x*x-1'}],
                                           {'x': (-2, 2)}, include_plot_data=True)
        self.assertEqual(data['x']['points'], [-1.0, 1.0])
        self.assertFalse(data['x']['unresolved'])
        chart = make_boundary_chart('x', 1, ('-2', '2'), data['x']['points'],
                                    [{'value': 0, 'output': 0, 'segment': '0'}], 1).to_dict()
        line, boundaries, marker = chart['layer'][:3]
        self.assertEqual(line['encoding']['x']['scale']['domain'], [-2, 2])
        self.assertEqual(line['encoding']['y']['title'], 'Final output y')
        self.assertEqual(marker['data']['values'], [{'value': 1.0, 'output': 1.0}])
        self.assertEqual(boundaries['mark']['type'], 'rule')
        self.assertGreaterEqual(boundaries['mark']['strokeWidth'], 2.5)
        self.assertEqual(chart['layer'][3]['mark']['shape'], 'diamond')
        self.assertEqual(chart['layer'][4]['mark']['type'], 'text')
        self.assertEqual(line['mark']['type'], 'line')
        self.assertTrue(chart['params'])

    def test_output_sampling_executes_both_branches_and_breaks_at_pole(self):
        from UI.boundary_plot import sample_output
        source = 'def f(x,p):\n if x>0:\n  return x+p\n return x-p'
        rows, gaps, partial = sample_output.__wrapped__(source, 'f', {'x':1, 'p':2},
                                                       'x', (-2, 2), [0])
        self.assertEqual(rows[0]['output'], -4)
        self.assertEqual(rows[-1]['output'], 4)
        self.assertEqual(gaps, 0)
        self.assertFalse(partial)
        self.assertNotEqual(rows[0]['segment'], rows[-1]['segment'])
        rows, gaps, partial = sample_output.__wrapped__(
            'def f(x):\n return 1/x', 'f', {'x':1}, 'x', (-1, 1), [])
        self.assertEqual(gaps, 1)
        self.assertNotEqual(rows[0]['segment'], rows[-1]['segment'])

    def test_sampling_includes_epsilon_endpoints_near_pole(self):
        from UI.boundary_plot import sample_output, make_boundary_chart
        from Apply_Interval_Newton_Method.verification import find_differentiable_intervals
        details = {'points': [0.0], 'unresolved': False, 'continuous': False}
        interval = find_differentiable_intervals({'x': details}, {'x': (-1, 1)}, 1e-4)['x']
        rows, gaps, partial = sample_output.__wrapped__(
            'def f(x):\n return 1/x', 'f', {'x': .5}, 'x', (-1, 1), [0.0],
            retained_intervals=interval['intervals'])
        by_input = {row['value']: row for row in rows}
        for item in interval['intervals']:
            self.assertIn(item['lower'], by_input)
            self.assertIn(item['upper'], by_input)
        self.assertAlmostEqual(by_input[interval['intervals'][1]['lower']]['output'], 10000)
        self.assertNotEqual(rows[0]['segment'], rows[-1]['segment'])
        self.assertFalse(partial)
        chart = make_boundary_chart('x', .5, (-1, 1), [], rows, 2,
                                    interval).to_dict()
        self.assertEqual(chart['layer'][0]['encoding']['y']['scale']['type'], 'linear')
        self.assertEqual(chart['layer'][1]['mark']['point']['color'], '#16a34a')
        squares = [layer for layer in chart['layer'] if layer['mark'].get('shape') == 'square']
        self.assertEqual(len(squares[0]['data']['values']), 4)
        self.assertTrue(chart['params'])

    def test_out_of_domain_nominal_input_is_rejected(self):
        from UI.workflow import validate_domains
        with self.assertRaises(ValueError):
            validate_domains({'x': 2, 'p': .5}, {'x': (-1, 1), 'p': (-1, 1)})



if __name__ == '__main__':
    unittest.main()
