"""Live-upgrade regressions for retained Streamlit dependency modules."""
import importlib
import unittest
from unittest.mock import patch

from UI.newton_backend import load_newton_backend


class NewtonBackendTests(unittest.TestCase):
    def test_missing_exception_in_retained_module_is_repaired_before_execution(self):
        boundaries = importlib.import_module('Apply_Interval_Newton_Method.boundary_equations')
        del boundaries.ParameterFamilyLimit
        verifier = load_newton_backend()
        local = importlib.import_module('Apply_Interval_Newton_Method.local_coverage')
        self.assertIs(local.ParameterFamilyLimit, boundaries.ParameterFamilyLimit)
        from PythonToComputationGraph import build_computation_graph
        from CriticalOperationDetection import identify_critical_operations
        from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton
        graph = build_computation_graph('def f(a,b):\n return a % b', {'a':-2,'b':3}, 'f')
        domains = {'a':(-10,10),'b':(-10,10)}
        result = verifier(identify_critical_operations(graph),graph,domains,
                          roots_only=True,max_seconds=5,max_subdivisions=16)
        self.assertTrue(candidates_from_newton(result,domains)['b']['intervals'])

    def test_stale_exception_identity_in_local_fallback_is_refreshed(self):
        boundaries = importlib.import_module('Apply_Interval_Newton_Method.boundary_equations')
        local = importlib.import_module('Apply_Interval_Newton_Method.local_coverage')
        local.ParameterFamilyLimit = type('OldParameterFamilyLimit',(ValueError,),{})
        load_newton_backend()
        self.assertIs(local.ParameterFamilyLimit, boundaries.ParameterFamilyLimit)

    def test_consistent_backend_is_not_reloaded(self):
        verifier = load_newton_backend()
        with patch('UI.newton_backend.importlib.reload',side_effect=AssertionError('No reload needed')):
            self.assertIs(load_newton_backend(),verifier)
