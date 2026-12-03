from fractions import Fraction
import unittest
from unittest.mock import patch

import sympy as sp

from ExecutionTracing.runtime import Interval
from Apply_Interval_Newton_Method.derivatives import prepare_derivative
from Apply_Interval_Newton_Method import interval_newton, apply_interval_newton
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton


class IntervalADTests(unittest.TestCase):
    def test_primitive_rules_enclose_analytical_point_derivatives(self):
        x = sp.Symbol('x', real=True)
        expressions = [x**3+2*x, x*x*x, 1/x, x**sp.Rational(1, 2), x**x,
                       sp.sin(x), sp.cos(x), sp.tan(x), sp.exp(x), sp.log(x),
                       sp.asin(x), sp.acos(x), sp.atan(x), sp.sinh(x), sp.cosh(x), sp.tanh(x),
                       sp.Abs(x), sp.Integer(7)]
        for expression in expressions:
            expected = sp.diff(expression, x).subs(x, sp.Rational(1, 2)).evalf(40)
            for method in ('Forward Mode AD', 'Reverse Mode AD'):
                with self.subTest(expression=expression, method=method):
                    _, derivative = prepare_derivative(expression, x, method)
                    result = derivative(Interval(Fraction(2, 5), Fraction(3, 5)))
                    self.assertLessEqual(sp.Rational(result.lo), expected)
                    self.assertGreaterEqual(sp.Rational(result.hi), expected)

    def test_ad_root_search_and_safe_intervals_never_call_symbolic_diff(self):
        graph = build_computation_graph('def f(x):\n return 1/(x*x-1)', {'x': 2}, 'f')
        records = identify_critical_operations(graph)
        domains = {'x': (-3, 3)}
        for method in ('Forward Mode AD', 'Reverse Mode AD'):
            with patch.object(sp, 'diff', side_effect=AssertionError('AD must not call symbolic differentiation')):
                result = apply_interval_newton(records, graph, domains, roots_only=True, differentiation_method=method)
                self.assertTrue(result['search_complete'])
                self.assertEqual(len(result['boundary_searches'][0]['roots']), 2)
                self.assertTrue(all(check['differentiation_method'] == method for check in result['newton_checks']))
                candidates = candidates_from_newton(result, domains)
                safe = apply_interval_newton(records, graph, domains, candidate_intervals=candidates,
                                             differentiation_method=method)
                self.assertEqual(safe['status'], 'VERIFIED')
                self.assertEqual(len(safe['verified_intervals']['x']['intervals']), 3)

    def test_shared_expression_accumulates_both_paths(self):
        x = sp.Symbol('x', real=True)
        shared = sp.sin(x)
        expression = shared**2+shared
        for method in ('Forward Mode AD', 'Reverse Mode AD'):
            _, derivative = prepare_derivative(expression, x, method)
            result = derivative(Interval.point(0))
            self.assertLessEqual(result.lo, 1)
            self.assertGreaterEqual(result.hi, 1)

    def test_piecewise_and_abs_refuse_unestablished_smoothness(self):
        x = sp.Symbol('x', real=True)
        expression = sp.Piecewise((-x-3, x < -2), (x+1, True))
        for method in ('Forward Mode AD', 'Reverse Mode AD'):
            for function in (sp.Abs(x), 1/x):
                result = interval_newton(function, x, (-1, 1), differentiation_method=method)
                self.assertEqual(result['status'], 'UNRESOLVED')
            result = interval_newton(expression, x, (-4, '-2.1'), differentiation_method=method)
            self.assertEqual(result['status'], 'VERIFIED_ROOT')
            self.assertEqual(result['exact_bounds'], ['-3', '-3'])
            result = interval_newton(expression, x, (-4, 4), differentiation_method=method)
            self.assertEqual(result['status'], 'UNRESOLVED')

    def test_invalid_method_rejected(self):
        x = sp.Symbol('x', real=True)
        with self.assertRaises(ValueError):
            interval_newton(x, x, (-1, 1), differentiation_method='Unknown')
