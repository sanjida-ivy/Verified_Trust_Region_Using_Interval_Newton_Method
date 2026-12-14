"""Textbook examples and boundary-union regressions."""
import io
import unittest
from contextlib import redirect_stdout
from fractions import Fraction

import sympy as sp

from Apply_Interval_Newton_Method import vector_interval_newton, apply_joint_interval_newton, verify_vector_boxes
from CriticalOperationDetection import identify_critical_operations
from Find_Cont_Diff_Interval.box_exclusion import interval_boxes_from_roots
from PythonToComputationGraph import build_computation_graph


class NewtonTheoryTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.redirect = redirect_stdout(self.output)
        self.redirect.__enter__()
        self.addCleanup(self.redirect.__exit__, None, None, None)
        self.x, self.y = sp.symbols('x y', real=True)

    def test_example_9_6_encloses_irrational_root(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x*x+y*y-1, x-y], [x, y],
                                       {'x': ('0.5', '1'), 'y': ('0.5', '1')}, tolerance='1e-14')
        self.assertTrue(result['root_verified'])
        self.assertTrue(result['unique'])
        self.assertEqual(result['existence_certificate']['kind'], 'NEWTON_INCLUSION')
        for bounds in result['box'].values():
            lo, hi = map(Fraction, bounds)
            self.assertLessEqual(lo*lo, Fraction(1, 2))
            self.assertGreaterEqual(hi*hi, Fraction(1, 2))

    def test_example_9_7_certifies_exact_boundary_root(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x*x+y*y-5, x*y-2], [x, y],
                                       {'x': ('1.6', '2'), 'y': ('1', '1.4')}, tolerance='1e-14')
        self.assertTrue(result['root_verified'])
        self.assertTrue(result['unique'])
        self.assertEqual(result['existence_certificate'],
                         {'kind': 'EXACT_PROJECTED_ROOT', 'point': {'x': '2', 'y': '1'}})
        for name, value in [('x', 2), ('y', 1)]:
            lo, hi = map(Fraction, result['box'][name])
            self.assertLessEqual(lo, value)
            self.assertGreaterEqual(hi, value)

    def test_handwritten_first_matrix_inverse_update(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x*x+y*y-5, x*y-2], [x, y],
                                       {'x': ('1.6', '2'), 'y': ('1', '1.4')}, max_iterations=1)
        first = result['history'][0]
        self.assertEqual(first['f_midpoint'], [['-8/25', '-8/25'], ['4/25', '4/25']])
        expected = {'x': [Fraction(727, 375), Fraction(203, 75)],
                    'y': [Fraction(22, 75), Fraction(398, 375)]}
        for name, bounds in expected.items():
            actual = list(map(Fraction, first['newton_box'][name]))
            self.assertLessEqual(actual[0], bounds[0])
            self.assertGreaterEqual(actual[1], bounds[1])
            self.assertLess(abs(actual[0]-bounds[0]), Fraction(1, 10**58))
            self.assertLess(abs(actual[1]-bounds[1]), Fraction(1, 10**58))
        self.assertEqual(len(first['inverse_enclosure']), 2)

    def test_three_dimensional_inverse_enclosure(self):
        x, y = self.x, self.y
        z = sp.Symbol('z', real=True)
        result = vector_interval_newton([x+y-3, y+z-5, x+z-4], [x,y,z],
                                       {'x': (0, 4), 'y': (0, 4), 'z': (0, 4)})
        self.assertTrue(result['root_verified'])
        self.assertEqual(result['box'], {'x': ['1','1'], 'y': ['2','2'], 'z': ['3','3']})

    def test_simultaneous_search_subdivides_singular_initial_jacobian(self):
        from Apply_Interval_Newton_Method import apply_vector_interval_newton
        x, y = self.x, self.y
        result = apply_vector_interval_newton({'nominal_inputs': {'x': 0, 'y': 0}},
            {'x': (-3, 3), 'y': ('-0.1', '0.1')}, task='Coupled roots', equations=['x**2-1', 'y'],
            max_subdivisions=32, max_seconds=5)
        self.assertGreater(result['subdivisions'], 0)
        self.assertTrue(result['search_complete'])
        for root in [-1, 1]:
            self.assertTrue(any(Fraction(box['box']['x'][0]) <= root <= Fraction(box['box']['x'][1])
                                for box in result['certified_boxes']))

    def test_theorem_9_8_accepts_closed_not_only_strict_inclusion(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x-2, y-1], [x, y], {'x': (1, 2), 'y': (1, 2)})
        self.assertTrue(result['root_verified'])
        self.assertEqual(result['existence_certificate']['kind'], 'NEWTON_INCLUSION')
        self.assertEqual(result['box'], {'x': ['2', '2'], 'y': ['1', '1']})

    def test_theorem_9_7_empty_newton_intersection_excludes_root(self):
        x, y = self.x, self.y
        result = vector_interval_newton([x+y-3, x-y+2], [x, y], {'x': (0, 2), 'y': (0, 2)})
        self.assertEqual(result['status'], 'NO_ROOT')
        self.assertIn('intersection is empty', result['reason'])
        self.assertFalse(result['root_verified'])
        self.assertIsNone(result['existence_certificate'])

    def test_reciprocal_axes_are_excluded_as_union(self):
        graph = build_computation_graph('def f(x,y):\n return 1/x+1/y', {'x': 1, 'y': 1}, 'f')
        domains = {'x': (-2, 2), 'y': (-2, 2)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        self.assertFalse(roots['incomplete'])
        self.assertEqual(len(roots['root_vectors']), 2)
        candidates = interval_boxes_from_roots(roots, domains, '0.1')
        self.assertEqual(len(candidates['candidate_boxes']), 4)
        for candidate in candidates['candidate_boxes']:
            for bounds in candidate['box'].values():
                lo, hi = map(Fraction, bounds)
                self.assertFalse(lo <= 0 <= hi)
        checked = verify_vector_boxes(graph, candidates)
        self.assertTrue(all(box['status'] == 'CERTIFIED' for box in checked['boxes']))
        nominal = interval_boxes_from_roots(roots, domains, '0.1', nominal_inputs=graph['nominal_inputs'])
        self.assertEqual(nominal['candidate_boxes'][0]['box'], {'x': ['1/10', '2'], 'y': ['1/10', '2']})

    def test_inconsistent_simultaneous_equations_still_have_individual_boundaries(self):
        graph = build_computation_graph('def f(x,y):\n return 1/x+1/(x-1)', {'x': 2, 'y': 0}, 'f')
        domains = {'x': (-2, 3), 'y': (-2, 2)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        self.assertFalse(roots['incomplete'])
        self.assertEqual(len(roots['root_vectors']), 2)
        candidates = interval_boxes_from_roots(roots, domains, '0.1', nominal_inputs=graph['nominal_inputs'])
        self.assertEqual(candidates['candidate_boxes'][0]['box'], {'x': ['11/10', '3'], 'y': ['-2', '2']})

    def test_no_boundaries_preserves_domain_as_candidate(self):
        graph = build_computation_graph('def f(x,y):\n return x+y', {'x': 0, 'y': 0}, 'f')
        domains = {'x': (-2, 2), 'y': (-2, 2)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        self.assertFalse(roots['incomplete'])
        candidates = interval_boxes_from_roots(roots, domains, nominal_inputs=graph['nominal_inputs'])
        self.assertEqual(candidates['candidate_boxes'][0]['box'], roots['initial_box'])

    def test_nominal_selection_needs_only_one_separating_coordinate(self):
        roots = dict(mode='vector_boundary_roots', variables=['x', 'y'], incomplete=False,
                     initial_box={'x': ['-2', '2'], 'y': ['-2', '2']},
                     root_vectors=[dict(box={'x': ['-2', '2'], 'y': ['0', '0']}, root_variables=['x', 'y'])])
        candidates = interval_boxes_from_roots(roots, {'x': (-2, 2), 'y': (-2, 2)}, '0.1',
                                               nominal_inputs={'x': 0, 'y': 1})
        self.assertEqual(candidates['candidate_boxes'][0]['box'], {'x': ['-2', '2'], 'y': ['1/10', '2']})
