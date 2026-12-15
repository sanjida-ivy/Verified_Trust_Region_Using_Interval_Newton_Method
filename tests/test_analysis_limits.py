import inspect
import unittest
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SUBDIVISIONS
from ExecutionTracing.runtime import RuntimeLimits
from Verify.verification import verify_candidate_intervals
from Apply_Interval_Newton_Method.interval_newton import apply_interval_newton
from Apply_Interval_Newton_Method.root_isolation import isolate_boundary_roots
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from ExecutionTracing.analysis_limits import (
    NEWTON_SEARCH_SECONDS, NEWTON_SEARCH_SUBDIVISIONS, NEWTON_SEARCH_ITERATIONS, NEWTON_SEARCH_SWEEPS,
)


class AnalysisLimitTests(unittest.TestCase):
    def test_step4_uses_extended_limits_without_changing_tolerance(self):
        defaults = inspect.signature(apply_generalized_interval_newton).parameters
        for name, value in (('max_seconds', NEWTON_SEARCH_SECONDS),
                            ('max_subdivisions', NEWTON_SEARCH_SUBDIVISIONS),
                            ('max_iterations', NEWTON_SEARCH_ITERATIONS),
                            ('max_sweeps', NEWTON_SEARCH_SWEEPS), ('tolerance', 1e-8)):
            self.assertEqual(defaults[name].default, value)

    def test_analysis_stages_share_high_finite_defaults(self):
        self.assertEqual(RuntimeLimits().seconds, 3600)
        for function, parameter in ((verify_candidate_intervals, 'seconds'),
                                    (apply_interval_newton, 'max_seconds'),
                                    (isolate_boundary_roots, 'max_seconds')):
            defaults = inspect.signature(function).parameters
            self.assertEqual(defaults[parameter].default, ANALYSIS_SECONDS)
            self.assertEqual(defaults['max_subdivisions'].default, MAX_SUBDIVISIONS)
