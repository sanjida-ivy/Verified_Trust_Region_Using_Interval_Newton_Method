"""Proof obligations for the simultaneous queue/contract/certify algorithm."""
import contextlib
from fractions import Fraction
import io
import unittest
from unittest.mock import patch

import sympy as sp

from Apply_Interval_Newton_Method.certified_system import (
    solve_certified_system, safe_box_difference, _relational_intersection, _gauss_seidel)
from Apply_Interval_Newton_Method.vector_newton import box_intervals
from ExecutionTracing.runtime import Interval, BudgetExceeded


class CertifiedSystemTests(unittest.TestCase):
    def test_relational_division_retains_feasible_branches(self):
        contract = _relational_intersection
        self.assertEqual(contract(Interval(-4, 4), Interval(2, 3), Interval(-1, 1)), Interval(-4, 4))
        self.assertEqual(contract(Interval(0, 4), Interval(2, 3), Interval(-1, 1)), Interval(2, 4))
        self.assertEqual(contract(Interval(-4, 0), Interval(-3, -2), Interval(0, 1)), Interval(-4, -2))
        self.assertIsNone(contract(Interval(-1, 1), Interval(2, 3), Interval(-1, 1)))
        self.assertIsNone(contract(Interval(-4, 4), Interval(2, 3), Interval(0, 0)))
        self.assertEqual(contract(Interval(-4, 4), Interval(0, 0), Interval(0, 0)), Interval(-4, 4))

    def test_rectangular_validated_extensions_contract_all_rows(self):
        x, y = sp.symbols('x y', real=True)
        box = box_intervals({'x': (-2, 2), 'y': (-2, 2)})
        f = lambda db: [box_intervals(db)['x'] - Interval.point(1)]
        j = lambda db: [[Interval.point(1), Interval.point(0)]]
        result = _gauss_seidel([x-1], [x, y], box, 'Symbolic Differentiation', 80, j, f)
        self.assertEqual(result['x'], Interval.point(1))
        self.assertEqual(result['y'], box['y'])
        f = lambda db: [Interval.point(0), Interval.point(1)]
        j = lambda db: [[Interval.point(1)], [Interval.point(0)]]
        self.assertIsNone(_gauss_seidel([x, sp.Integer(1)], [x], {'x': box['x']},
                                      'Symbolic Differentiation', 80, j, f))

    def setUp(self):
        self.x, self.y = sp.symbols('x y', real=True)
        capture = contextlib.redirect_stdout(io.StringIO())
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def solve(self, equations, variables=None, bounds=None, **options):
        return solve_certified_system(equations, variables or [self.x], bounds or {'x': (-2, 2)},
            max_seconds=10, max_iterations=options.pop('max_iterations', 8),
            max_subdivisions=options.pop('max_subdivisions', 8), hard_timeout=False, **options)

    def test_square_root_requires_validated_uniqueness(self):
        r = self.solve([self.x**2-2], bounds={'x': (1, 2)})
        self.assertEqual(r['status'], 'COMPLETE')
        self.assertEqual(r['U'], [])
        self.assertEqual(len(r['R']), 1)
        record = r['R'][0]
        self.assertEqual(record['existence_certificate']['kind'], 'KRAWCZYK_INCLUSION')
        self.assertLess(Fraction(record['existence_certificate']['contraction_norm']), 1)
        self.assertEqual(record['uniqueness_scope'], 'full_box')

    def test_inconsistent_equations_never_certify_subsystem(self):
        r = self.solve([self.x, self.x-1])
        self.assertEqual((r['status'], r['R'], r['U']), ('COMPLETE', [], []))

    def test_overdetermined_omitted_equations_need_exact_proofs(self):
        x = self.x
        r = self.solve([x*x-2, x*(x*x-2)], bounds={'x': (1, 2)})
        self.assertEqual(r['status'], 'COMPLETE')
        proofs = r['R'][0]['existence_certificate']['omitted_equation_proofs']
        self.assertEqual(proofs[0]['kind'], 'EXACT_POLYNOMIAL_IDENTITY')

    def test_nearby_but_incompatible_equation_is_not_a_common_root(self):
        x = self.x
        r = self.solve([x*x-2, x*x-2+sp.Rational(1, 10**30)], bounds={'x': (1, 2)}, max_subdivisions=0)
        self.assertFalse(any(row.get('unique') for row in r['R']))
        self.assertTrue(r['U'] or not r['R'])

    def test_exact_slice_does_not_remove_unsliced_solution_curve(self):
        r = self.solve([self.x-self.y], [self.x, self.y], {'x': (-1, 1), 'y': (-1, 1)}, max_subdivisions=0)
        self.assertEqual(r['status'], 'INCOMPLETE')
        self.assertTrue(r['U'])
        self.assertTrue(any(row['uniqueness_scope'] == 'parameter_slice' for row in r['R']))
        self.assertTrue(all(not row['unique'] for row in r['R']))
        self.assertEqual(r['U'][0]['box'], {'x': ['-1', '1'], 'y': ['-1', '1']})

    def test_singular_exact_witness_has_no_uniqueness_region(self):
        r = self.solve([self.x**2], max_subdivisions=0)
        self.assertEqual(r['status'], 'INCOMPLETE')
        self.assertEqual(r['R'][0]['box'], {'x': ['0', '0']})
        self.assertIsNone(r['R'][0]['uniqueness_box'])
        self.assertTrue(r['U'])

    def test_point_domain_can_be_covered_by_exact_witness(self):
        r = self.solve([self.x**2], bounds={'x': (0, 0)})
        self.assertEqual(r['status'], 'COMPLETE')
        self.assertFalse(r['R'][0]['unique'])

    def test_crossing_axes_keep_unresolved_coverage(self):
        r = self.solve([self.x*self.y], [self.x, self.y], {'x': (-10, 10), 'y': (-10, 10)}, max_subdivisions=4)
        self.assertEqual(r['status'], 'INCOMPLETE')
        self.assertTrue(r['U'])
        for point in [(0, 0), (0, 9), (-7, 0)]:
            covers = r['R'] + r['U']
            self.assertTrue(any(all(Fraction(row['box'][name][0]) <= value <= Fraction(row['box'][name][1])
                                    for name, value in zip(['x', 'y'], point)) for row in covers))

    def test_timeout_preserves_initial_domain(self):
        with patch('Apply_Interval_Newton_Method.certified_system.checkpoint',
                   side_effect=BudgetExceeded({'reason': 'test deadline'})):
            r = self.solve([self.x**2-2])
        self.assertEqual(r['status'], 'INCOMPLETE')
        self.assertEqual(r['U'][0]['box'], {'x': ['-2', '2']})

    def test_invalid_input_and_precision_limit(self):
        for options in [dict(tolerance=0), dict(precision_limit=20), dict(max_iterations=0),
                        dict(function_extension=lambda box: [Interval.point(0)])]:
            r = self.solve([self.x], **options)
            self.assertEqual(r['status'], 'INVALID_INPUT')
        r = solve_certified_system([self.x], [self.x], {'x': (-1, 1)}, max_seconds=0)
        self.assertEqual(r['status'], 'INVALID_INPUT')

    def test_validated_extension_interface_for_square_system(self):
        f = lambda box: [box_intervals(box)['x']-Interval.point(1)]
        j = lambda box: [[Interval.point(1)]]
        r = self.solve([self.x-1], function_extension=f, jacobian_extension=j)
        self.assertEqual(r['status'], 'COMPLETE')
        self.assertEqual(r['R'][0]['box'], {'x': ['1', '1']})

    def test_unsupported_operation_retains_unknown(self):
        r = self.solve([sp.gamma(self.x)])
        self.assertEqual(r['status'], 'INCOMPLETE')
        self.assertTrue(r['U'])

    def test_safe_difference_keeps_both_uncovered_sides(self):
        pieces = safe_box_difference(box_intervals({'x': (-2, 2)}), box_intervals({'x': (-1, 1)}))
        self.assertEqual([(p['x'].lo, p['x'].hi) for p in pieces], [(-2, -1), (1, 2)])
        box = box_intervals({'x': (-1, 1), 'y': (-1, 1)})
        self.assertEqual(safe_box_difference(box, box_intervals({'x': (0, 0), 'y': (-1, 1)})), [box])

    def test_two_roots_are_not_lost_by_covered_region_subtraction(self):
        r = self.solve([self.x**2-1], max_subdivisions=32)
        for point in [-1, 1]:
            self.assertTrue(any(Fraction(row['box']['x'][0]) <= point <= Fraction(row['box']['x'][1])
                                for row in r['R']+r['U']))

    def test_derivative_backends_give_consistent_square_certificates(self):
        for method in ['Symbolic Differentiation', 'Forward Mode AD', 'Reverse Mode AD']:
            with self.subTest(method=method):
                r = self.solve([self.x-1], differentiation_method=method)
                self.assertEqual(r['status'], 'COMPLETE')
                self.assertEqual(r['R'][0]['B'], {'x': ['1', '1']})
                self.assertEqual(r['R'][0]['W'], r['R'][0]['uniqueness_box'])

    def test_supervised_timeout_retains_all_unreturned_coverage(self):
        r = solve_certified_system([self.x*self.y], [self.x, self.y],
            {'x': (-10, 10), 'y': (-10, 10)}, max_seconds=0.001)
        self.assertEqual(r['status'], 'INCOMPLETE')
        self.assertEqual(r['U'][0]['box'], {'x': ['-10', '10'], 'y': ['-10', '10']})


if __name__ == '__main__':
    unittest.main()
