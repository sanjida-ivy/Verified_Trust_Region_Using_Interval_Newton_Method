from fractions import Fraction
import unittest
from unittest.mock import MagicMock, patch

import sympy as sp

from Apply_Interval_Newton_Method import interval_newton, apply_interval_newton
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations


class IntervalNewtonTests(unittest.TestCase):
    def setUp(self):
        self.x = sp.Symbol('x', real=True)

    def test_quadratic_unique_root_and_enclosure(self):
        result = interval_newton(self.x**2-2, self.x, (1, 2), tolerance=1e-10)
        self.assertEqual(result['status'], 'VERIFIED_ROOT')
        self.assertTrue(result['root_verified'])
        self.assertTrue(result['unique'])
        lo, hi = map(Fraction, result['exact_bounds'])
        self.assertLessEqual(lo*lo, 2)
        self.assertGreaterEqual(hi*hi, 2)
        self.assertLessEqual(hi-lo, Fraction('1e-10'))
        self.assertEqual(result['derivative'], '2*x')
        self.assertTrue(result['history'])
        first = result['history'][0]
        self.assertEqual(Fraction(first['lower_after']), Fraction(11, 8))
        self.assertEqual(Fraction(first['upper_after']), Fraction(23, 16))

    def test_empty_intersection_proves_no_root(self):
        result = interval_newton(self.x**2+1, self.x, (1, 2))
        self.assertEqual(result['status'], 'NO_ROOT')
        self.assertIsNone(result['exact_bounds'])
        self.assertFalse(result['root_verified'])

    def test_safe_candidates_exclude_entire_root_enclosure(self):
        from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton
        root = {'input': 'x', 'root_verified': True, 'status': 'VERIFIED_ROOT',
                'exact_bounds': ['1', '2']}
        result = candidates_from_newton({'newton_checks': [root]}, {'x': (0, 4)}, .1)
        pieces = result['x']['intervals']
        self.assertEqual(len(pieces), 2)
        self.assertLessEqual(pieces[0]['upper'], .9)
        self.assertGreaterEqual(pieces[1]['lower'], 2.1)
        root.update(root_verified=False, status='NOT_APPLICABLE')
        result = candidates_from_newton({'newton_checks': [root]}, {'x': (0, 4)}, .1)
        self.assertEqual(result['x']['intervals'], [])

    def test_zero_in_derivative_stops_without_bisection(self):
        result = interval_newton(self.x**2-1, self.x, (-2, 2))
        self.assertEqual(result['status'], 'NOT_APPLICABLE')
        self.assertEqual(result['iterations'], 0)
        self.assertFalse(result['root_verified'])

    def test_smoothness_prerequisite(self):
        for expression in (1/self.x, sp.Abs(self.x), sp.sqrt(self.x)):
            result = interval_newton(expression, self.x, (-1, 1))
            self.assertEqual(result['status'], 'UNRESOLVED')
            self.assertFalse(result['root_verified'])

    def test_exact_endpoint_and_midpoint_roots(self):
        for bounds in ((0, 1), (-1, 1), (0, 0)):
            result = interval_newton(self.x, self.x, bounds)
            self.assertEqual(result['status'], 'VERIFIED_ROOT')
            self.assertEqual(result['exact_bounds'], ['0', '0'])

    def test_narrow_interval_does_not_bypass_smoothness(self):
        result = interval_newton(sp.Function('unknown')(self.x), self.x,
                                 ('0', '1e-12'), tolerance=1e-6)
        self.assertEqual(result['status'], 'UNRESOLVED')
        self.assertFalse(result['root_verified'])

    def test_iteration_limit_retains_proven_root_enclosure(self):
        result = interval_newton(self.x**2-2, self.x, (1, 2),
                                 tolerance=1e-30, max_iterations=1)
        self.assertEqual(result['status'], 'VERIFIED_ROOT')
        self.assertIn('Iteration limit', result['reason'])
        self.assertEqual(result['iterations'], 1)

    def test_invalid_parameters(self):
        for tolerance, maximum in ((0, 10), (-1, 10), (1e-8, 0)):
            with self.assertRaises(ValueError):
                interval_newton(self.x, self.x, (0, 1), tolerance, maximum)

    def pipeline(self, source, nominal, domains, epsilon=.001, **limits):
        graph = build_computation_graph(source, nominal, 'f')
        return apply_interval_newton(identify_critical_operations(graph), graph, domains,
                                     epsilon=epsilon, **limits)

    def test_abs_returns_both_regions_and_marks_nominal(self):
        result = self.pipeline('def f(x):\n return abs(x)', {'x':2}, {'x':(-10,10)})
        intervals = result['verified_intervals']['x']['intervals']
        self.assertEqual(result['status'],'VERIFIED')
        self.assertEqual(len(intervals),2)
        self.assertAlmostEqual(intervals[0]['lower'],-10)
        self.assertAlmostEqual(intervals[0]['upper'],-.001)
        self.assertAlmostEqual(intervals[1]['lower'],.001)
        self.assertAlmostEqual(intervals[1]['upper'],10)
        self.assertEqual([item['contains_nominal'] for item in intervals],[False,True])
        self.assertEqual(result['excluded_boundaries']['x'][0]['exact_bounds'],['0','0'])

    def test_each_interval_verifies_its_own_branch(self):
        result = self.pipeline('def f(x):\n if x>=0:\n  return x\n return -x', {'x':2}, {'x':(-10,10)})
        intervals = result['verified_intervals']['x']['intervals']
        self.assertEqual(len(intervals),2)
        self.assertNotEqual(intervals[0]['path'],intervals[1]['path'])
        self.assertTrue(all(item['status']=='VERIFIED' for item in intervals))

    def test_affine_program_without_boundaries_is_verified(self):
        result=self.pipeline('def f(x):\n return 2*x+1', {'x':2}, {'x':(-10,10)})
        self.assertEqual(result['verified_intervals']['x']['intervals'][0]['interval'],'[-10, 10]')

    def test_multiple_roots_and_subdivision(self):
        result=self.pipeline('def f(x):\n return 1/(x*x-1)', {'x':2}, {'x':(-3,3)})
        intervals=result['verified_intervals']['x']['intervals']
        self.assertEqual(result['status'],'VERIFIED')
        self.assertGreaterEqual(len(result['excluded_boundaries']['x']),2)
        self.assertTrue(intervals)
        self.assertTrue(all(not (item['lower']<=root<=item['upper'])
                            for item in intervals for root in (-1,1)))

    def test_subdivision_limit_is_unresolved_not_verified(self):
        result=self.pipeline('def f(x):\n return 1/(x*x-1)', {'x':2}, {'x':(-3,3)},max_subdivisions=0)
        self.assertEqual(result['status'],'UNRESOLVED')
        self.assertFalse(result['verified_intervals']['x']['intervals'])
        self.assertTrue(result['unresolved']['x'])

    def test_invalid_operation_domain_is_never_green(self):
        result=self.pipeline('import math\ndef f(x):\n return math.log(x)', {'x':1}, {'x':(-2,2)},max_subdivisions=16)
        intervals=result['verified_intervals']['x']['intervals']
        self.assertTrue(intervals)
        self.assertTrue(all(item['lower']>0 for item in intervals))
        self.assertTrue(result['excluded_domains']['x'])

    def test_new_branch_boundaries_are_checked(self):
        source='def f(x):\n if x>0:\n  return x\n return 1/(x+1)'
        result=self.pipeline(source, {'x':1}, {'x':(-2,2)},max_subdivisions=32)
        for item in result['verified_intervals']['x']['intervals']:
            self.assertFalse(item['lower']<=-1<=item['upper'])
        self.assertTrue(result['unresolved']['x'])

    def test_fixed_loop_program_is_certified(self):
        result=self.pipeline('def f(x):\n for i in range(2):\n  x=x+1\n return x',{'x':1},{'x':(-2,2)},max_subdivisions=2)
        self.assertTrue(result['verified_intervals']['x']['intervals'])
        self.assertEqual(result['status'],'VERIFIED')

    def test_constant_zero_boundary_cannot_make_a_region(self):
        result=self.pipeline('def f(x):\n return abs(0)+x',{'x':1},{'x':(-2,2)},max_subdivisions=2)
        self.assertFalse(result['verified_intervals']['x']['intervals'])

    def test_root_enclosure_is_expanded_by_epsilon(self):
        result=self.pipeline('def f(x):\n return abs(x*x-2)',{'x':2},{'x':(1,3)})
        root=result['excluded_boundaries']['x'][0]
        left,right=map(Fraction,root['exact_bounds'])
        for interval in result['verified_intervals']['x']['intervals']:
            lo,hi=map(Fraction,interval['exact_bounds'])
            self.assertTrue(hi<=left-Fraction('.001') or lo>=right+Fraction('.001'))

    def test_outside_nominal_is_rejected(self):
        with self.assertRaises(ValueError):
            self.pipeline('def f(x):\n return abs(x)',{'x':2},{'x':(-1,1)})

    def test_sine_nominal_coordinate_region(self):
        source=('import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n'
                '  return 1/c+min(3,2*c)\n return abs(c)')
        result=self.pipeline(source,{'x':.8,'p':.5},{'x':(-1,1),'p':(-1,1)},max_subdivisions=128)
        for name in ('x','p'):
            self.assertTrue(result['verified_intervals'][name]['intervals'])
            self.assertTrue(any(item['contains_nominal'] for item in result['verified_intervals'][name]['intervals']))
    def test_sidebar_exposes_current_symbolic_solver_settings(self):
        from UI import LeftSidePanel
        ui=MagicMock()
        ui.number_input.side_effect=lambda label,**options: options['value']
        ui.text_input.side_effect=lambda label,**options: options['value']
        ui.session_state={'critical_operations':[]}
        ui.selectbox.return_value='Symbolic Differentiation'
        ui.button.side_effect=lambda label,**options: options['key']=='apply_interval_newton' and not options.get('disabled',False)
        with patch.object(LeftSidePanel,'st',ui):
            result=LeftSidePanel.render_left_side_panel('def f(x=1):\n return abs(x)','example.py')
        self.assertTrue(result[-1])
        self.assertEqual(result[0]['differentiation_method'],'Symbolic Differentiation')
        self.assertEqual(result[0]['newton_tolerance'],1e-8)
        self.assertEqual(result[0]['newton_iterations'],1000)
        keys=[call.kwargs['key'] for call in ui.button.call_args_list]
        self.assertEqual(keys[keys.index('find_differentiable_intervals')+1],'verify_intervals')

    def test_button_runs_newton_and_displays_results(self):
        from tests.test_ui_integration import VerificationUITests
        case=VerificationUITests()
        case.setUp()
        try:
            app=case.app('def f(x=3):\n return abs(x-2)')
            result=case.finish(app)
            self.assertTrue(result['newton_results']['root_vectors'])
            self.assertTrue(result['safe_region_results']['candidate_boxes'])
        finally:
            case.doCleanups()


    def test_unseen_nonstrict_branch_endpoint_is_not_certified(self):
        source='def f(x):\n if x>1:\n  return x\n if x<=0:\n  return x\n return 2*x'
        result=self.pipeline(source, {'x':2}, {'x':(-2,3)},max_subdivisions=64)
        for item in result['verified_intervals']['x']['intervals']:
            self.assertFalse(item['lower']<=0<=item['upper'])

    def test_results_view_separates_inputs_from_root_enclosures(self):
        from UI import newton_results
        result=self.pipeline('def f(x):\n return abs(x)', {'x':2}, {'x':(-10,10)})
        ui=MagicMock()
        ui.selectbox.return_value = 0
        with patch.object(newton_results,'st',ui):
            newton_results.render_newton_results(result)
        self.assertEqual(ui.subheader.call_args.args[0], 'Final verified region')
        self.assertTrue(ui.success.call_args_list[0].args[0].startswith('x: ['))
        self.assertTrue(any('boundary-root enclosure' in call.args[0]
                            for call in ui.success.call_args_list))


if __name__ == '__main__':
    unittest.main()
