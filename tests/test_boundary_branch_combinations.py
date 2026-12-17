"""Exhaustive visible derivations must survive infeasibility and merging."""
import json
import unittest

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from UI.critical_boundary_rows import critical_boundary_rows


class BoundaryBranchCombinationTests(unittest.TestCase):
    def branches(self, expression):
        graph = build_computation_graph('import math\ndef f(w,x):\n return '+expression,
                                         {'w': 2, 'x': 3}, 'f')
        records = identify_critical_operations(graph)
        boundary = records[-1]['boundaries'][0]
        self.assertEqual(boundary['branch_expansion_status'], 'COMPLETE',
                         boundary.get('branch_expansion_reason'))
        return boundary['all_branch_combinations'], records

    def test_requested_positive_abs_denominator_retains_both_equations(self):
        branches, records = self.branches('1/(1+abs(w+x))')
        self.assertEqual([branch['equation'] for branch in branches],
                         ['w + x + 1 = 0', '-w - x + 1 = 0'])
        self.assertEqual([branch['status'] for branch in branches], ['Infeasible', 'Infeasible'])
        self.assertIn('>=', branches[0]['condition'])
        self.assertIn('<', branches[1]['condition'])
        self.assertEqual(records[-1]['boundaries'][0]['boundary_function'], '1')
        portable = json.loads(json.dumps(records))
        rows = critical_boundary_rows(portable)
        self.assertEqual(len(rows), 3)  # Inner abs boundary plus both division branches.

    def test_independent_abs_operations_generate_cartesian_product(self):
        branches, _ = self.branches('1/(1+abs(w)+abs(x))')
        self.assertEqual(len(branches), 4)
        self.assertEqual(len({branch['equation'] for branch in branches}), 4)
        self.assertTrue(all(branch['status'] == 'Infeasible' for branch in branches))

    def test_nested_abs_keeps_impossible_combinations_and_duplicate_equations(self):
        branches, _ = self.branches('1/(1+abs(abs(w+x)))')
        self.assertEqual(len(branches), 4)
        self.assertEqual(len({branch['equation'] for branch in branches}), 2)
        self.assertTrue(all(branch['status'] == 'Infeasible' for branch in branches))
        self.assertIn('(w + x) >= (0)', branches[1]['condition'])
        self.assertIn('(w + x) < (0)', branches[1]['condition'])

    def test_nested_selectors_relu_and_comparisons_keep_all_combinations(self):
        for expression, expected in (
                ('1/(2+min(abs(w),abs(x)))', 8),
                ('1/(2+max(relu(w),abs(x)))', 8),
                ('1/(2+abs(w)+(x>0))', 4),
                ('1/(2+math.trunc(abs(w)))', 4)):
            with self.subTest(expression=expression):
                branches, _ = self.branches(expression)
                self.assertEqual(len(branches), expected)
                self.assertTrue(all(branch['equation'].endswith(' = 0') for branch in branches))

    def test_shared_occurrence_uses_consistent_branch_choices(self):
        graph = build_computation_graph('def f(x):\n a=abs(x)\n return 1/(1+a+a)', {'x': 2}, 'f')
        records = identify_critical_operations(graph)
        self.assertEqual(len(records[-1]['boundaries'][0]['all_branch_combinations']), 2)

    def test_integer_cells_are_visible_as_families(self):
        branches, records = self.branches('1/(2+math.floor(w)+math.ceil(x))')
        self.assertEqual(branches[0]['parameters'], ['j0', 'j1'])
        row = critical_boundary_rows([records[-1]])[0]
        self.assertIn('j0, j1 integer', row['Conditions'])
        self.assertIn('j0 + j1 + 2 = 0', row['Boundary equation'])

    def test_undefined_nested_branch_still_gets_a_row(self):
        branches, _ = self.branches('1/(2+math.floor(1/relu(w)))')
        self.assertEqual(len(branches), 2)
        self.assertEqual(branches[-1]['status'], 'Infeasible')
        self.assertIn('(0) != (0)', branches[-1]['condition'])

    def test_separate_calls_with_equal_arguments_keep_impossible_cross_choices(self):
        branches, _ = self.branches('1/(1+abs(w)+abs(w))')
        self.assertEqual(len(branches), 4)
        self.assertEqual(len({branch['equation'] for branch in branches}), 3)
