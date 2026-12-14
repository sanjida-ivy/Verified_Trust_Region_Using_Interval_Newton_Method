"""All three derivative choices use genuine joint-interval backends."""
import contextlib
from fractions import Fraction
import io
from pathlib import Path
import unittest
from unittest.mock import patch
import sympy as sp
from Apply_Interval_Newton_Method.derivatives import interval_jacobian, METHODS
from Apply_Interval_Newton_Method.vector_newton import box_intervals, vector_interval_newton
from Apply_Interval_Newton_Method.rectangular_newton import rectangular_interval_newton


class VectorDerivativeBackendTests(unittest.TestCase):
    def test_ad_retains_other_inputs_and_does_not_symbolically_differentiate(self):
        x,p=sp.symbols('x p',real=True)
        bounds=box_intervals({'x':(1,2),'p':('.4','.6')})
        box={x:bounds['x'],p:bounds['p']}
        for method in ('Forward Mode AD','Reverse Mode AD'):
            with patch('sympy.diff',side_effect=AssertionError('AD must accumulate derivatives')):
                matrix=interval_jacobian([sp.sin(x)-p,x*p],[x,p],box,method)
            self.assertEqual(matrix[0][1].lo,-1)
            self.assertEqual(matrix[0][1].hi,-1)
            self.assertEqual(matrix[1][0].lo,Fraction(2,5))
            self.assertEqual(matrix[1][0].hi,Fraction(3,5))
            self.assertEqual(matrix[1][1].lo,1)
            self.assertEqual(matrix[1][1].hi,2)

    def test_all_shapes_certify_with_each_backend(self):
        x,p=sp.symbols('x p',real=True)
        with contextlib.redirect_stdout(io.StringIO()):
            for method in METHODS:
                square=vector_interval_newton([x-1],[x],{'x':(0,2)},
                    differentiation_method=method,hard_timeout=False)
                self.assertTrue(square['root_verified'])
                for equations,variables,bounds in [([sp.sin(x)-p],[x,p],{'x':(-10,10),'p':(-2,2)}),
                                                   ([x-1,2*x-2],[x],{'x':(0,2)})]:
                    result=rectangular_interval_newton(equations,variables,bounds,
                        differentiation_method=method,hard_timeout=False)
                    self.assertTrue(result['certified_boxes'],method)
                    self.assertEqual(result['differentiation_method'],method)

    def test_ui_choices_reach_solver_and_invalidate_previous_results(self):
        from streamlit.testing.v1 import AppTest
        with contextlib.redirect_stdout(io.StringIO()):
            app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),default_timeout=30)
            app.session_state['input_source']='def f(x=1):\n return 1/x'
            app.run()
            app.number_input(key='newton_seconds').set_value(10)
            for key in ('prepare','execute_nominal_path','identify_critical'):
                app.button(key=key).click().run()
            for method in ('Symbolic Differentiation','Forward Mode AD','Reverse Mode AD'):
                app.selectbox(key='differentiation_method').select(method).run()
                self.assertIsNone(app.session_state['trust_region_result'])
                app.button(key='apply_interval_newton').click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                result=app.session_state['trust_region_result']
                self.assertEqual(result['newton_results']['differentiation_method'],method)
                self.assertEqual(result['boundary_coverage_results']['differentiation_method'],method)
                self.assertTrue(result['newton_results']['root_vectors'])
