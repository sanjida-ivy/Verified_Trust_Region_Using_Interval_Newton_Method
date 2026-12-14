"""The scalar Verify procedure is reused with all input intervals at once."""
from unittest import TestCase
from unittest.mock import patch

from PythonToComputationGraph import build_computation_graph
from Verify import verify_candidate_intervals, verify_candidate_boxes
from Apply_Interval_Newton_Method import verify_vector_boxes


class JointVerificationTests(TestCase):
    def graph(self, source, nominal):
        return build_computation_graph(source, nominal, 'f')

    def check(self, source, nominal, box, **options):
        graph = self.graph(source, nominal)
        candidate = {'box': {name: list(map(str, bounds)) for name, bounds in box.items()}}
        return verify_candidate_boxes(graph, [candidate], **options)['boxes'][0]

    def test_one_dimensional_results_match_original_verifier(self):
        graph = self.graph('def f(x):\n if x>0:\n  return 1/x\n return abs(x)', {'x': 2})
        original = verify_candidate_intervals(graph, {'x': {'intervals': [
            {'lower': -3, 'upper': -1}, {'lower': 1, 'upper': 3}]}})['inputs']['x']['intervals']
        vector = verify_candidate_boxes(graph, [{'box': {'x': ['-3', '-1']}},
                                                  {'box': {'x': ['1', '3']}}])['boxes']
        for expected, actual in zip(original, vector):
            for key in ('status', 'nominal_path', 'contains_nominal', 'samples_checked'):
                self.assertEqual(expected[key], actual[key])

    def test_safe_alternate_branch_is_verified_with_nominal_path_no(self):
        row = self.check('def f(x,y):\n if x>0:\n  return 1/x+y\n return abs(x)+y',
                         {'x': 2, 'y': 0}, {'x': (-3, -1), 'y': (-1, 1)})
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertEqual(row['nominal_path'], 'NO')
        self.assertIsNotNone(row['nominal_path_counterexample'])

    def test_conditional_sine_both_sides_are_safe_on_other_paths(self):
        source = ('import math\ndef f(x,p):\n c=math.sin(x)-p\n'
                  ' if c>=0:\n  return 1/c+min(3,2*c)\n return abs(c)')
        graph = self.graph(source, {'x': 2, 'p': 0.5})
        candidates = dict(mode='vector_interval_candidates', candidate_boxes=[
            {'box': {'x': ['-10', '10'], 'p': ['-10', '-2.500001']}},
            {'box': {'x': ['-10', '10'], 'p': ['1.000001', '10']}},
        ])
        result = verify_vector_boxes(graph, candidates)
        self.assertEqual([row['status'] for row in result['boxes']], ['CERTIFIED', 'CERTIFIED'])
        self.assertEqual([row['nominal_path'] for row in result['boxes']], ['NO', 'NO'])

    def test_internal_selector_change_is_separate_from_safety(self):
        row = self.check('def f(x,y):\n return abs(x)+min(x,y)',
                         {'x': 2, 'y': 3}, {'x': (-3, -1), 'y': (1, 4)})
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertEqual(row['nominal_path'], 'NO')
        self.assertIn('internal selection', row['nominal_path_reason'])

    def test_joint_corner_counterexample_is_unsafe(self):
        row = self.check('def f(x,y):\n return 1/(x-y)', {'x': 2, 'y': 0},
                         {'x': (1, 3), 'y': (-1, 1)})
        self.assertEqual(row['status'], 'UNSAFE')
        self.assertEqual(row['counterexample'], {'x': '1', 'y': '1'})

    def test_passing_vector_samples_cannot_certify_hidden_pole(self):
        row = self.check('def f(x,y):\n return 1/(x-y-0.3)', {'x': 2, 'y': 0},
                         {'x': (0, 1), 'y': (0, 1)}, max_subdivisions=0)
        self.assertEqual(row['status'], 'UNKNOWN')
        self.assertIsNone(row['counterexample'])

    def test_subdivision_resolves_interval_overestimation(self):
        row = self.check('def f(x,y):\n return 1/(x-x+y-y+1)', {'x': 1, 'y': 1},
                         {'x': (0, 1), 'y': (0, 1)}, max_subdivisions=32)
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertGreater(len(row['certified_pieces']), 1)
        self.assertEqual(row['nominal_path'], 'YES')

    def test_finite_loop_verification_is_preserved(self):
        row = self.check('def f(x,y):\n for i in range(2):\n  x+=y\n return x',
                         {'x': 1, 'y': 2}, {'x': (0, 1), 'y': (2, 3)})
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertEqual(row['nominal_path'], 'YES')

    def test_fixed_while_trace_is_verified_jointly(self):
        row = self.check('def f(x,y):\n while x<3:\n  x+=1\n return x+y',
                         {'x': 1.5, 'y': 0}, {'x': ('1.1', '1.9'), 'y': (-1, 1)})
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertEqual(row['nominal_path'], 'YES')

    def test_safety_does_not_assert_smoothness_at_sqrt_endpoint(self):
        row = self.check('import math\ndef f(x,y):\n return math.sqrt(x)+y',
                         {'x': 1, 'y': 1}, {'x': (0, 2), 'y': (0, 2)})
        self.assertEqual(row['status'], 'CERTIFIED')

    def test_sample_limit_fails_closed_and_keeps_unfinished_box(self):
        row = self.check('def f(x,y):\n return x+y', {'x': 1, 'y': 1},
                         {'x': (0, 2), 'y': (0, 2)}, max_samples=1)
        self.assertEqual(row['status'], 'UNKNOWN')
        self.assertEqual(row['unresolved_pieces'][0]['exact_bounds'], row['box'])

    def test_verify_never_repeats_boundary_root_search(self):
        graph = self.graph('def f(x,y):\n return 1/x+y', {'x': 1, 'y': 0})
        with patch('Apply_Interval_Newton_Method.joint_newton.apply_joint_interval_newton',
                   side_effect=AssertionError('Verify must reuse stored candidates.')):
            result = verify_vector_boxes(graph, {'mode': 'vector_interval_candidates', 'candidate_boxes': [
                {'box': {'x': ['-2', '-0.000001'], 'y': ['-10', '10']}},
                {'box': {'x': ['0.000001', '2'], 'y': ['-10', '10']}},
            ]})
        self.assertEqual(result['totals'], {'CERTIFIED': 2, 'UNSAFE': 0, 'UNKNOWN': 0})
