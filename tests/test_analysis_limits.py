import inspect
import unittest
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SUBDIVISIONS
from ExecutionTracing.runtime import RuntimeLimits
from Verify.verification import verify_candidate_intervals
from Apply_Interval_Newton_Method.interval_newton import apply_interval_newton
from Apply_Interval_Newton_Method.root_isolation import isolate_boundary_roots


class AnalysisLimitTests(unittest.TestCase):
    def test_analysis_stages_share_high_finite_defaults(self):
        self.assertEqual(RuntimeLimits().seconds, 3600)
        for function, parameter in ((verify_candidate_intervals, 'seconds'),
                                    (apply_interval_newton, 'max_seconds'),
                                    (isolate_boundary_roots, 'max_seconds')):
            defaults = inspect.signature(function).parameters
            self.assertEqual(defaults[parameter].default, ANALYSIS_SECONDS)
            self.assertEqual(defaults['max_subdivisions'].default, MAX_SUBDIVISIONS)
