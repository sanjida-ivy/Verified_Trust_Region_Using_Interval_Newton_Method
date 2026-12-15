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
        self.assertTrue(result['newton_results']['R'])
        self.assertTrue(result['safe_region_results']['candidate_boxes'])
        self.assertEqual(result['interval_verification']['boxes'][0]['status'],'CERTIFIED')

    def test_extended_search_limits_accept_large_values_and_reach_solver(self):
        app = self.app()
        budgets = dict(newton_seconds=1_209_600, newton_subdivisions=20_000_000_000,
                       newton_iterations=20_000, newton_sweeps=20_000)
        for key, value in budgets.items():
            app.number_input(key=key).set_value(value)
        with patch('Apply_Interval_Newton_Method.generalized_framework.apply_recorded_system',
                   return_value=dict(status='COMPLETE', R=[], U=[], equations=[],
                                     initial_box={'x': ['-2', '4']})) as solver:
            app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        for key, argument in (('newton_seconds', 'max_seconds'),
                              ('newton_subdivisions', 'max_subdivisions'),
                              ('newton_iterations', 'max_iterations'),
                              ('newton_sweeps', 'max_sweeps')):
            self.assertEqual(solver.call_args.kwargs[argument], budgets[key])
        self.assertEqual(solver.call_args.kwargs['tolerance'], 1e-8)

    def test_old_default_budgets_upgrade_and_widgets_allow_platform_maximum(self):
        from ExecutionTracing.analysis_limits import (
            NEWTON_SEARCH_SECONDS, NEWTON_SEARCH_SUBDIVISIONS,
            NEWTON_SEARCH_ITERATIONS, NEWTON_SEARCH_SWEEPS,
        )
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'), default_timeout=30)
        app.session_state['input_source'] = 'def f(x=1):\n return 1/x'
        app.session_state['analysis_limits_profile'] = 'high-v1'
        for key, value in dict(newton_seconds=3600, newton_subdivisions=10000,
                               newton_iterations=1000, newton_sweeps=20).items():
            app.session_state[key] = value
        app.run()
        self.assertFalse(app.exception)
        for key, value in dict(newton_seconds=NEWTON_SEARCH_SECONDS,
                               newton_subdivisions=NEWTON_SEARCH_SUBDIVISIONS,
                               newton_iterations=NEWTON_SEARCH_ITERATIONS,
                               newton_sweeps=NEWTON_SEARCH_SWEEPS).items():
            self.assertEqual(app.number_input(key=key).value, value)
            self.assertEqual(app.number_input(key=key).proto.max, 2**53-1)
        self.assertEqual(app.number_input(key='newton_tolerance').value, 1e-8)

    def test_guide2_button_uses_case_a_and_displays_unique_root(self):
        app = self.app('def f(x=2):\n return 1/(x-1)')
        app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        result = app.session_state['trust_region_result']['newton_results']
        self.assertEqual(result['algorithm_version'], 3)
        self.assertEqual(result['R'][0]['box'], {'x': ['1', '1']})
        self.assertTrue(result['R'][0]['root_verified'])
        self.assertEqual(result['newton_checks'][0]['history'][0]['case'], 'A')
        self.assertTrue(any('Verified unique roots: 1' in item.value for item in app.caption))

    def test_button_certifies_parameterized_line_and_sine_graph(self):
        for source in ('def f(x=2,y=2):\n return x/y',
                       'import math\ndef f(x=2,y=0.5):\n return 1/(math.sin(x)-y)'):
            with self.subTest(source=source):
                app = self.app(source)
                app.number_input(key='newton_subdivisions').set_value(0)
                app.button(key='apply_interval_newton').click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                result = app.session_state['trust_region_result']['newton_results']
                self.assertEqual(result['algorithm_version'], 3)
                self.assertEqual(result['status'], 'COMPLETE')
                self.assertEqual(result['subdivisions'], 0)
                self.assertEqual(len(result['R_man']), 1)
                self.assertFalse(result['R_man'][0]['unique'])
                self.assertTrue(any('Verified manifold enclosures: 1' in item.value for item in app.caption))
                self.assertTrue(any('Parametric inclusion certificate' in item.label for item in app.expander))

    def test_guide2_button_keeps_rectangular_case_b_candidates(self):
        app = self.app('def f(x=2):\n return 1/(x-1)+1/(2*x-2)')
        app.number_input(key='newton_rho').set_value(0.75)
        app.number_input(key='newton_sweeps').set_value(7)
        app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        result = app.session_state['trust_region_result']['newton_results']
        self.assertEqual(result['jacobian_shape'], [2, 1])
        self.assertEqual(result['contraction_factor'], '3/4')
        self.assertEqual(result['max_sweeps'], 7)
        self.assertTrue(result['R'])
        self.assertFalse(result['R'][0]['root_verified'])
        trace = result['newton_checks'][0]['history'][0]
        self.assertEqual(trace['case'], 'B')
        self.assertEqual(len(trace['augmented_jacobian']), 3)
        app.number_input(key='newton_rho').set_value(0.5).run()
        self.assertIsNone(app.session_state['trust_region_result'])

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
        self.assertIn('Simultaneous Interval Newton root search',headings)
        self.assertIn('Candidate input intervals after ε exclusion',headings)
        self.assertIn('6. Independent verification results',headings)

    def test_disjoint_boundaries_are_solved_simultaneously(self):
        app = self.app('def f(x=2):\n return 1/x+1/(x-1)')
        result = self.finish(app)
        self.assertNotIn('Root analysis', [element.label for element in app.selectbox])
        self.assertEqual(result['newton_results']['R'], [])
        self.assertEqual(result['newton_results']['status'], 'COMPLETE')
        self.assertNotIn('output_root_results', result)
        self.assertNotIn('common_root_results', result)
        self.assertFalse(result['safe_region_results']['c1_certified'])
        self.assertFalse(any(row['verified_region'] == 'CERTIFIED'
                             for row in result['interval_verification']['boxes']))

    def test_smooth_outputs_have_only_boundary_section(self):
        app = self.app('def f(x=0):\n return x-1')
        app.button(key='apply_interval_newton').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        result = app.session_state['trust_region_result']
        self.assertNotIn('output_root_results', result)
        self.assertEqual(result['newton_results']['R'], [])
        headings = [item.value for item in app.subheader]
        self.assertIn('Simultaneous Interval Newton root search', headings)
        self.assertNotIn('Program output root enclosures', headings)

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
