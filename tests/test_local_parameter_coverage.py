"""Finite local coverage without changing ordinary division or Newton proofs."""
import copy
from fractions import Fraction
import unittest
from unittest.mock import patch, MagicMock

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method import apply_interval_newton
from Apply_Interval_Newton_Method import local_coverage
from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton
from Verify import verify_candidate_intervals
from ExecutionTracing.runtime import BudgetExceeded


MOD = 'def f(a,b):\n return a % b'


class LocalCoverageTests(unittest.TestCase):
    def run_mod(self, source=MOD, domains=None, **options):
        graph = build_computation_graph(source, {'a':-2, 'b':3}, 'f')
        domains = domains or {'a':(-10,10), 'b':(-10,10)}
        result = apply_interval_newton(identify_critical_operations(graph), graph, domains,
                                      roots_only=True, max_seconds=5,
                                      max_subdivisions=options.get('max_subdivisions',16),
                                      differentiation_method=options.get('differentiation_method','Symbolic Differentiation'))
        return graph, result, candidates_from_newton(result, domains)

    def test_modulo_retains_verified_b_intervals_while_near_zero_remains_unknown(self):
        graph, result, candidates = self.run_mod()
        self.assertFalse(result['search_complete'])
        coverage = result['local_coverage']['b']
        self.assertTrue(coverage['completed_regions'])
        self.assertTrue(coverage['unresolved_intervals'])
        self.assertLessEqual(coverage['subdivisions'],16)
        self.assertLessEqual(coverage['equations_checked'],16)
        intervals = candidates['b']['intervals']
        self.assertTrue(any(item['lower'] < 3 < item['upper'] for item in intervals))
        self.assertTrue(candidates['b']['partial_coverage'])
        for item in intervals:
            self.assertFalse(item['lower'] <= 0 <= item['upper'])
            cursor=Fraction(item['lower'])
            for lo,hi in sorted(tuple(map(Fraction,region['exact_bounds']))
                                for region in coverage['completed_regions']):
                if lo <= cursor <= hi:
                    cursor=max(cursor,hi)
            self.assertGreaterEqual(cursor,Fraction(item['upper']))
        checked = verify_candidate_intervals(graph, {'b':candidates['b']}, seconds=5,max_subdivisions=0)
        self.assertEqual(checked['totals']['CERTIFIED'],len(intervals))

    def test_all_other_boundary_records_must_complete_and_their_roots_are_excluded(self):
        _, result, candidates = self.run_mod('def f(a,b):\n return a % b + 1/(b-4)',
                                              max_subdivisions=32)
        self.assertTrue(candidates['b']['intervals'])
        for item in candidates['b']['intervals']:
            self.assertFalse(item['lower'] <= 4 <= item['upper'])
            self.assertFalse(item['lower'] <= 0 <= item['upper'])
        self.assertTrue(any(root['exact_bounds']==['4','4']
                            for search in result['boundary_searches'] if search['input']=='b'
                            for root in search['roots']))

    def test_division_uses_original_full_domain_workflow(self):
        source = 'def division(x0,x1):\n result=x0/x1\n return result'
        graph = build_computation_graph(source, {'x0':-2,'x1':3}, 'division')
        domains = {'x0':(-10,10),'x1':(-10,10)}
        with patch.object(local_coverage,'retain_local_parameter_coverage',side_effect=AssertionError('No fallback')):
            result = apply_interval_newton(identify_critical_operations(graph),graph,domains,
                                          roots_only=True,max_seconds=5)
        self.assertTrue(result['search_complete'])
        self.assertNotIn('local_coverage',result)
        candidates = candidates_from_newton(result,domains)
        self.assertEqual(candidates['x0']['intervals'],[{'lower':-10.,'upper':10.,'interval':'[-10, 10]'}])
        self.assertEqual(len(candidates['x1']['intervals']),2)
        self.assertAlmostEqual(candidates['x1']['intervals'][0]['upper'],-1e-6)
        self.assertAlmostEqual(candidates['x1']['intervals'][1]['lower'],1e-6)
        checked=verify_candidate_intervals(graph,candidates,seconds=5,max_subdivisions=0)
        self.assertEqual(checked['totals'],{'CERTIFIED':3,'UNSAFE':0,'UNKNOWN':0})

    def test_bounded_modulo_does_not_invoke_fallback(self):
        with patch.object(local_coverage,'retain_local_parameter_coverage',side_effect=AssertionError('No fallback')):
            _,result,candidates=self.run_mod(domains={'a':(-10,10),'b':(2.1,10)})
        self.assertTrue(result['search_complete'])
        self.assertEqual(len(candidates['b']['intervals']),1)

    def test_selected_ad_backend_is_preserved_in_local_searches(self):
        for method in ('Forward Mode AD','Reverse Mode AD'):
            with self.subTest(method=method):
                _,result,candidates=self.run_mod(differentiation_method=method)
                self.assertTrue(candidates['b']['intervals'])
                self.assertEqual(result['differentiation_method'],method)
                self.assertTrue(all(check['differentiation_method']==method for check in result['newton_checks']))

    def test_no_subdivision_budget_produces_no_unproved_candidates(self):
        _,result,candidates=self.run_mod(max_subdivisions=0)
        self.assertFalse(result['search_complete'])
        self.assertFalse(candidates['b']['intervals'])
        self.assertEqual(result['local_coverage']['b']['unresolved_intervals'][0]['exact_bounds'],['-10','10'])

    def test_time_limit_retains_completed_region_and_preserves_pending_coverage(self):
        calls=0
        def stop(operation):
            nonlocal calls
            calls+=1
            if calls>=5:
                raise BudgetExceeded({'reason':'Simulated fallback deadline'})
        with patch.object(local_coverage,'checkpoint',side_effect=stop):
            _,result,candidates=self.run_mod()
        self.assertFalse(result['search_complete'])
        self.assertTrue(result['local_coverage']['b']['completed_regions'])
        self.assertTrue(any(item['lower']<=3<=item['upper'] for item in candidates['b']['intervals']))
        self.assertTrue(result['local_coverage']['b']['unresolved_intervals'])

    def test_candidates_require_matching_domain_and_complete_region_evidence(self):
        _,result,_=self.run_mod()
        changed=candidates_from_newton(result,{'a':(-10,10),'b':(-20,20)})
        self.assertFalse(changed['b']['intervals'])
        tampered=copy.deepcopy(result)
        for region in tampered['local_coverage']['b']['completed_regions']:
            region['all_boundaries_complete']=False
        self.assertFalse(candidates_from_newton(tampered,{'a':(-10,10),'b':(-10,10)})['b']['intervals'])

    def test_ui_reports_partial_root_coverage_and_keeps_candidate_intervals(self):
        from UI import newton_results
        _,result,candidates=self.run_mod()
        ui=MagicMock()
        ui.expander.return_value.open=False
        with patch.object(newton_results,'st',ui):
            newton_results.render_newton_results(result)
        self.assertTrue(any('completed subregions' in call.args[0] for call in ui.caption.call_args_list))
        for group in candidates.values():
            for item in group['intervals']:
                item['contains_nominal']=False
        with patch.object(newton_results,'st',ui):
            newton_results.render_newton_results({'mode':'differentiable_intervals','verified_intervals':candidates})
        self.assertTrue(any('Partial boundary coverage' in call.args[0] for call in ui.warning.call_args_list))


