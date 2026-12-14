"""Authoritative whole-box C1 checks for the current verifier."""
import unittest
from Apply_Interval_Newton_Method.verification import verify_execution_box
from PythonToComputationGraph import build_computation_graph


class RegionVerificationTests(unittest.TestCase):
    def check(self, expression, nominal, box, accepted):
        source='import math\ndef f('+','.join(nominal)+'):\n return '+expression
        graph=build_computation_graph(source,nominal,'f')
        if accepted:
            verify_execution_box(graph,box)
        else:
            with self.assertRaises(ValueError):
                verify_execution_box(graph,box)

    def test_abs_requires_zero_exclusion(self):
        self.check('abs(x)',{'x':1},{'x':('.1',2)},True)
        self.check('abs(x)',{'x':1},{'x':(0,2)},False)
        self.check('abs(x)',{'x':-1},{'x':(-2,'-.1')},True)

    def test_sqrt_requires_positive_argument_for_c1(self):
        self.check('math.sqrt(x)',{'x':1},{'x':('.1',2)},True)
        self.check('math.sqrt(x)',{'x':1},{'x':(0,2)},False)

    def test_log_and_division_require_valid_domain(self):
        for expression in ('math.log(x)','1/x'):
            self.check(expression,{'x':1},{'x':('.1',2)},True)
            self.check(expression,{'x':1},{'x':(-1,2)},False)

    def test_nonlinear_hole_is_not_missed(self):
        self.check('1/((x-1)**2)',{'x':2},{'x':(0,2)},False)

    def test_coupled_cartesian_product_is_checked_jointly(self):
        self.check('1/(1-x-y)',{'x':0,'y':0},{'x':(0,'.75'),'y':(0,'.75')},False)

    def test_affine_complete_box(self):
        self.check('x+y',{'x':0,'y':0},{'x':(-10,10),'y':(-20,20)},True)

    def test_unused_executed_operation_is_checked(self):
        graph=build_computation_graph('def f(x):\n unused=1/(x-1)\n return x',{'x':2},'f')
        with self.assertRaises(ValueError):
            verify_execution_box(graph,{'x':(0,2)})

    def test_comparison_endpoint_is_not_a_c1_certificate(self):
        graph=build_computation_graph('def f(x):\n if x<=0:\n  return 1\n return 2',{'x':-1},'f')
        with self.assertRaises(ValueError):
            verify_execution_box(graph,{'x':(-2,0)})

    def test_scalar_truth_at_zero_is_not_c1(self):
        graph=build_computation_graph('def f(x):\n if x:\n  return 1\n return 0',{'x':0},'f')
        with self.assertRaises(ValueError):
            verify_execution_box(graph,{'x':(0,0)})

    def test_integer_quotient_endpoints_are_rejected(self):
        for expression in ('x%1','x//1'):
            self.check(expression,{'x':1.2},{'x':(1,'1.5')},False)
            self.check(expression,{'x':1.2},{'x':('1.1','1.5')},True)

    def test_inverse_trig_requires_open_domain(self):
        self.check('math.asin(x)',{'x':0},{'x':('-.5','.5')},True)
        self.check('math.asin(x)',{'x':0},{'x':(-1,1)},False)

    def test_fixed_finite_loops_are_c1_verified(self):
        graph=build_computation_graph('def f(x):\n for i in range(2):\n  x=x+1\n return x',{'x':1},'f')
        verify_execution_box(graph,{'x':(0,2)})
