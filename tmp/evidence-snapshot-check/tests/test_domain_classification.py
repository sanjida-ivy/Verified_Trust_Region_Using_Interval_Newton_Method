"""Known invalid candidates are excluded without subdivision or root search."""
import unittest
from unittest.mock import patch
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method import apply_interval_newton
from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton
from Apply_Interval_Newton_Method.verification import verify_intervals


class DomainClassificationTests(unittest.TestCase):
    def test_sqrt_negative_excluded_positive_verified_without_newton(self):
        for expression in ('x', 'x - 1'):
            with self.subTest(expression=expression):
                source = f'import math\ndef f(x):\n return math.sqrt({expression})'
                graph = build_computation_graph(source, {'x': 16}, 'f')
                records = identify_critical_operations(graph)
                domains = {'x': (-20, 20)}
                roots = apply_interval_newton(records, graph, domains, roots_only=True)
                candidates = candidates_from_newton(roots, domains)
                with patch('Apply_Interval_Newton_Method.verification.isolate_boundary_roots') as search, patch('Apply_Interval_Newton_Method.verification.interval_newton') as newton:
                    result = verify_intervals(records, graph, domains, 1e-6, 1e-8, 50, 0, candidate_intervals=candidates)
                search.assert_not_called()
                newton.assert_not_called()
                self.assertEqual(result['status'], 'VERIFIED')
                self.assertEqual(result['unresolved']['x'], [])
                self.assertEqual(len(result['excluded_domains']['x']), 1)
                self.assertEqual(len(result['verified_intervals']['x']['intervals']), 1)

    def test_invalid_midpoint_does_not_exclude_interval_crossing_domain(self):
        graph = build_computation_graph('import math\ndef f(x):\n return math.sqrt(x)', {'x': 1}, 'f')
        result = verify_intervals([], graph, {'x': (-4, 1)}, 1e-6, 1e-8, 50, 0,
                                  candidate_intervals={'x': {'intervals': [{'lower': -4, 'upper': 1}]}})
        self.assertTrue(result['unresolved']['x'])
        self.assertEqual(result['excluded_domains']['x'], [])

    def test_different_branch_is_not_falsely_excluded(self):
        source = 'import math\ndef f(x):\n if x > 0:\n  return math.sqrt(x)\n return x*x'
        graph = build_computation_graph(source, {'x': 1}, 'f')
        result = verify_intervals([], graph, {'x': (-4, 1)}, 1e-6, 1e-8, 50, 0,
                                  candidate_intervals={'x': {'intervals': [{'lower': -4, 'upper': -1}]}})
        self.assertEqual(result['status'], 'VERIFIED')
        self.assertEqual(result['excluded_domains']['x'], [])
