"""Nominal-region exclusion tests replacing the retired directional algorithm."""
import contextlib
from fractions import Fraction as F
import io
import unittest
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import interval_boxes_from_roots, certify_differentiable_candidates


class RootExclusionRegionTests(unittest.TestCase):
    def region(self, source, nominal, domains, splits=32):
        with contextlib.redirect_stdout(io.StringIO()):
            graph = build_computation_graph(source, nominal, 'f')
            records = identify_critical_operations(graph)
            common = apply_coupled_boundary_newton(records, graph, domains, hard_timeout=False,
                max_subdivisions=splits, max_seconds=5)
            roots = apply_joint_interval_newton(records, graph, domains, roots_only=True,
                refine_around_nominal=True, max_subdivisions=splits, max_seconds=5, hard_timeout=False)
            candidates = interval_boxes_from_roots(roots, domains, nominal_inputs=nominal)
            checked = certify_differentiable_candidates(graph, candidates, max_subdivisions=splits, max_seconds=5)
        return common, roots, checked

    def test_reciprocal_retains_nominal_side(self):
        for nominal in (1,-1):
            _,_,result = self.region('def f(x):\n return 1/x', {'x': nominal}, {'x':(-2,5)})
            box = list(map(F,result['candidate_boxes'][0]['box']['x']))
            self.assertTrue(box[0] <= nominal <= box[1])
            self.assertTrue(box[0]>0 if nominal>0 else box[1]<0)

    def test_all_individual_boundaries_are_excluded(self):
        common,roots,result = self.region('def f(x):\n return 1/x+1/(x-3)', {'x':1}, {'x':(-2,5)})
        self.assertEqual(common['status'],'NO_ROOT')
        self.assertEqual(len(roots['root_vectors']),2)
        lo,hi = map(F,result['candidate_boxes'][0]['box']['x'])
        self.assertGreater(lo,0)
        self.assertLess(hi,3)

    def test_sine_curve_complement_contains_nominal(self):
        source = 'import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n  return c\n return c+1'
        common,_,result = self.region(source, {'x':2,'p':.5}, {'x':(-10,10),'p':(-10,10)})
        self.assertEqual(common['status'],'VERIFIED_PATCH')
        self.assertTrue(result['candidate_boxes'])
        for item in result['candidate_boxes']:
            self.assertEqual(item['status'],'CERTIFIED')
            for name,value in {'x':F(2),'p':F(1,2)}.items():
                lo,hi=map(F,item['box'][name])
                self.assertTrue(lo<=value<=hi)

    def test_fixed_parameter_stays_fixed(self):
        _,_,result=self.region('def f(x,p):\n return 1/x+p', {'x':1,'p':0}, {'x':(-2,2),'p':(0,0)})
        self.assertEqual(result['candidate_boxes'][0]['box']['p'],['0','0'])

    def test_incomplete_coverage_never_returns_a_region(self):
        _,roots,result=self.region('def f(x):\n return 1/(x*x-1)', {'x':2}, {'x':(-3,3)}, splits=0)
        self.assertTrue(roots['incomplete'])
        self.assertFalse(result['candidate_boxes'])

    def test_initial_domain_is_preserved(self):
        common,roots,result=self.region('def f(x):\n return 1/x', {'x':1}, {'x':(-2,5)})
        for stage in (common,roots,result):
            self.assertEqual(stage['initial_box'],{'x':['-2','5']})
