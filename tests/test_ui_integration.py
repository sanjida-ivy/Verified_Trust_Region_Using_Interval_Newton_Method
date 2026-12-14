"""Real button integration for the current roots -> region -> Verify flow."""
import contextlib
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest


class VerificationUITests(unittest.TestCase):
    def setUp(self):
        self.capture=contextlib.redirect_stdout(io.StringIO())
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__,None,None,None)

    def app(self, source='def f(x=1):\n return 1/x'):
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),default_timeout=30)
        app.session_state['input_source']=source
        app.run()
        for field in app.text_input:
            if field.label=='D lower': field.set_value('-2')
            if field.label=='D upper': field.set_value('4')
        app.number_input(key='newton_seconds').set_value(10)
        app.number_input(key='newton_subdivisions').set_value(16)
        for key in ('prepare','execute_nominal_path','identify_critical'):
            app.button(key=key).click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
        return app

    def finish(self,app):
        for key in ('apply_interval_newton','find_differentiable_intervals','verify_intervals'):
            app.button(key=key).click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
        return app.session_state['trust_region_result']

    def test_complete_reciprocal_workflow(self):
        app=self.app()
        result=self.finish(app)
        self.assertTrue(result['newton_results']['root_vectors'])
        self.assertTrue(result['safe_region_results']['candidate_boxes'])
        self.assertEqual(result['interval_verification']['boxes'][0]['status'],'CERTIFIED')

    def test_region_reuses_root_coverage(self):
        app=self.app()
        app.button(key='apply_interval_newton').click().run()
        with patch('Apply_Interval_Newton_Method.joint_newton.apply_joint_interval_newton',side_effect=AssertionError('Must reuse roots')):
            app.button(key='find_differentiable_intervals').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)

    def test_smooth_program_certifies_domain(self):
        app=self.app('def f(x=1):\n return x+1')
        result=self.finish(app)
        self.assertEqual(result['safe_region_results']['candidate_boxes'][0]['box'],{'x':['-2','4']})

    def test_margin_invalidates_candidates_but_preserves_roots(self):
        app=self.app()
        result=self.finish(app)
        roots=result['newton_results']
        app.number_input(key='interval_epsilon').set_value(.2).run()
        result=app.session_state['trust_region_result']
        self.assertEqual(result['newton_results'],roots)
        self.assertNotIn('safe_region_results',result)
        self.assertNotIn('interval_verification',result)

    def test_search_settings_invalidate_results(self):
        app=self.app()
        self.finish(app)
        app.number_input(key='newton_iterations').set_value(25).run()
        self.assertIsNone(app.session_state['trust_region_result'])

    def test_workflow_readiness_and_persistent_results(self):
        app=self.app()
        self.assertTrue(app.button(key='find_differentiable_intervals').disabled)
        self.finish(app)
        headings=[element.value for element in app.subheader]
        self.assertIn('Critical boundary enclosures',headings)
        self.assertIn('Candidate input intervals after ε exclusion',headings)
        self.assertIn('6. Independent verification results',headings)

    def test_disjoint_boundaries_and_output_roots_are_both_searched(self):
        app = self.app('def f(x=2):\n return 1/x+1/(x-1)')
        result = self.finish(app)
        self.assertNotIn('Root analysis', [element.label for element in app.selectbox])
        self.assertEqual(len(result['newton_results']['root_vectors']), 2)
        self.assertEqual(result['output_root_results']['equation_source'], 'program_outputs')
        self.assertTrue(result['output_root_results']['certified_boxes'])
        self.assertNotIn('common_root_results', result)
        self.assertFalse(result['safe_region_results']['c1_certified'])
        self.assertTrue(all(row['verified_region'] == 'CERTIFIED'
                            for row in result['interval_verification']['boxes']))

    def test_smooth_output_roots_are_automatically_searched(self):
        app = self.app('def f(x=0):\n return x-1')
        app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        result = app.session_state['trust_region_result']
        self.assertEqual(result['newton_results']['root_vectors'], [])
        outputs = result['output_root_results']
        self.assertEqual(outputs['equation_source'], 'program_outputs')
        self.assertTrue(outputs['certified_boxes'])
        self.assertNotIn('root_task', app.session_state['prepared_request'])
        self.assertEqual(result['newton_framework']['jacobian_shape'], [1, 1])
        self.assertEqual(result['newton_framework']['output_method'], 'Matrix Interval Newton')
        self.assertTrue(any('Generalized vector Interval Newton framework' in item.value
                            for item in app.markdown))

    def test_inconsistent_output_system_has_no_subsystem_certificate(self):
        app = self.app('def f(x=0):\n return x, x-1')
        app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        result = app.session_state['trust_region_result']
        self.assertEqual(result['output_root_results']['status'], 'NO_ROOT')
        self.assertFalse(result['output_root_results']['certified_boxes'])
        self.assertEqual(result['newton_framework']['jacobian_shape'], [2, 1])

    def test_branch_domain_and_output_equations_are_all_searched(self):
        from fractions import Fraction
        app = self.app('def f(x=3):\n if x>0:\n  return (x-1)/(x-2)\n return x+5')
        app.number_input(key='newton_subdivisions').set_value(64)
        app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        result = app.session_state['trust_region_result']
        vectors = result['boundary_coverage_results']['root_vectors']
        for boundary in (0, 2):
            self.assertTrue(any(Fraction(row['box']['x'][0]) <= boundary <= Fraction(row['box']['x'][1]) for row in vectors))
        self.assertTrue(any(Fraction(row['box']['x'][0]) <= 1 <= Fraction(row['box']['x'][1])
                            for row in result['output_root_results']['certified_boxes']))

    def test_fixed_loop_finishes_all_region_and_verification_steps(self):
        app = self.app('def f(x=1):\n for i in range(2):\n  x+=1\n return x')
        result = self.finish(app)
        self.assertEqual(result['safe_region_results']['candidate_boxes'][0]['box'], {'x': ['-2', '4']})
        row = result['interval_verification']['boxes'][0]
        self.assertEqual((row['defined_outputs'], row['smoothness'], row['nominal_path']), ('YES', 'YES', 'YES'))
        self.assertEqual(row['verified_region'], 'CERTIFIED')

    def test_form_candidates_is_the_only_step5_trigger(self):
        app = self.app('def f(x=1):\n return 1/x')
        with patch('Find_Cont_Diff_Interval.box_exclusion.form_candidate_input_intervals',
                   side_effect=AssertionError('Step 4 must not determine a region')):
            app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        state = app.session_state['trust_region_result']
        self.assertNotIn('safe_region_results', state)
        self.assertNotIn('interval_verification', state)
        with patch('Apply_Interval_Newton_Method.joint_newton._root_vectors',
                   side_effect=AssertionError('Step 5 must reuse Newton')), \
             patch('Verify.verification.verify_candidate_boxes',
                   side_effect=AssertionError('Step 6 must wait for Verify')):
            app.button(key='find_differentiable_intervals').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        state = app.session_state['trust_region_result']
        self.assertEqual(state['safe_region_results']['workflow_step'], 5)
        self.assertTrue(state['safe_region_results']['newton_coverage_used'])
        self.assertEqual(state['safe_region_results']['epsilon'], '1/10')
        self.assertFalse(state['safe_region_results']['c1_certified'])
        self.assertEqual([box['box']['x'] for box in state['safe_region_results']['candidate_boxes']], [['-2', '-1/10'], ['1/10', '4']])
        self.assertEqual(app.button(key='find_differentiable_intervals').label, 'Form Candidate Input Intervals')
        self.assertNotIn('Path-region resolution', [element.label for element in app.number_input])
        self.assertNotIn('interval_verification', state)
