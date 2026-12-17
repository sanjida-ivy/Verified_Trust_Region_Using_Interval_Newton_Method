import json
import unittest

import sympy as sp

from CriticalOperationDetection import identify_critical_operations
from CriticalOperationDetection.resolved_boundaries import resolve_record_boundaries
from Apply_Interval_Newton_Method import apply_interval_newton
from Apply_Interval_Newton_Method.verification import boundary_equations
from PythonToComputationGraph import build_computation_graph


class ResolvedBoundaryRecordTests(unittest.TestCase):
    def detect(self, source, nominal):
        graph = build_computation_graph(source, nominal, 'f')
        return graph, identify_critical_operations(graph)

    def test_reciprocal_product_json_is_portable(self):
        graph, records = self.detect('def f(x0, x1):\n product = x0*x1\n result = 1.0/product\n return result',
                                     {'x0': 3, 'x1': 2})
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record['operation_expression'], '1.0 / product')
        self.assertEqual(record['b_i'], 'product')
        self.assertEqual(record['boundary_equations'], ['x0*x1 = 0'])
        self.assertEqual(record['variables'], ['x0', 'x1'])
        boundary = record['boundaries'][0]
        self.assertEqual(boundary['boundary_function'], 'x0*x1')
        self.assertEqual(boundary['resolution_status'], 'RESOLVED')
        self.assertTrue(boundary['expression'].startswith('n'))
        portable = json.loads(json.dumps(records))
        symbols = {name: sp.Symbol(name, real=True) for name in ('x0', 'x1')}
        equations = boundary_equations(portable, None, symbols)
        self.assertEqual(equations, [symbols['x0']*symbols['x1']])
        roots = apply_interval_newton(portable, graph, {'x0': (-4, 4), 'x1': (-4, 4)}, roots_only=True)
        check = next(check for check in roots['newton_checks'] if check['input'] == 'x0')
        self.assertEqual(check['function'], '2*x0')
        self.assertEqual(check['fixed_inputs'], {'x1': '2'})
        self.assertEqual(check['source_boundary_equations'], ['x0*x1 = 0'])
        self.assertEqual(check['exact_bounds'], ['0', '0'])

    def test_min_has_one_original_equation_and_one_selected_solve(self):
        from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton
        from UI.boundary_plot import newton_plot_data
        graph, records = self.detect('def f(x0, x1):\n return min(x0, x1)', {'x0': 1, 'x1': 2})
        self.assertEqual(records[0]['boundary_equations'], ['x0 - x1 = 0'])
        domains = {'x0': (-4, 4), 'x1': (-4, 4)}
        for variable, scalar, fixed, root in [('x0', 'x0 - 2', {'x1': '2'}, '2'),
                                               ('x1', '1 - x1', {'x0': '1'}, '1')]:
            result = apply_interval_newton(records, graph, domains, roots_only=True,
                                           root_variable=variable)
            self.assertEqual(len(result['newton_checks']), 1)
            check = result['newton_checks'][0]
            self.assertEqual(check['source_boundary_equations'], ['x0 - x1 = 0'])
            self.assertEqual(check['function'], scalar)
            self.assertEqual(check['fixed_inputs'], fixed)
            self.assertEqual(check['exact_bounds'], [root, root])
            candidates = candidates_from_newton(result, domains)
            other = 'x1' if variable == 'x0' else 'x0'
            self.assertEqual(candidates[other]['intervals'], [])
            self.assertEqual(set(newton_plot_data({'newton_results': result}, domains)), {variable})

    def test_reassignments_and_loop_occurrences_remain_distinct(self):
        _, records = self.detect('def f(x):\n c=x\n total=0\n for i in range(2):\n  c=c-1\n  total=total+abs(c)\n return total', {'x': 3})
        self.assertEqual([record['boundary_equations'] for record in records],
                         [['x - 1 = 0'], ['x - 2 = 0']])
        self.assertNotEqual(records[0]['occurrence_id'], records[1]['occurrence_id'])

    def test_multiple_boundaries_and_symbolic_functions_roundtrip(self):
        graph, records = self.detect('import math\ndef f(x):\n return math.asin(x/2)', {'x': 1})
        inverse = next(record for record in records if record['operation'] == 'asin')
        self.assertEqual(len(inverse['boundary_equations']), 2)
        self.assertEqual(inverse['boundary_resolution_status'], 'RESOLVED')
        _, nested = self.detect('def f(x):\n return 1/abs(x)', {'x': 2})
        x = sp.Symbol('x', real=True)
        self.assertEqual(boundary_equations(json.loads(json.dumps(nested)), None, {'x': x}), [x, x])
        self.assertEqual(nested[-1]['boundaries'][0]['original_boundary_function'], 'Abs(x)')

    def test_abs_zero_boundary_comes_from_both_internal_arithmetic_paths(self):
        source = 'from math import sqrt\ndef f(x):\n a=x+2\n abs_value=abs(a)\n r=1/abs_value\n return r+sqrt(x)'
        graph, records = self.detect(source, {'x': 4})
        denominator = next(record for record in records if record['operation'] == '/')
        self.assertEqual(denominator['boundary_equations'], ['x + 2 = 0'])
        boundary = denominator['boundaries'][0]
        self.assertEqual(boundary['boundary_function'], 'x + 2')
        self.assertEqual(boundary['arithmetic_boundary_function'], 'x + 2')
        self.assertEqual(boundary['original_boundary_equation'], 'Abs(x + 2) = 0')
        self.assertEqual(boundary['arithmetic_branches'], [
            {'function': '-x - 2', 'condition': 'x < -2', 'equation': '-x - 2 = 0'},
            {'function': 'x + 2', 'condition': 'x >= -2', 'equation': 'x + 2 = 0'},
        ])
        result = apply_interval_newton(records, graph, {'x': (-4, 4)}, roots_only=True)
        self.assertEqual(result['newton_checks'][1]['function'], 'x + 2')
        self.assertEqual(result['newton_checks'][1]['source_boundary_equations'], ['x + 2 = 0'])
        self.assertEqual(result['newton_checks'][1]['status'], 'VERIFIED_ROOT')
        self.assertEqual(result['newton_checks'][1]['exact_bounds'], ['-2', '-2'])

    def test_abs_shift_retains_distinct_guarded_equations(self):
        from Apply_Interval_Newton_Method import interval_newton
        graph, records = self.detect('def f(x):\n return 1/(abs(x+2)-1)', {'x': 2})
        boundary = records[-1]['boundaries'][0]
        self.assertNotIn('Abs(', boundary['boundary_function'])
        self.assertIn('Piecewise(', boundary['arithmetic_boundary_function'])
        x = sp.Symbol('x', real=True)
        equation = boundary_equations(json.loads(json.dumps(records)), None, {'x': x}, internal_arithmetic=True)[-1]
        for bounds, expected in [((-4, '-2.1'), '-3'), (('-1.9', 0), '-1')]:
            check = interval_newton(equation, x, bounds)
            self.assertEqual(check['status'], 'VERIFIED_ROOT')
            self.assertEqual(check['exact_bounds'], [expected, expected])
        check = interval_newton(equation, x, (-4, 4))
        self.assertEqual(check['status'], 'UNRESOLVED')
        self.assertIn('branch can switch', check['reason'])

    def test_nested_abs_and_fabs_do_not_freeze_the_nominal_branch(self):
        for expression in ('abs(abs(x+2))', 'math.fabs(x+2)'):
            for nominal in (-4, 2):
                _, records = self.detect(f'import math\ndef f(x):\n return 1/{expression}', {'x': nominal})
                self.assertEqual(records[-1]['boundary_equations'], ['x + 2 = 0'])
                self.assertEqual(records[-1]['boundaries'][0]['arithmetic_boundary_function'], 'x + 2')

    def test_positive_abs_denominator_has_no_boundary(self):
        graph, records = self.detect('def f(w, x):\n return 1/(2+abs(w+x))',
                                     {'w': 1, 'x': 2})
        boundary = records[-1]['boundaries'][0]
        self.assertEqual(records[0]['boundary_equations'], ['w + x = 0'])
        self.assertEqual(boundary['boundary_function'], '1')
        self.assertEqual(boundary['original_boundary_equation'], 'Abs(w + x) + 2 = 0')
        self.assertEqual(len(boundary['all_branch_combinations']), 2)
        self.assertTrue(all(branch['status'] == 'Infeasible' for branch in boundary['all_branch_combinations']))
        self.assertNotIn('No solution', boundary['boundary_display'])
        result = apply_interval_newton(records, graph, {'w': (-4, 4), 'x': (-4, 4)},
                                       roots_only=True, root_variable='x')
        search = result['boundary_searches'][-1]
        self.assertEqual(search['roots'], [])
        self.assertTrue(search['search_complete'])

    def test_shifted_abs_display_has_smooth_equations_and_guards(self):
        _, records = self.detect('def f(w, x):\n return 1/(abs(w+x)-2)',
                                 {'w': 1, 'x': 2})
        boundary = records[-1]['boundaries'][0]
        self.assertNotIn('Abs(', boundary['boundary_display'])
        self.assertIn('when', boundary['boundary_display'])
        self.assertIn('Piecewise(', boundary['boundary_function'])
        portable = json.loads(json.dumps(records))
        w, x = sp.symbols('w x', real=True)
        equation = boundary_equations(portable, None, {'w': w, 'x': x})[-1]
        for value in (-3, -2, -1, 0, 1, 2, 3):
            self.assertEqual(equation.subs({w: 0, x: value}) == 0, abs(value)-2 == 0)

    def test_square_root_of_abs_zero_reduces_recursively(self):
        _, records = self.detect('import math\ndef f(x):\n return 1/math.sqrt(abs(x+2))',
                                 {'x': 2})
        self.assertEqual(records[-1]['boundary_equations'], ['x + 2 = 0'])

    def test_integer_family_is_explicit_but_not_sent_as_scalar(self):
        graph, records = self.detect('import math\ndef f(x):\n return math.floor(x)', {'x': 1.5})
        boundary = records[0]['boundaries'][0]
        self.assertEqual(boundary['resolution_status'], 'PARAMETERIZED')
        self.assertEqual(boundary['parameters'], [{'name': 'k', 'domain': 'integers', 'exclude': [],
                                                  'argument': 'x', 'rounding': 'integer_values'}])
        self.assertIn('k', boundary['boundary_equation'])
        with self.assertRaisesRegex(ValueError, 'Enumerate'):
            boundary_equations(records, graph, {'x': sp.Symbol('x', real=True)})

    def test_failed_resolution_has_reason_and_no_guessed_equation(self):
        graph, _ = self.detect('def f(x):\n return abs(x)', {'x': 2})
        records = [{'boundaries': [{'expression': 'unknown_name', 'relation': '= 0'}]}]
        resolve_record_boundaries(records, graph)
        boundary = records[0]['boundaries'][0]
        self.assertEqual(boundary['resolution_status'], 'UNRESOLVED')
        self.assertIsNone(boundary['boundary_equation'])
        self.assertIn('Unknown intermediate', boundary['resolution_reason'])
        self.assertEqual(records[0]['boundary_equations'], [])
