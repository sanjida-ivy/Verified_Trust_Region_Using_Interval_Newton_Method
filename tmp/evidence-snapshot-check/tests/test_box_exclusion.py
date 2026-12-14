"""Epsilon applies to the union of joint root boxes in input units."""
from fractions import Fraction
from unittest import TestCase

from Find_Cont_Diff_Interval.box_exclusion import interval_boxes_from_roots
from Apply_Interval_Newton_Method import apply_joint_interval_newton, verify_vector_boxes
from CriticalOperationDetection import identify_critical_operations
from PythonToComputationGraph import build_computation_graph


class BoxExclusionTests(TestCase):
    def test_one_common_box_contains_nominal_inputs(self):
        domains = {'v': (-100, 100), 'mass': (-100, 100)}
        roots = self.roots(domains, [{'v': ['0', '0'], 'mass': ['0', '0']}])
        result = interval_boxes_from_roots(roots, domains, '0.000001',
                                          nominal_inputs={'v': 3, 'mass': 2})
        self.assertEqual(result['selection'], 'nominal_box')
        self.assertEqual([box['box'] for box in result['candidate_boxes']],
                         [{'v': ['1/1000000', '100'], 'mass': ['1/1000000', '100']}])
        from UI.vector_results import interval_vector_latex
        vectors = interval_vector_latex(result['candidate_boxes'], result['variables'])
        self.assertEqual(len(vectors), 1)
        self.assertTrue(vectors[0].startswith('X = '))

    def test_common_box_selects_negative_and_positive_sides(self):
        domains = {'v': (-10, 10), 'mass': (-10, 10)}
        roots = self.roots(domains, [{'v': ['0', '0'], 'mass': ['0', '0']}])
        result = interval_boxes_from_roots(roots, domains, '0.1',
                                          nominal_inputs={'v': -3, 'mass': 2})
        self.assertEqual(result['candidate_boxes'][0]['box'],
                         {'v': ['-10', '-1/10'], 'mass': ['1/10', '10']})

    def test_common_box_stops_at_neighboring_root_enclosures(self):
        domains = {'x': (-10, 10)}
        roots = self.roots(domains, [{'x': ['-2', '-2']}, {'x': ['2', '2']}])
        result = interval_boxes_from_roots(roots, domains, '0.1', nominal_inputs={'x': 0})
        self.assertEqual(result['candidate_boxes'][0]['box'], {'x': ['-19/10', '19/10']})

    def test_nominal_inside_epsilon_projection_returns_no_common_box(self):
        domains = {'x': (-10, 10)}
        roots = self.roots(domains, [{'x': ['0', '0']}])
        result = interval_boxes_from_roots(roots, domains, '0.1', nominal_inputs={'x': .01})
        self.assertEqual(result['candidate_boxes'], [])
        self.assertIn('nominal input', result['reason'])

    def test_reciprocal_boundary_supports_epsilon_exclusion(self):
        graph = build_computation_graph('def f(x):\n return 1/x', {'x': 1}, 'f')
        domains = {'x': (-10, 10)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        self.assertEqual(roots['root_vectors'][0]['box'], {'x': ['0', '0']})
        for epsilon, endpoint in [('0.000001', '1/1000000'), ('0.1', '1/10')]:
            candidates = interval_boxes_from_roots(roots, domains, epsilon)
            self.assertEqual([box['box'] for box in candidates['candidate_boxes']],
                             [{'x': ['-10', '-'+endpoint]}, {'x': [endpoint, '10']}])
            checked = verify_vector_boxes(graph, candidates)
            self.assertEqual(len(checked['boxes']), 2)
            self.assertTrue(all(box['status'] == 'CERTIFIED' for box in checked['boxes']))

    def test_coupled_roots_cannot_establish_boundary_coverage(self):
        roots = dict(mode='coupled_boundary_roots', variables=['x'],
                     initial_box={'x': ['-1', '1']}, search_complete=False,
                     certified_boxes=[{'box': {'x': ['0', '0']}}])
        with self.assertRaisesRegex(ValueError, 'union of boundaries'):
            interval_boxes_from_roots(roots, {'x': (-1, 1)})

    def test_division_preserves_numerator_domain_and_both_denominator_sides(self):
        source = 'def division(x0,x1):\n result=x0/x1\n return result'
        graph = build_computation_graph(source, {'x0': 2, 'x1': 1}, 'division')
        domains = {'x0': (-10, 10), 'x1': (-10, 10)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        self.assertEqual(roots['root_vectors'][0]['box'], {'x0': ['-10', '10'], 'x1': ['0', '0']})
        self.assertEqual(roots['root_vectors'][0]['root_variables'], ['x1'])
        self.assertEqual(roots['root_vectors'][0]['free_variables'], ['x0'])
        from UI import vector_results
        from unittest.mock import patch, MagicMock
        ui = MagicMock()
        with patch.object(vector_results, 'st', ui):
            vector_results.render_vector_results(roots)
        self.assertIn('x_{1} = 0', ui.latex.call_args.args[0])
        self.assertNotIn('x_{0}', ui.latex.call_args.args[0])
        self.assertTrue(any('Unrestricted inputs: x0' in call.args[0] for call in ui.caption.call_args_list))
        candidates = interval_boxes_from_roots(roots, domains, '0.000001')
        expected = [{'x0': ['-10', '10'], 'x1': ['-10', '-1/1000000']},
                    {'x0': ['-10', '10'], 'x1': ['1/1000000', '10']}]
        self.assertEqual([box['box'] for box in candidates['candidate_boxes']], expected)
        verified = verify_vector_boxes(graph, candidates)
        self.assertEqual([box['box'] for box in verified['boxes']], expected)
        self.assertTrue(all(box['status'] == 'CERTIFIED' for box in verified['boxes']))
        from UI.vector_results import _interval
        self.assertEqual(_interval(expected[0]['x1']), '[-10, -0.000001]')
        self.assertEqual(_interval(expected[1]['x1']), '[0.000001, 10]')

    def roots(self, domains, boxes, incomplete=False):
        return dict(mode='vector_boundary_roots', variables=list(domains),
                    initial_box={name: list(map(str, bounds)) for name, bounds in domains.items()},
                    root_vectors=[dict(box=box) for box in boxes], incomplete=incomplete)

    def test_sine_boundaries_are_expanded_by_epsilon(self):
        source = ('import math\ndef f(x,p):\n c=math.sin(x)-p\n'
                  ' if c>=0:\n  y=1/c+min(3,2*c)\n else:\n  y=abs(c)\n return y')
        graph = build_computation_graph(source, {'x': 2, 'p': 0.5}, 'f')
        domains = {'x': (-10, 10), 'p': (-10, 10)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        result = interval_boxes_from_roots(roots, domains, '0.1')
        self.assertEqual([box['box'] for box in result['candidate_boxes']], [
            {'x': ['-10', '10'], 'p': ['-10', '-13/5']},
            {'x': ['-10', '10'], 'p': ['11/10', '10']},
        ])
        larger = interval_boxes_from_roots(roots, domains, '0.2')
        self.assertEqual(larger['candidate_boxes'][0]['box']['p'][1], '-27/10')
        self.assertEqual(larger['candidate_boxes'][1]['box']['p'][0], '6/5')

    def test_box_subtraction_keeps_joint_complement(self):
        domains = {'x': (-1, 1), 'y': (-1, 1)}
        result = interval_boxes_from_roots(self.roots(domains, [{'x': ['0', '0'], 'y': ['0', '0']}]),
                                           domains, '0.1')
        self.assertEqual(len(result['candidate_boxes']), 4)
        area = sum((Fraction(box['box']['x'][1])-Fraction(box['box']['x'][0])) *
                   (Fraction(box['box']['y'][1])-Fraction(box['box']['y'][0]))
                   for box in result['candidate_boxes'])
        self.assertEqual(area, Fraction(99, 25))
        # A retained box may have x=0 when y is sufficiently far away.
        self.assertTrue(any(Fraction(box['box']['x'][0]) <= 0 <= Fraction(box['box']['x'][1])
                            for box in result['candidate_boxes']))

    def test_incomplete_roots_return_no_candidates(self):
        domains = {'x': (-1, 1)}
        result = interval_boxes_from_roots(self.roots(domains, [], incomplete=True), domains)
        self.assertEqual(result['candidate_boxes'], [])
        self.assertFalse(result['complete'])

    def test_exclusion_can_consume_entire_domain(self):
        domains = {'x': (-1, 1)}
        result = interval_boxes_from_roots(self.roots(domains, [{'x': ['-1', '1']}]), domains)
        self.assertEqual(result['candidate_boxes'], [])

    def test_candidate_boxes_can_be_verified_jointly(self):
        graph = build_computation_graph('def f(x,y):\n return 1/x+y', {'x': 1, 'y': 0}, 'f')
        domains = {'x': (-2, 2), 'y': (-2, 2)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        result = interval_boxes_from_roots(roots, domains, '0.1')
        self.assertEqual(len(result['candidate_boxes']), 2)
        checked = verify_vector_boxes(graph, result)
        self.assertTrue(all(box['status'] == 'CERTIFIED' for box in checked['boxes']))

    def test_invalid_epsilon_and_changed_domains_are_rejected(self):
        domains = {'x': (-1, 1)}
        roots = self.roots(domains, [])
        for epsilon in (0, -1):
            with self.assertRaises(ValueError):
                interval_boxes_from_roots(roots, domains, epsilon)
        with self.assertRaises(ValueError):
            interval_boxes_from_roots(roots, {'x': (-2, 2)})
