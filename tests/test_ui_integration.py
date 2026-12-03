"""The UI uses existing graphs and the new verification package."""
import contextlib
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from ExecutionTracing.runtime import RuntimeLimits
from Find_Non_Differentiable_Points.trust_region_verifier import prepare_trust_region


class VerificationUITests(unittest.TestCase):
    def app(self, source):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),
                               default_timeout=20)
        app.session_state['input_source'] = source
        app.run()
        self.assertFalse(app.exception)
        return app

    def finish(self, app):
        for key in ('prepare', 'execute_nominal_path', 'identify_critical', 'find_non_differentiable_point'):
            app.button(key=key).click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
        return app.session_state['trust_region_result']

    def test_reciprocal_and_graph_not_reexecuted(self):
        app = self.app('def reciprocal(x=1):\n result=1.0/x\n return result')
        for field in app.text_input:
            if field.label == 'D lower': field.set_value('-2')
            if field.label == 'D upper': field.set_value('2')
        for key in ('prepare', 'execute_nominal_path', 'identify_critical'):
            app.button(key=key).click().run()
        import PythonToComputationGraph as provider
        with patch.object(provider, 'build_graph', side_effect=AssertionError('Must reuse graph')):
            app.button(key='find_non_differentiable_point').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        result = app.session_state['trust_region_result']
        self.assertGreater(result['region']['x'][0],0)
        self.assertEqual(result['region']['x'][1],2)
        self.assertTrue(any(item.value == 'Analysis status' for item in app.subheader))
        self.assertEqual(len(app.session_state['operation_regions']['operation_regions']), 1)

    def test_joint_certificate_and_independent_side_regions_display(self):
        app = self.app('def f(x=1):\n return 1/x+1/(x-3)')
        for field in app.text_input:
            if field.label == 'D lower': field.set_value('-1')
            if field.label == 'D upper': field.set_value('4')
        result = self.finish(app)
        self.assertGreater(result['region']['x'][0],0)
        self.assertLess(result['region']['x'][1],3)
        self.assertEqual(len(app.latex), 5)
        self.assertTrue(any(s.value == 'Independent left and right regions' for s in app.subheader))

    def test_empty_critical_list_returns_D_and_missing_identification_rejected(self):
        app = self.app('def f(x=1):\n return x+1')
        app.button(key='find_non_differentiable_point').click().run()
        self.assertTrue(app.error)
        result = self.finish(app)
        self.assertEqual(result['status'], 'VERIFIED')
        self.assertEqual(result['region'], {'x':(-100,100)})
        self.assertFalse(result['newton_required'])

    def test_timeout_result_can_be_displayed(self):
        app = self.app('def f(x=1):\n return 1/x')
        for key in ('prepare', 'execute_nominal_path', 'identify_critical'):
            app.button(key=key).click().run()
        from UI import workflow
        with patch.object(workflow.verifier, 'prepare_trust_region', return_value={
                'status':'TIMEOUT', 'certified':False, 'region':None, 'reason':'Deadline exceeded.',
                'scope':'Real scalar program', 'limitations':'No result', 'differentiation_method':'Forward Mode AD'}):
            app.button(key='find_non_differentiable_point').click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.warning)

    def test_backend_and_settings_invalidate_only_verification(self):
        app = self.app('def f(x=1):\n return 1/x')
        self.finish(app)
        graph = app.session_state['computation_graph']
        app.selectbox(key='differentiation_method').select('Reverse Mode AD').run()
        self.assertIsNone(app.session_state['trust_region_result'])
        self.assertEqual(app.session_state['computation_graph'],graph)
        app.button(key='find_non_differentiable_point').click().run()
        self.assertFalse(app.exception)
        result=app.session_state['trust_region_result']
        self.assertTrue(result['certified'])
        self.assertEqual(result['differentiation_method'],'Reverse Mode AD')
        self.assertTrue(any('whole-box' in c.value for c in app.caption))
        app.text_input(key=next(field.key for field in app.text_input if field.label == 'D upper')).set_value('50').run()
        self.assertIsNone(app.session_state['trust_region_result'])
        self.assertEqual(app.session_state['computation_graph'],graph)


    def test_independent_regions_and_partial_combination_are_displayed(self):
        app = self.app('def f(x=1,T=.5):\n if x>T:\n  return x\n return T')
        for field in app.text_input:
            if field.label == 'D lower': field.set_value('-2')
            if field.label == 'D upper': field.set_value('3')
        result = self.finish(app)
        self.assertTrue(result['certified'])
        self.assertEqual(result['combination_status'], 'PARTIAL')
        self.assertIn('left', result['directional_regions'])
        self.assertIn('right', result['directional_regions'])
        self.assertTrue(any('complete combination of independent side bounds' in warning.value for warning in app.warning))
        self.assertTrue(any('Left region' in item.value for item in app.markdown))
        self.assertTrue(any('Right region' in item.value for item in app.markdown))
