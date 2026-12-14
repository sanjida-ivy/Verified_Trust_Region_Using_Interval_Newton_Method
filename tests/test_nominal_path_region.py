"""Full-domain coverage and sound path classifications, including boundaries."""
import contextlib
from fractions import Fraction as F
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from PythonToComputationGraph import build_computation_graph
from Find_Cont_Diff_Interval.nominal_path_region import find_nominal_path_region
from ExecutionTracing.runtime import BudgetExceeded


SINE='import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n  return c\n return c+1'


class NominalPathRegionTests(unittest.TestCase):
    def run_region(self,source,nominal,domains,**kwargs):
        graph=build_computation_graph(source,nominal,'f')
        return find_nominal_path_region(graph,domains,max_seconds=10,hard_timeout=False,**kwargs)

    def test_exact_nonstrict_equality_does_not_certify_c1_region(self):
        result=self.run_region('def f(x):\n if x>=0:\n  return x\n return x+1',{'x':0},{'x':(0,0)})
        self.assertEqual(len(result['candidate_boxes']),0)
        self.assertFalse(result['complete'])
        self.assertTrue(result['c1_certified'])
        self.assertTrue(result['unresolved_boxes'])

    def test_whole_domain_is_covered_by_terminal_boxes(self):
        result=self.run_region(SINE,{'x':2,'p':.5},{'x':(-4,4),'p':(-2,2)},max_subdivisions=128,resolution='.25')
        leaves=sum((result[key] for key in ('candidate_boxes','different_path_boxes','unsafe_boxes','unresolved_boxes')),[])
        area=sum((F(item['box']['x'][1])-F(item['box']['x'][0]))*
                 (F(item['box']['p'][1])-F(item['box']['p'][0])) for item in leaves)
        self.assertEqual(area,32)
        self.assertTrue(result['candidate_boxes'])
        self.assertTrue(result['different_path_boxes'])
        self.assertTrue(result['unresolved_boxes'])
        self.assertTrue(result['domain_covered'])

    def test_same_path_points_beyond_old_nominal_box_are_included(self):
        result=self.run_region(SINE,{'x':2,'p':.5},{'x':(-4,4),'p':(-2,2)},max_subdivisions=2048,resolution='.125')
        for point in ({'x':F('1.4'),'p':F(0)},{'x':F(-2),'p':F('-1.5')}):
            self.assertTrue(any(all(F(item['box'][n][0])<=v<=F(item['box'][n][1]) for n,v in point.items())
                                for item in result['candidate_boxes']))

    def test_disconnected_components_are_not_discarded(self):
        source='def f(x):\n if x*x>1:\n  return x\n return x+1'
        result=self.run_region(source,{'x':2},{'x':(-3,3)},resolution='.125',max_subdivisions=128)
        for value in (F(-2),F(2)):
            self.assertTrue(any(F(item['box']['x'][0])<=value<=F(item['box']['x'][1]) for item in result['candidate_boxes']))

    def test_different_guard_is_detected_before_inactive_domain_error(self):
        source='def f(x):\n if x>0:\n  return 1/x\n return x'
        result=self.run_region(source,{'x':1},{'x':(-2,2)},resolution='.25',max_subdivisions=32)
        self.assertTrue(result['different_path_boxes'])
        self.assertFalse(result['unsafe_boxes'])

    def test_safety_and_path_are_separate(self):
        result=self.run_region('def f(x):\n return 1/x',{'x':1},{'x':(-2,2)},resolution='.25',max_subdivisions=32)
        self.assertFalse(result['different_path_boxes'])
        self.assertTrue(result['unresolved_boxes'])
        self.assertTrue(any(F(item['box']['x'][1])<0 for item in result['candidate_boxes']))

    def test_budget_keeps_entire_initial_domain(self):
        graph=build_computation_graph(SINE,{'x':2,'p':.5},'f')
        with patch('Find_Cont_Diff_Interval.nominal_path_region.checkpoint',side_effect=BudgetExceeded({'reason':'test'})):
            result=find_nominal_path_region(graph,{'x':(-100,100),'p':(-100,100)},hard_timeout=False)
        self.assertEqual(result['unresolved_boxes'][0]['box'],result['initial_box'])
        self.assertFalse(result['complete'])

    def test_root_coverage_is_not_required_for_safe_path_proof(self):
        result=self.run_region('def f(x):\n return x+1',{'x':1},{'x':(-10,10)},max_subdivisions=0)
        self.assertEqual(result['candidate_boxes'][0]['box'],result['initial_box'])

    def test_resolution_refinement_does_not_increase_unknown_volume(self):
        regions=[self.run_region(SINE,{'x':2,'p':.5},{'x':(-3,3),'p':(-2,2)},resolution=r,max_subdivisions=4096)
                 for r in ('1','.25')]
        def volume(result):
            return sum((F(i['box']['x'][1])-F(i['box']['x'][0]))*(F(i['box']['p'][1])-F(i['box']['p'][0]))
                       for i in result['unresolved_boxes'])
        self.assertLess(volume(regions[1]),volume(regions[0]))

    def test_actual_ui_uses_epsilon_candidates_for_each_method(self):
        from streamlit.testing.v1 import AppTest
        with contextlib.redirect_stdout(io.StringIO()):
            app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),default_timeout=30)
            app.session_state['input_source']=SINE.replace('def f(x,p):','def f(x=2,p=0.5):')
            app.run()
            app.number_input(key='newton_seconds').set_value(10)
            app.number_input(key='newton_subdivisions').set_value(128)
            for key in ('prepare','execute_nominal_path','identify_critical'):
                app.button(key=key).click().run()
            for method in ('Symbolic Differentiation','Forward Mode AD','Reverse Mode AD'):
                app.selectbox(key='differentiation_method').select(method).run()
                for key in ('apply_interval_newton','find_differentiable_intervals'):
                    app.button(key=key).click().run()
                    self.assertFalse(app.exception)
                    self.assertFalse(app.error)
                region=app.session_state['trust_region_result']['safe_region_results']
                self.assertEqual(region['selection'],'all_boxes')
                self.assertFalse(region['c1_certified'])
                self.assertEqual(region['epsilon'],'1/10')
                if not region['newton_coverage_complete']:
                    self.assertFalse(region['candidate_boxes'])
                    self.assertTrue(region['unresolved_boxes'])
                self.assertIn('Candidate input intervals after ε exclusion',[s.value for s in app.subheader])
                self.assertNotIn('region_resolution',app.session_state['prepared_request'])
