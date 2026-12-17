"""Registry coverage and zero-set/domain preservation for nested primitives."""
import json
import math
import unittest

import sympy as sp

from CriticalOperationDetection import identify_critical_operations
from CriticalOperationDetection.boundary_simplification import SUPPORTED_OPERATIONS
from CriticalOperationDetection.critical_registry import CRITICAL_OPERATIONS
from PythonToComputationGraph import build_computation_graph
from Apply_Interval_Newton_Method.boundary_equations import boundary_equations, ParameterFamilyLimit


class GeneralBoundarySimplificationTests(unittest.TestCase):
    def detect(self, expression, nominal=None):
        graph = build_computation_graph('import math\ndef f(x):\n return '+expression,
                                         nominal or {'x': .4}, 'f')
        records = identify_critical_operations(graph)
        return graph, records

    def equation(self, expression, domains=None, nominal=None):
        graph, records = self.detect(expression, nominal)
        x = sp.Symbol('x', real=True)
        portable = json.loads(json.dumps([records[-1]]))
        return boundary_equations(portable, None, {'x': x}, input_domains=domains)[0], x, records[-1]

    def test_every_registered_operation_can_occur_inside_a_boundary(self):
        examples = {
            '/': 'x/2', '//': 'x//2', '%': 'x%2', 'sqrt': 'math.sqrt(x)',
            'log': 'math.log(x)', 'log10': 'math.log10(x)', 'abs': 'abs(x)',
            'fabs': 'math.fabs(x)', 'relu': 'relu(x)', 'min': 'min(x,2)',
            'max': 'max(x,2)', '**': 'x**0.5', 'pow': 'pow(x,0.5)',
            'asin': 'math.asin(x)', 'acos': 'math.acos(x)', 'tan': 'math.tan(x)',
            'floor': 'math.floor(x)', 'ceil': 'math.ceil(x)', 'trunc': 'math.trunc(x)',
            **{op: f'(x {op} 1)' for op in ('<', '<=', '>', '>=', '==', '!=')},
        }
        self.assertEqual(set(examples), set(CRITICAL_OPERATIONS))
        self.assertEqual(set(examples), set(SUPPORTED_OPERATIONS))
        for operation, expression in examples.items():
            with self.subTest(operation=operation):
                _, records = self.detect(f'1/(2+({expression}))')
                for record in records:
                    for boundary in record['boundaries']:
                        self.assertNotEqual(boundary['resolution_status'], 'UNRESOLVED',
                                            boundary['resolution_reason'])
                        self.assertEqual(boundary['branch_expansion_status'], 'COMPLETE',
                                         boundary.get('branch_expansion_reason'))
                        self.assertTrue(boundary['all_branch_combinations'])
                        self.assertEqual(boundary['nominal_selection_status'], 'COMPLETE')
                x = sp.Symbol('x', real=True)
                equations = boundary_equations(records, None, {'x': x},
                    input_domains={'x': (-3, 3)}, nominal_only=True)
                self.assertTrue(all(not equation.free_symbols-{x} for equation in equations))

    def test_inverse_rules_preserve_expected_roots(self):
        for expression, root in (
                ('1/(math.sqrt(x)-2)', sp.Integer(4)),
                ('1/math.log(x)', sp.Integer(1)),
                ('1/math.log10(x)', sp.Integer(1)),
                ('1/math.asin(x)', sp.Integer(0)),
                ('1/(math.acos(x)-math.pi/2)', sp.Integer(0)),
                ('1/(pow(x, 0.5)-2)', sp.Integer(4)),
                ('1/(1/x-2)', sp.Rational(1, 2))):
            with self.subTest(expression=expression):
                equation, x, _ = self.equation(expression)
                self.assertEqual(sp.simplify(equation.subs(x, root)), 0)
                self.assertNotEqual(sp.simplify(equation.subs(x, 3)), 0)
                self.assertFalse(equation.has(sp.log, sp.asin, sp.acos))

    def test_squaring_does_not_introduce_negative_sqrt_target(self):
        equation, _, record = self.equation('1/(math.sqrt(x)+2)')
        self.assertEqual(equation, 1)
        branch = record['boundaries'][0]['all_branch_combinations'][0]
        self.assertIn('x - 4', branch['equation'])
        self.assertEqual(branch['status'], 'Infeasible')

    def test_cancelled_division_keeps_its_domain(self):
        equation, x, _ = self.equation('abs(x/x-1)')
        self.assertEqual(equation.subs(x, 2), 0)
        self.assertNotEqual(equation.subs(x, 0), 0)

    def test_variable_power_is_explicitly_domain_guarded(self):
        equation, x, record = self.equation('1/(x**x-2)')
        boundary = record['boundaries'][0]
        self.assertEqual(boundary['simplification_status'], 'DOMAIN_GUARDED')
        self.assertTrue(boundary['remaining_domain_operations'])
        self.assertNotEqual(equation.subs(x, -1), 0)

    def test_rounding_and_remainder_families_preserve_zero_sets(self):
        for inner, function, target in (
                ('math.floor(x)', math.floor, 1), ('math.ceil(x)', math.ceil, 1),
                ('math.trunc(x)', math.trunc, -1), ('x//2', lambda x: x//2, -1),
                ('x%2', lambda x: x%2, 1), ('x%-2', lambda x: x%-2, -1),
                ('math.floor(abs(x))', lambda x: math.floor(abs(x)), 1),
                ('math.floor(math.ceil(x)/2)', lambda x: math.floor(math.ceil(x)/2), 1)):
            with self.subTest(inner=inner):
                # Choose a nominal point away from the denominator zero.
                nominal = next(value for value in (.4, -.4, 2.4, -2.4) if function(value) != target)
                equation, x, _ = self.equation(f'1/(({inner})-({target}))', {'x': (-3, 3)}, {'x': nominal})
                self.assertEqual(equation.free_symbols - {x}, set())
                for value in (sp.Rational(n, 2) for n in range(-6, 7)):
                    actual = sp.simplify(equation.subs(x, value)) == 0
                    self.assertEqual(actual, function(float(value)) == target, (inner, value))

    def test_scalar_enumeration_matches_coupled_union(self):
        graph, records = self.detect('1/(math.floor(x)-1)')
        x = sp.Symbol('x', real=True)
        members = boundary_equations([records[-1]], graph, {'x': x}, variable=x, bounds=(-3, 3))
        union = boundary_equations([records[-1]], graph, {'x': x}, input_domains={'x': (-3, 3)})[0]
        for value in (-3, -1, 0, 1, 2, 3):
            self.assertEqual(any(member.subs(x, value) == 0 for member in members), union.subs(x, value) == 0)

    def test_unbounded_integer_cells_are_not_frozen_to_nominal(self):
        graph, records = self.detect('1/(math.floor(1/x)-3)')
        x = sp.Symbol('x', real=True)
        with self.assertRaises(ParameterFamilyLimit):
            boundary_equations([records[-1]], graph, {'x': x}, input_domains={'x': (-1, 1)})

    def test_rounding_a_square_root_includes_zero_endpoint(self):
        equation, x, _ = self.equation('1/(math.floor(math.sqrt(x))-1)', {'x': (0, 4)}, {'x': 0})
        for value in (0, 1, 2, 3, 4):
            self.assertEqual(equation.subs(x, value) == 0, math.floor(math.sqrt(value)) == 1)

    def test_three_nested_domain_and_branch_operations(self):
        equation, x, _ = self.equation('1/math.sqrt(abs(math.log(x)))')
        self.assertEqual(sp.simplify(equation.subs(x, 1)), 0)
        for value in (-1, 0, 2):
            self.assertNotEqual(equation.subs(x, value), 0)

