"""Regressions for literal loop guards and nested min/max boundaries."""
import unittest
from unittest.mock import MagicMock, patch
import sympy as sp

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method import apply_interval_newton, interval_newton
from Apply_Interval_Newton_Method import isolate_boundary_roots
from Apply_Interval_Newton_Method.derivatives import prepare_derivative
from Apply_Interval_Newton_Method.interval_newton import evaluate
from ExecutionTracing.runtime import Interval
from Find_Cont_Diff_Interval import candidates_from_newton


SOURCE = '''import math
def conditional_sine(x, p):
    while True:
        c = math.sin(x) - p
        if c > 0:
            y = 1/c + min(3, 2*c)
        else:
            y = abs(c)
        if y > 3.3:
            break
        x += 0.1
    return y
'''
METHODS = ('Symbolic Differentiation', 'Forward Mode AD', 'Reverse Mode AD')


class ConditionalSineNewtonTests(unittest.TestCase):
    def test_input_truth_test_is_still_detected(self):
        graph = build_computation_graph('def f(x):\n if x:\n  return x\n return 0', {'x': 2}, 'f')
        records = identify_critical_operations(graph)
        self.assertTrue(any(record['operation'] == 'truth test' for record in records))

    def test_incomplete_candidates_are_not_reported_as_empty_domain(self):
        from UI import newton_results
        ui = MagicMock()
        with patch.object(newton_results, 'st', ui):
            newton_results.render_newton_results({
                'mode': 'differentiable_intervals',
                'verified_intervals': {'x': {'intervals': [],
                    'reason': 'Boundary analysis is incomplete or non-isolated.'}}})
        self.assertIn('analysis is incomplete', ui.info.call_args.args[0])

    def test_nominal_loop_boundaries_and_newton_candidates(self):
        graph = build_computation_graph(SOURCE, {'x': 2., 'p': .5}, 'conditional_sine')
        records = identify_critical_operations(graph)
        self.assertFalse(any(record['operation'] == 'truth test' for record in records))
        self.assertEqual(len([r for r in records if r['operation'] == '/']), 2)
        domains = {'x': (1.95, 2.05), 'p': (.45, .55)}
        for method in METHODS:
            with self.subTest(method=method):
                result = apply_interval_newton(records, graph, domains, roots_only=True,
                                               differentiation_method=method)
                self.assertTrue(result['search_complete'], result['boundary_searches'])
                self.assertTrue(any(search['roots'] for search in result['boundary_searches']))
                candidates = candidates_from_newton(result, domains)
                self.assertTrue(all(group['intervals'] for group in candidates.values()))

    def test_min_max_derivatives_require_strict_selection(self):
        x = sp.Symbol('x', real=True)
        for method in METHODS:
            for expression, expected in ((sp.Min(3, 2*x), 2), (sp.Max(3, 2*x), 0)):
                with self.subTest(method=method, expression=expression):
                    _, slope = prepare_derivative(expression, x, method)
                    result = slope(Interval(0, 1))
                    self.assertLessEqual(result.lo, expected)
                    self.assertGreaterEqual(result.hi, expected)
                    for bounds in ((1, 2), (1, sp.Rational(3, 2))):
                        with self.assertRaises(ValueError):
                            slope(Interval(*bounds))

    def test_nested_min_root_and_selection_crossing(self):
        x = sp.Symbol('x', real=True)
        for method in METHODS:
            result = interval_newton(1/x + sp.Min(3, 2*x) - sp.Rational(33, 10),
                                     x, ('.35', '.4'), differentiation_method=method)
            self.assertTrue(result['root_verified'], result)
            result = interval_newton(sp.Min(3, 2*x)-3, x, (1, 2), differentiation_method=method)
            self.assertFalse(result['root_verified'])
        hull = evaluate(sp.Min(3, 2*x), x, Interval(1, 2), allow_branch_hull=True)
        self.assertEqual((hull.lo, hull.hi), (2, 3))

    def test_poles_do_not_leave_false_possible_zero_regions(self):
        x = sp.Symbol('x', real=True)
        for method in METHODS:
            for expression, expected in ((1/x, 0), ((x-2)/x, 1),
                    (1/x + sp.Min(3, 2*x) - sp.Rational(33, 10), 3)):
                with self.subTest(method=method, expression=expression):
                    result = isolate_boundary_roots(expression, x, (-10, 10),
                                                     differentiation_method=method)
                    self.assertTrue(result['search_complete'], result['unresolved_intervals'])
                    self.assertEqual(len(result['roots']), expected)
                    for root in result['roots']:
                        self.assertTrue(root['denominator_nonzero_verified'])
                        lo, hi = map(sp.Rational, root['exact_bounds'])
                        self.assertFalse(lo <= 0 <= hi)

    def test_numerator_root_at_a_pole_is_not_certified(self):
        x = sp.Symbol('x', real=True)
        for method in METHODS:
            result = isolate_boundary_roots(sp.sin(x)/x, x, (-1, 1),
                                             differentiation_method=method)
            self.assertFalse(result['search_complete'])
            self.assertFalse(result['roots'])
            self.assertFalse(any(check['root_verified'] for check in result['newton_checks']))

    def test_user_domain_keeps_unfinished_boxes_with_finite_search_limits(self):
        graph = build_computation_graph(SOURCE, {'x': 2., 'p': .5}, 'conditional_sine')
        records = identify_critical_operations(graph)
        domains = {'x': (-10, 10), 'p': (-10, 10)}
        result = apply_interval_newton(records, graph, domains, roots_only=True,
                                       differentiation_method='Forward Mode AD',
                                       max_seconds=2, max_subdivisions=64)
        for search in result['boundary_searches']:
            if not search['search_complete']:
                self.assertTrue(search['unresolved_intervals'])
        candidates = candidates_from_newton(result, domains)
        for name,group in candidates.items():
            incomplete=any(not search['search_complete'] for search in result['boundary_searches'] if search['input']==name)
            if incomplete:
                self.assertFalse(group['intervals'])
            else:
                self.assertTrue(group['intervals'])