class LocalCoverageUITests(unittest.TestCase):
    def test_existing_buttons_produce_and_verify_b_candidates(self):
        import contextlib
        import io
        from pathlib import Path
        from streamlit.testing.v1 import AppTest
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),default_timeout=30)
        app.session_state['input_source']='def mod(a=-2,b=3):\n return a % b'
        with contextlib.redirect_stdout(io.StringIO()), patch('UI.graph_viewer.render_graph'):
            app.run()
            for field in app.text_input:
                if field.label=='D lower': field.set_value('-10')
                if field.label=='D upper': field.set_value('10')
            app.number_input(key='newton_seconds').set_value(5)
            app.number_input(key='newton_subdivisions').set_value(16)
            for key in ('prepare','execute_nominal_path','identify_critical','apply_interval_newton',
                        'find_differentiable_intervals','verify_intervals'):
                app.button(key=key).click().run()
                self.assertFalse(app.exception, key)
                self.assertFalse(app.error, key)
        result=app.session_state['trust_region_result']
        self.assertFalse(result['newton_results']['search_complete'])
        self.assertTrue(result['safe_region_results']['verified_intervals']['b']['intervals'])
        verified=result['interval_verification']['inputs']['b']['intervals']
        self.assertTrue(any(item['contains_nominal'] and item['status']=='CERTIFIED' for item in verified))
