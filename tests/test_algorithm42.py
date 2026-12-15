"""Algorithm-only button routing and root-preserving enclosure searches."""
import unittest
from unittest.mock import patch
from fractions import Fraction

import sympy as sp

from Apply_Interval_Newton_Method.algorithm42 import solve_algorithm42, contract, parametric_certificate
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from ExecutionTracing.runtime import Interval
from Apply_Interval_Newton_Method.vector_newton import box_intervals


class Algorithm42Tests(unittest.TestCase):
    def setUp(self):
        self.x, self.y = sp.symbols('x y', real=True)

    def solve(self, equations, **options):
        return solve_algorithm42(equations, [self.x], {'x': (-2, 2)},
            max_seconds=5, hard_timeout=False, **options)

    def test_linear_root_uses_verified_case_a_without_extra_methods(self):
        with patch('Apply_Interval_Newton_Method.certified_system._square_krawczyk', side_effect=AssertionError), \
             patch('Apply_Interval_Newton_Method.certified_system._exact_witness', side_effect=AssertionError), \
             patch('Apply_Interval_Newton_Method.certified_system.boundary_newton_box', side_effect=AssertionError):
            result = self.solve([self.x-1])
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertEqual(result['R'][0]['box'], {'x': ['1', '1']})
        self.assertTrue(result['R'][0]['root_verified'])
        self.assertEqual(len(result['certified_boxes']), 1)
        self.assertEqual({step['operator'] for check in result['newton_checks'] for step in check['history']},
                         {'INTERVAL_NEWTON'})

    def test_inconsistent_rows_are_excluded(self):
        result = self.solve([self.x, self.x-1])
        self.assertEqual((result['status'], result['R'], result['U']), ('COMPLETE', [], []))

    def test_rectangular_solution_set_is_accepted_by_width(self):
        result = solve_algorithm42([self.x-self.y], [self.x, self.y],
            {'x': (-1, 1), 'y': (-1, 1)}, tolerance=1, max_subdivisions=20,
            max_seconds=5, hard_timeout=False)
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertTrue(result['R'])
        self.assertTrue(all(not row['root_verified'] for row in result['R']))
        self.assertTrue(all(max(box_intervals(row['box'])[k].width for k in ('x', 'y')) <= 1 for row in result['R']))

    def test_singular_two_root_search_keeps_both_roots(self):
        result = self.solve([self.x**2-1], max_subdivisions=16)
        for root in (-1, 1):
            self.assertTrue(any(box_intervals(row['box'])['x'].lo <= root <= box_intervals(row['box'])['x'].hi
                                for row in result['R'] + result['U']))

    def test_widest_axis_bisection_and_budget(self):
        result = solve_algorithm42([sp.Integer(0)], [self.x, self.y],
            {'x': (-1, 1), 'y': (-10, 10)}, max_subdivisions=1,
            max_seconds=5, hard_timeout=False)
        self.assertEqual(result['newton_checks'][0]['split_variable'], 'y')
        self.assertEqual(result['status'], 'INCOMPLETE')
        self.assertEqual(len(result['U']), 2)

    def test_zero_pivot_relational_division_contracts(self):
        box, trace = contract([self.x**2-2], [self.x], {'x': Interval(0, 2)},
                              'Symbolic Differentiation', 80, 2)
        self.assertGreater(box['x'].lo, 0)
        self.assertEqual(trace['midpoint'], {'x': '1'})
        self.assertEqual(trace['case'], 'B')
        self.assertEqual(len(trace['augmented_jacobian']), 2)

    def test_case_a_inverse_and_image_match_exact_arithmetic(self):
        box, trace = contract([self.x**2-2], [self.x], {'x': Interval(1, 2)},
                              'Symbolic Differentiation', 80, 5)
        self.assertEqual(trace['case'], 'A')
        self.assertEqual(trace['inverse_enclosure'], [[['1/4', '1/2']]])
        self.assertEqual(box['x'], Interval(Fraction(11, 8), Fraction(23, 16)))
        self.assertTrue(trace['unique_verified'])

    def test_case_a_does_not_clip_image_before_inclusion_test(self):
        box, trace = contract([self.x-3], [self.x], {'x': Interval(-2, 2)},
                              'Symbolic Differentiation', 80, 5)
        self.assertIsNone(box)
        self.assertEqual(trace['newton_box'], {'x': ['3', '3']})
        self.assertFalse(trace['interior_inclusion'])

    def test_augmented_preconditioner_satisfies_penrose_identities(self):
        x, y = self.x, self.y
        for equations in ([x+y, x-y, 2*x], [x+y], [x+y, 2*x+2*y]):
            with self.subTest(equations=equations):
                box, trace = contract(equations, [x, y], {'x': Interval(-1, 1), 'y': Interval(-1, 1)},
                                      'Symbolic Differentiation', 80, 4)
                self.assertEqual(trace['case'], 'B')
                midpoint = sp.Matrix([[sp.Rational(v) for v in row] for row in trace['midpoint_jacobian']])
                pseudo = sp.Matrix([[sp.Rational(v[0]) for v in row] for row in trace['preconditioner']])
                self.assertEqual(midpoint*pseudo*midpoint, midpoint)
                self.assertEqual(pseudo*midpoint*pseudo, pseudo)
                self.assertEqual(midpoint*pseudo, (midpoint*pseudo).T)
                self.assertEqual(pseudo*midpoint, (pseudo*midpoint).T)
                self.assertEqual(trace['augmented_jacobian'][:len(equations)], trace['jacobian'])
                self.assertEqual(len(trace['augmented_jacobian']), len(equations)+2)
                self.assertFalse(trace['unique_verified'])
                self.assertTrue(all(span.contains_zero() for span in box.values()))

    def test_original_rows_exclude_inconsistency_hidden_by_pseudoinverse(self):
        # C=[1/2,1/2] gives only d=0 at c=1/2, hiding the residual mismatch.
        box, trace = contract([self.x, self.x-1], [self.x], {'x': Interval(-2, 2)},
                              'Symbolic Differentiation', 80, 5)
        self.assertIsNone(box)
        self.assertEqual(trace['case'], 'B')
        self.assertEqual(trace['preconditioner'], [[['1/2', '1/2'], ['1/2', '1/2']]])

    def test_case_b_never_certifies_an_interior_correction(self):
        result = self.solve([self.x-1, 2*self.x-2])
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertEqual(result['R'][0]['box'], {'x': ['1', '1']})
        self.assertFalse(result['R'][0]['root_verified'])

    def test_rho_controls_continue_versus_bisection_on_updated_box(self):
        x = self.x
        def fake_contract(equations, variables, box, *args):
            span = box['x']
            updated = {'x': Interval(span.mid-span.width*Fraction(3, 8), span.mid+span.width*Fraction(3, 8))}
            return updated, dict(unique_verified=False, case='B')
        with patch('Apply_Interval_Newton_Method.algorithm42.contract', side_effect=fake_contract):
            split = self.solve([sp.Integer(0)], contraction_factor=0.5, max_subdivisions=1)
            repeat = self.solve([sp.Integer(0)], contraction_factor=0.8, max_iterations=2, max_subdivisions=1)
        self.assertEqual(split['newton_checks'][0]['disposition'], 'SUBDIVIDED')
        self.assertEqual(split['newton_checks'][1]['initial_box'], {'x': ['-3/2', '0']})
        self.assertEqual(repeat['subdivisions'], 0)
        self.assertEqual(len(repeat['newton_checks'][0]['history']), 2)
        self.assertEqual(repeat['status'], 'INCOMPLETE')

    def test_invalid_rho_and_sweep_limits(self):
        for options in (dict(contraction_factor=0), dict(contraction_factor=1),
                        dict(contraction_factor=float('nan')), dict(max_sweeps=0)):
            self.assertEqual(self.solve([self.x], **options)['status'], 'INVALID_INPUT')

    def test_derivative_backends_agree_for_both_cases(self):
        for method in ('Symbolic Differentiation', 'Forward Mode AD', 'Reverse Mode AD'):
            for equations in ([self.x-1], [self.x-1, 2*self.x-2]):
                with self.subTest(method=method, equations=equations):
                    result = self.solve(equations, differentiation_method=method)
                    self.assertEqual(result['status'], 'COMPLETE')
                    self.assertEqual(result['R'][0]['box'], {'x': ['1', '1']})
                    self.assertEqual(result['R'][0]['root_verified'], len(equations) == 1)

    def test_nonlinear_case_a_contains_exact_irrational_root(self):
        result = solve_algorithm42([self.x**2-2], [self.x], {'x': (1, 2)}, hard_timeout=False)
        span = box_intervals(result['R'][0]['box'])['x']
        self.assertLessEqual(span.lo**2, 2)
        self.assertGreaterEqual(span.hi**2, 2)
        self.assertTrue(result['R'][0]['unique'])

    def test_three_variable_verified_inverse_route(self):
        x, y = self.x, self.y
        z = sp.Symbol('z', real=True)
        result = solve_algorithm42([2*x+y-1, x+3*y+z, y+2*z-3], [x, y, z],
            {'x': (-4, 4), 'y': (-4, 4), 'z': (-4, 4)}, hard_timeout=False)
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertTrue(result['R'][0]['unique'])
        self.assertEqual(result['R'][0]['box'], {'x': ['1', '1'], 'y': ['-1', '-1'], 'z': ['2', '2']})

    def test_crossing_solution_set_keeps_all_sampled_root_points(self):
        result = solve_algorithm42([self.x*self.y], [self.x, self.y],
            {'x': (-2, 2), 'y': (-2, 2)}, tolerance=0.1,
            max_subdivisions=12, max_seconds=5, hard_timeout=False)
        boxes = [box_intervals(row['box']) for row in result['R'] + result['U']]
        for value in (Fraction(-2), Fraction(-1, 3), Fraction(0), Fraction(7, 4), Fraction(2)):
            for point in ({'x': value, 'y': 0}, {'x': 0, 'y': value}):
                self.assertTrue(any(all(box[name].lo <= coordinate <= box[name].hi
                                        for name, coordinate in point.items()) for box in boxes))
        self.assertFalse(any(row['root_verified'] for row in result['R']))

    def test_button_selects_algorithm_only(self):
        with patch('Apply_Interval_Newton_Method.generalized_framework.apply_recorded_system',
                   return_value=dict(R=[], U=[], status='COMPLETE')) as search:
            apply_generalized_interval_newton([], {'nominal_inputs': {}}, {})
        self.assertTrue(search.call_args.kwargs['algorithm_only'])

    def test_division_line_is_verified_without_subdivision(self):
        result = solve_algorithm42([self.y], [self.x, self.y],
            {'x': (-10, 10), 'y': (-10, 10)}, max_subdivisions=0, hard_timeout=False)
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertEqual(result['subdivisions'], 0)
        self.assertEqual(result['R_iso'], [])
        self.assertEqual(result['R_cand'], [])
        record = result['R_man'][0]
        self.assertEqual(record['box'], {'x': ['-10', '10'], 'y': ['0', '0']})
        self.assertEqual(record['dependent_variables'], ['y'])
        self.assertEqual(record['parameter_variables'], ['x'])
        self.assertTrue(record['root_verified'])
        self.assertFalse(record['unique'])
        self.assertEqual(record['existence_certificate']['contraction_norm'], '0')

    def test_sine_graph_uses_entire_parameter_interval_for_all_backends(self):
        for method in ('Symbolic Differentiation', 'Forward Mode AD', 'Reverse Mode AD'):
            with self.subTest(method=method):
                result = solve_algorithm42([sp.sin(self.x)-self.y], [self.x, self.y],
                    {'x': (-10, 10), 'y': (-10, 10)}, max_subdivisions=0,
                    differentiation_method=method, hard_timeout=False)
                self.assertEqual(result['status'], 'COMPLETE')
                record = result['R_man'][0]
                certificate = record['existence_certificate']
                self.assertEqual(certificate['parameter_box'], {'x': ['-10', '10']})
                self.assertEqual(certificate['partial_residual'], [['-1', '1']])
                self.assertEqual(certificate['image'], {'y': ['-1', '1']})
                span = box_intervals(record['box'])['y']
                self.assertLessEqual(span.lo, -1)
                self.assertGreaterEqual(span.hi, 1)

    def test_midpoint_slice_does_not_certify_whole_parameter_box(self):
        # y=x**2 has a solution at x=0, but not inside Y for x=2.
        result = solve_algorithm42([self.y-self.x**2], [self.x, self.y],
            {'x': (-2, 2), 'y': (-1, 1)}, max_subdivisions=0, hard_timeout=False)
        self.assertEqual(result['R_man'], [])
        self.assertEqual(result['status'], 'INCOMPLETE')

    def test_strict_inclusion_rejects_graph_touching_dependent_faces(self):
        certificate, attempts = parametric_certificate([self.x-self.y], [self.x, self.y],
            {'x': Interval(-1, 1), 'y': Interval(-1, 1)}, 'Symbolic Differentiation', 80)
        self.assertIsNone(certificate)
        self.assertEqual(len(attempts), 2)
        self.assertTrue(all(not a['verified'] for a in attempts))

    def test_singular_crossing_cannot_get_initial_manifold_certificate(self):
        result = solve_algorithm42([self.x*self.y], [self.x, self.y],
            {'x': (-2, 2), 'y': (-2, 2)}, max_subdivisions=0, hard_timeout=False)
        self.assertEqual(result['R_man'], [])
        self.assertEqual(result['status'], 'INCOMPLETE')

    def test_multiple_dependent_coordinates_and_parameter_are_certified(self):
        z = sp.Symbol('z', real=True)
        result = solve_algorithm42([self.x-z, self.y-2*z], [self.x, self.y, z],
            {'x': (-3, 3), 'y': (-3, 3), 'z': (-1, 1)},
            max_subdivisions=0, hard_timeout=False)
        self.assertEqual(result['status'], 'COMPLETE')
        record = result['R_man'][0]
        self.assertEqual(record['dependent_variables'], ['x', 'y'])
        self.assertEqual(record['parameter_variables'], ['z'])
        certificate = record['existence_certificate']
        self.assertTrue(certificate['interior_inclusion'])
        self.assertEqual(certificate['contraction_norm'], '0')

    def test_manifold_worker_preserves_certificate_and_separate_sets(self):
        result = solve_algorithm42([self.y], [self.x, self.y],
            {'x': (-2, 2), 'y': (-2, 2)}, max_seconds=10)
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertEqual(len(result['R_man']), 1)
        self.assertEqual(result['R_man'], result['certified_boxes'])
        self.assertEqual(result['R_man'][0]['existence_certificate']['kind'], 'PARAMETRIC_KRAWCZYK')

    def test_manifold_ui_does_not_label_it_unique_isolated_root(self):
        from UI.simultaneous_results import render_simultaneous_results
        result = solve_algorithm42([self.y], [self.x, self.y],
            {'x': (-2, 2), 'y': (-2, 2)}, hard_timeout=False)
        result['newton_checks'] = []
        with patch('UI.simultaneous_results.st') as ui:
            render_simultaneous_results(result)
        captions = [call.args[0] for call in ui.caption.call_args_list]
        self.assertTrue(any('Verified unique roots: 0' in text and 'Verified manifold enclosures: 1' in text
                            for text in captions))
        self.assertTrue(any('Parametric inclusion certificate' in call.args[0]
                            for call in ui.expander.call_args_list))

    def test_candidate_results_render_without_certificate_controls(self):
        from UI.simultaneous_results import render_simultaneous_results
        with patch('UI.simultaneous_results.st') as ui:
            render_simultaneous_results(dict(algorithm='4.2', status='COMPLETE',
                variables=['x'], equations=['x-1'], U=[],
                R=[dict(box={'x': ['1', '1']}, reason='Width tolerance reached.')]))
        self.assertTrue(any('Root enclosures' in call.args[0] for call in ui.markdown.call_args_list))
        ui.expander.assert_not_called()


if __name__ == '__main__':
    unittest.main()
