"""Exercise the worked view with real scalar and matrix solver histories."""
import unittest

from streamlit.testing.v1 import AppTest


class WorkedSolutionTests(unittest.TestCase):
    def app(self, calculation):
        return AppTest.from_string('''
import sympy as sp
from UI.newton_worked_solution import render_worked_solution
from Apply_Interval_Newton_Method.joint_newton import boundary_newton_box
from Apply_Interval_Newton_Method.vector_newton import vector_interval_newton
from Apply_Interval_Newton_Method.rectangular_newton import rectangular_newton_box
x, y = sp.symbols('x y', real=True)
''' + calculation).run(timeout=30)

    def test_scalar_substitutions_and_iteration_selection(self):
        app = self.app('''
check = boundary_newton_box(x*x-2, [x], {'x': (1, 2)}, max_iterations=3)
result = dict(mode='vector_boundary_roots', variables=['x'], initial_box={'x': ['1','2']}, newton_checks=[check])
render_worked_solution(result)
''')
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 3)
        self.assertTrue(any('1.375' in item.value for item in app.latex))
        app.selectbox[1].select(1).run()
        self.assertFalse(app.exception)
        self.assertTrue(any('45' in item.value and '32' in item.value for item in app.latex))

    def test_square_and_rectangular_histories(self):
        for calculation in (
            "check = vector_interval_newton([x*x-2], [x], {'x': (1,2)}, max_iterations=3)",
            "check = rectangular_newton_box([x-y], [x,y], {'x': (-2,2), 'y': (-1,1)}, max_iterations=3)",
        ):
            with self.subTest(calculation=calculation):
                app = self.app(calculation + '''
result = dict(mode='coupled_boundary_roots', variables=['x','y'],
              equations=['x*x-2'] if 'y' not in check['box'] else ['x-y'], newton_checks=[check])
render_worked_solution(result, key='output_test')
''')
                self.assertFalse(app.exception)
                self.assertTrue(any('V(X_k)' in item.value for item in app.latex))

    def test_exclusion_and_no_history(self):
        app = self.app('''
check = boundary_newton_box(x*x+1, [x], {'x': (1,2)}, max_iterations=3)
render_worked_solution(dict(mode='vector_boundary_roots', variables=['x'], newton_checks=[check]))
''')
        self.assertFalse(app.exception)
        self.assertTrue(any(item.value == 'NO_BOUNDARY' for item in app.markdown))
        self.assertTrue(any(r'X_{\mathrm{final}}=\varnothing' in item.value for item in app.latex))

    def test_terminal_matrices_and_stopping_reason(self):
        app = self.app('''
check = vector_interval_newton([x*x-2], [x], {'x': (1,2)}, max_iterations=1)
result = dict(mode='coupled_boundary_roots', variables=['x'],
              equations=['x*x-2'], newton_checks=[check], certified_boxes=[check],
              unresolved_boxes=[], excluded_boxes=[], search_complete=True)
render_worked_solution(result)
''')
        self.assertFalse(app.exception)
        self.assertTrue(any('Search outcome' in item.value for item in app.markdown))
        self.assertTrue(any('Stopped because: Iteration limit reached.' in item.value for item in app.markdown))
        self.assertTrue(any(r'X_{\mathrm{final}}=' in item.value for item in app.latex))

    def test_subdivided_box_is_not_presented_as_final(self):
        app = self.app('''
check = dict(box={'x': ['-1','1']}, equation='x*x', status='BOUNDARY_ENCLOSURE',
             disposition='SUBDIVIDED', reason='No contraction.', history=[])
render_worked_solution(dict(mode='vector_boundary_roots', variables=['x'], newton_checks=[check]))
''')
        self.assertFalse(app.exception)
        self.assertTrue(any('not a final enclosure' in item.value for item in app.markdown))
        self.assertFalse(any(r'X_{\mathrm{final}}=' in item.value for item in app.latex))

    def test_many_final_matrices_are_paginated(self):
        app = self.app('''
items = [dict(box={'x': [str(i), str(i+1)]}, status='UNRESOLVED') for i in range(20)]
render_worked_solution(dict(mode='vector_boundary_roots', variables=['x'], root_vectors=items,
                           newton_checks=[], incomplete=True))
''')
        self.assertFalse(app.exception)
        self.assertEqual(sum('B_{' in item.value for item in app.latex), 3)
        self.assertTrue(any(r'X_{\mathrm{final}}=' in item.value for item in app.latex))
        self.assertTrue(any('coverage incomplete' in item.value for item in app.markdown))
        self.assertTrue(any('deferred' in item.value for item in app.warning))
        app.number_input[0].set_value(7).run()
        self.assertFalse(app.exception)
        self.assertEqual(sum('B_{' in item.value for item in app.latex), 2)


if __name__ == '__main__':
    unittest.main()
