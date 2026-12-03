import unittest
from fractions import Fraction

from Apply_Interval_Newton_Method.verification import find_differentiable_intervals


class DifferentiableIntervalTests(unittest.TestCase):
    def test_newton_verifies_only_prepared_intervals(self):
        from unittest.mock import patch
        from PythonToComputationGraph import build_computation_graph
        from CriticalOperationDetection import identify_critical_operations
        from Apply_Interval_Newton_Method import apply_interval_newton
        from Apply_Interval_Newton_Method import verification
        graph = build_computation_graph('def f(x):\n return abs(x)', {'x': 1}, 'f')
        candidates = {'x': {'intervals': [{'lower': .5, 'upper': 2.0}], 'reason': ''}}
        with patch.object(verification, 'interval_newton', side_effect=AssertionError('No root search needed')):
            result = apply_interval_newton(identify_critical_operations(graph), graph,
                {'x': (-10, 10)}, candidate_intervals=candidates)
        intervals = result['verified_intervals']['x']['intervals']
        self.assertEqual([(item['lower'], item['upper']) for item in intervals], [(.5, 2.0)])

    def split(self, points, bounds=(-10, 10), epsilon=1e-6, **flags):
        details = {'points': points, 'unresolved': False, 'continuous': False, **flags}
        return find_differentiable_intervals({'x': details}, {'x': bounds}, epsilon)['x']

    def test_all_intervals_and_closed_epsilon_endpoints(self):
        result = self.split([.523598775598])['intervals']
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['lower'], -10)
        self.assertEqual(result[1]['upper'], 10)
        root, epsilon = Fraction(.523598775598), Fraction('0.000001')
        self.assertLessEqual(Fraction(result[0]['upper']), root-epsilon)
        self.assertGreaterEqual(Fraction(result[1]['lower']), root+epsilon)
        self.assertTrue(all(item['interval'].startswith('[') and item['interval'].endswith(']')
                            for item in result))
        self.assertEqual(len(self.split([-.590702573174, .909297426826])['intervals']), 3)

    def test_duplicate_points_domain_endpoints_and_no_boundaries(self):
        self.assertEqual(len(self.split([0, 0, 99])['intervals']), 2)
        result = self.split([-10, 10], epsilon=.1)['intervals']
        self.assertEqual(len(result), 1)
        self.assertGreater(result[0]['lower'], -10)
        self.assertLess(result[0]['upper'], 10)
        self.assertEqual(self.split([])['intervals'],
                         [{'lower': -10.0, 'upper': 10.0, 'interval': '[-10, 10]'}])

    def test_overlapping_gaps_and_empty_results(self):
        result = self.split([0, .1], epsilon=.2)['intervals']
        self.assertEqual(len(result), 2)
        self.assertLessEqual(result[0]['upper'], -.2)
        self.assertGreaterEqual(result[1]['lower'], .3)
        self.assertEqual(self.split([0], epsilon=20)['intervals'], [])

    def test_invalid_epsilon_and_unresolved_boundaries(self):
        for epsilon in (0, -1, float('inf'), float('nan')):
            with self.assertRaises(ValueError): self.split([], epsilon=epsilon)
        self.assertEqual(self.split([], unresolved=True)['intervals'], [])
        self.assertEqual(self.split([], continuous=True)['intervals'], [])

    def test_tiny_epsilon_never_rounds_back_to_critical_point(self):
        result = self.split([1], bounds=(0, 2), epsilon=1e-20)['intervals']
        self.assertLess(result[0]['upper'], 1)
        self.assertGreater(result[1]['lower'], 1)

    def test_completed_search_summary_overrides_intermediate_failed_checks(self):
        from Find_Cont_Diff_Interval import candidates_from_newton
        result = candidates_from_newton({
            'analyzed_inputs': ['x'],
            'newton_checks': [{'input': 'x', 'root_verified': False}],
            'boundary_searches': [{'input': 'x', 'search_complete': True,
                'unresolved_intervals': [], 'roots': [{'exact_bounds': ['1', '2']}]}]
        }, {'x': (0, 4), 'y': (0, 4)}, .1)
        self.assertEqual(len(result['x']['intervals']), 2)
        self.assertEqual(result['y']['intervals'], [])

    def test_incomplete_search_yields_no_candidates(self):
        from Find_Cont_Diff_Interval import candidates_from_newton
        result = candidates_from_newton({'boundary_searches': [
            {'input': 'x', 'search_complete': False, 'roots': []}]}, {'x': (0, 4)})
        self.assertEqual(result['x']['intervals'], [])
        self.assertTrue(result['x']['reason'])

    def test_graph_highlights_all_intervals_and_no_unresolved_intervals(self):
        from UI.boundary_plot import make_boundary_chart
        result = self.split([0, 2])
        curve = [{'value': value, 'output': value*value, 'segment': '0'}
                 for value in (-5, 0, 1, 2, 5)]
        chart = make_boundary_chart('x', 1, (-10, 10), [0, 2], curve=curve,
                                    interval=result).to_dict()
        highlight = chart['layer'][1]
        self.assertEqual(highlight['mark']['type'], 'line')
        self.assertEqual(highlight['mark']['color'], '#16a34a')
        self.assertEqual([row['value'] for row in highlight['data']['values']], [-5, 1, 5])
        self.assertEqual(len({row['segment'] for row in highlight['data']['values']}), 3)
        self.assertFalse(any(layer['mark']['type'] == 'rect' for layer in chart['layer']))
        chart = make_boundary_chart('x', 1, (-10, 10), [], curve=curve,
                                    interval=self.split([], unresolved=True)).to_dict()
        self.assertEqual(len(chart['layer']), 3)



if __name__ == '__main__':
    unittest.main()
