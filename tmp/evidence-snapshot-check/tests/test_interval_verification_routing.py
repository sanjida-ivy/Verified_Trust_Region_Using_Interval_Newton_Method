"""Candidate verification uses stored root results without repeating root search."""
import unittest
from unittest.mock import patch

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method import apply_interval_newton
from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton
from Apply_Interval_Newton_Method.verification import verify_intervals, verify_execution


class IntervalVerificationRoutingTests(unittest.TestCase):
    def test_verify_stored_root_candidates_without_new_root_search(self):
        graph = build_computation_graph('def f(x):\n return 1/x', {'x': 1}, 'f')
        records = identify_critical_operations(graph)
        domains = {'x': (-2, 2)}
        roots = apply_interval_newton(records, graph, domains, roots_only=True)
        candidates = candidates_from_newton(roots, domains)
        with patch('Apply_Interval_Newton_Method.verification.isolate_boundary_roots') as search:
            result = verify_intervals(records, graph, domains, 1e-6, 1e-8, 50, 256,
                                      candidate_intervals=candidates)
        search.assert_not_called()
        self.assertEqual(result['status'], 'VERIFIED')
        self.assertEqual(len(result['verified_intervals']['x']['intervals']), 2)

    def test_interval_package_exports_root_conversion_and_path_paving(self):
        import Find_Cont_Diff_Interval as intervals
        self.assertEqual(intervals.__all__, ['candidates_from_newton', 'find_nominal_path_region'])
        self.assertIs(intervals.candidates_from_newton, candidates_from_newton)
        self.assertFalse(hasattr(intervals, 'verify_intervals'))
