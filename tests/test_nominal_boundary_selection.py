"""Nominal markers select operation branches, independently of root feasibility."""
import copy
import unittest
from unittest.mock import patch

import sympy as sp

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.boundary_equations import boundary_equations
from Apply_Interval_Newton_Method.certified_system import apply_recorded_system
from UI.critical_boundary_rows import critical_boundary_rows


class NominalBoundarySelectionTests(unittest.TestCase):
    def detect(self, expression, nominal):
        arguments = ','.join(nominal)
        graph = build_computation_graph(f'import math\ndef f({arguments}):\n return {expression}', nominal, 'f')
        records = identify_critical_operations(graph)
        return graph, records, records[-1]['boundaries'][0]

    def test_abs_nominal_sign_passes_its_plain_formula_and_keeps_conditions_separately(self):
        x = sp.Symbol('x', real=True)
        for nominal, selected, root, excluded in ((3, 'x - 2 = 0', 2, -2), (-3, '-x - 2 = 0', -2, 2)):
            with self.subTest(nominal=nominal):
                graph, records, boundary = self.detect('1/(abs(x)-2)', {'x': nominal})
                branches = boundary['all_branch_combinations']
                active = [branch for branch in branches if branch['on_nominal_path'] is True]
                self.assertEqual(len(active), 1)
                self.assertEqual(active[0]['nominal_equation'], selected)
                expression = boundary_equations([records[-1]], graph, {'x': x}, nominal_only=True)[0]
                self.assertEqual(expression, x-2 if nominal > 0 else -x-2)
                self.assertFalse(expression.has(sp.Piecewise))
                self.assertTrue(active[0]['conditions'])
                self.assertEqual(expression.subs(x, root), 0)
                self.assertNotEqual(expression.subs(x, excluded), 0)
                self.assertNotEqual(expression.subs(x, nominal), 0)
                self.assertEqual(len(branches), 2)

    def test_nominal_path_does_not_depend_on_boundary_root_feasibility(self):
        _, records, boundary = self.detect('1/(1+abs(x))', {'x': 3})
        branch = next(item for item in boundary['all_branch_combinations'] if item['on_nominal_path'])
        self.assertEqual(branch['status'], 'Infeasible')
        self.assertEqual(branch['nominal_equation'], 'x + 1 = 0')
        row = critical_boundary_rows(records)[1]
        self.assertEqual(row['Nominal path'], 'Yes')

    def test_nested_and_independent_operations_select_one_actual_combination(self):
        for expression, expected in (
                ('1/(1+abs(w)+abs(x))', 'w - x + 1 = 0'),
                ('1/(1+abs(abs(x)))', '1 - x = 0')):
            with self.subTest(expression=expression):
                _, _, boundary = self.detect(expression, {'w': 2, 'x': -3})
                active = [branch for branch in boundary['all_branch_combinations'] if branch['on_nominal_path']]
                self.assertEqual(len(active), 1)
                self.assertEqual(active[0]['nominal_equation'], expected)

    def test_zero_and_selector_ties_follow_recorded_tie_breaks(self):
        for expression, nominal in (('1/(2+abs(x))', {'x': 0}),
                                    ('1/(2+min(w,x))', {'w': 1, 'x': 1}),
                                    ('1/(2+max(w,x))', {'w': 1, 'x': 1})):
            _, _, boundary = self.detect(expression, nominal)
            self.assertTrue(boundary['all_branch_combinations'][0]['on_nominal_path'])
            self.assertFalse(boundary['all_branch_combinations'][1]['on_nominal_path'])

    def test_integer_cells_use_the_recorded_nominal_integer(self):
        _, _, boundary = self.detect('1/(2+math.floor(w)+math.ceil(x))', {'w': 2.4, 'x': -1.6})
        branch = boundary['all_branch_combinations'][0]
        self.assertTrue(branch['on_nominal_path'])
        self.assertEqual(branch['nominal_parameters'], {'j0': 2, 'j1': -1})
        self.assertEqual(branch['nominal_equation'], '3 = 0')

    def test_degenerate_inverse_coefficient_selects_correct_nominal_algebraic_case(self):
        for value in (0, 1):
            _, _, boundary = self.detect('1/(w*math.log(x)+2)', {'w': value, 'x': 2})
            active = [branch for branch in boundary['all_branch_combinations'] if branch['on_nominal_path']]
            self.assertEqual(len(active), 1)
            self.assertEqual(active[0]['nominal_equation'] == '2 = 0', value == 0)

    def test_unknown_selection_is_not_replaced_by_all_branches(self):
        graph, records, _ = self.detect('1/(abs(x)-2)', {'x': 3})
        portable = copy.deepcopy(list(records))
        portable[-1]['boundaries'][0]['all_branch_combinations'][0]['on_nominal_path'] = None
        with self.assertRaisesRegex(ValueError, 'Nominal boundary selection is unresolved'):
            boundary_equations(portable, graph, {'x': sp.Symbol('x', real=True)}, nominal_only=True)

    def test_recorded_system_passes_only_marked_nominal_formulas_to_solver(self):
        graph, records, _ = self.detect('1/(abs(x)-2)', {'x': 3})
        x = sp.Symbol('x', real=True)
        with patch('Apply_Interval_Newton_Method.algorithm42.solve_algorithm42',
                   return_value={'status': 'COMPLETE'}) as solve:
            apply_recorded_system(records, graph, {'x': (-4, 4)}, nominal_only=True,
                                  algorithm_only=True, hard_timeout=False)
        equations = solve.call_args.args[0]
        self.assertEqual(equations[0], x)
        self.assertEqual(equations[1].subs(x, 2), 0)
        self.assertNotEqual(equations[1].subs(x, -2), 0)

    def test_mean_absolute_error_example_passes_exactly_four_plain_equations(self):
        source = ('import math\ndef Mean_Absolute_Error(w, x, y):\n'
                  ' a=math.sqrt(w)\n b=1/(1+abs(w+x))\n'
                  ' err=abs(w*x-y)\n return err\n'
                  'w=0.5\nx=2.0\ny=5.0\n'
                  'err=Mean_Absolute_Error(w,x,y)\nprint("MAE:",err)')
        graph = build_computation_graph(source, {'w': .5, 'x': 2., 'y': 5.}, 'Mean_Absolute_Error')
        records = identify_critical_operations(graph)
        w, x, y = sp.symbols('w x y', real=True)
        expected = [w, w+x, w+x+1, w*x-y]
        equations = boundary_equations(records, graph, {'w': w, 'x': x, 'y': y}, nominal_only=True)
        self.assertEqual(equations, expected)
        self.assertTrue(all(not expression.has(sp.Piecewise, sp.Abs) for expression in equations))
        with patch('Apply_Interval_Newton_Method.algorithm42.solve_algorithm42',
                   return_value={'status': 'COMPLETE'}) as solve:
            apply_recorded_system(records, graph, {'w': (-2, 6), 'x': (-2, 6), 'y': (-2, 6)},
                                  nominal_only=True, algorithm_only=True, hard_timeout=False)
        self.assertEqual(solve.call_args.args[0], expected)
