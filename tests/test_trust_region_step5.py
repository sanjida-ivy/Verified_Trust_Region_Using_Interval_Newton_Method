"""Step 5 forms epsilon-separated candidates; Step 6 proves their behavior."""
import contextlib
from fractions import Fraction as F
import io
import unittest
from unittest.mock import patch

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from ExecutionTracing.runtime import BudgetExceeded
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Find_Cont_Diff_Interval.nominal_path_region import determine_verified_trust_region


class DetermineTrustRegionTests(unittest.TestCase):
    def setUp(self):
        redirect = contextlib.redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def prepare(self, source, nominal, bounds):
        graph = build_computation_graph(source, nominal, 'f')
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, bounds,
            roots_only=True, max_seconds=5, max_subdivisions=32, hard_timeout=False)
        return graph, roots

    def form(self, graph, bounds, roots, **kwargs):
        return form_candidate_input_intervals(graph, bounds, roots, max_seconds=5,
                                              hard_timeout=False, **kwargs)

    def test_abs_example_has_exact_epsilon_margin_and_candidates_only(self):
        bounds = {'x': (-2, 2)}
        graph, roots = self.prepare('def f(x):\n return abs(x)', {'x': 1}, bounds)
        with patch('Apply_Interval_Newton_Method.joint_newton._root_vectors', side_effect=AssertionError('No root rerun')), patch('Verify.verification.verify_candidate_boxes', side_effect=AssertionError('Step 6 must wait')):
            result = self.form(graph, bounds, roots, epsilon='0.1')
        self.assertEqual([row['box']['x'] for row in result['candidate_boxes']], [['-2', '-1/10'], ['1/10', '2']])
        self.assertTrue(all(row['status'] == 'CANDIDATE' for row in result['candidate_boxes']))
        self.assertEqual(result['workflow_step'], 5)
        self.assertFalse(result['c1_certified'])
        self.assertEqual(result['trust_region_status'], 'NOT_VERIFIED')

    def test_nonpoint_root_enclosure_expands_both_endpoints(self):
        bounds = {'x': (-2, 4)}
        graph, roots = self.prepare('def f(x):\n return 1/(x-1)', {'x': 2}, bounds)
        roots['root_vectors'] = [dict(box={'x': ['9/10', '11/10']})]
        result = self.form(graph, bounds, roots, epsilon='0.1')
        self.assertEqual([row['box']['x'] for row in result['candidate_boxes']], [['-2', '4/5'], ['6/5', '4']])

    def test_multidimensional_margin_removes_joint_box_not_all_projections(self):
        bounds = {'x': (-1, 1), 'y': (-1, 1)}
        graph, roots = self.prepare('def f(x,y):\n return x+y', {'x': 0, 'y': 0}, bounds)
        roots['root_vectors'] = [dict(box={'x': ['0', '0'], 'y': ['0', '0']})]
        result = self.form(graph, bounds, roots, epsilon='0.1')
        area = sum((F(row['box']['x'][1])-F(row['box']['x'][0]))*(F(row['box']['y'][1])-F(row['box']['y'][0])) for row in result['candidate_boxes'])
        self.assertEqual(area, F(99, 25))
        for row in result['candidate_boxes']:
            gaps = [max(F(0), F(lo), -F(hi)) for lo, hi in row['box'].values()]
            self.assertGreaterEqual(max(gaps), F(1, 10))

    def test_output_zero_without_critical_boundaries_keeps_whole_domain(self):
        bounds = {'x': (-2, 4)}
        graph, roots = self.prepare('def f(x):\n return x-1', {'x': 0}, bounds)
        result = determine_verified_trust_region(graph, bounds, roots, epsilon='.1', hard_timeout=False)
        self.assertEqual(result['candidate_boxes'][0]['box'], roots['initial_box'])
        self.assertFalse(result['c1_certified'])

    def test_incomplete_coverage_defers_all_candidates(self):
        bounds = {'x': (-2, 4)}
        graph, roots = self.prepare('def f(x):\n return x+1', {'x': 0}, bounds)
        result = self.form(graph, bounds, dict(roots, incomplete=True))
        self.assertFalse(result['candidate_boxes'])
        self.assertFalse(result['complete'])
        self.assertEqual(result['unresolved_boxes'][0]['box'], roots['initial_box'])

    def test_multiple_boundaries_use_one_final_matrix(self):
        bounds = {'x': (-2, 4)}
        graph, roots = self.prepare('def f(x):\n return 1/x+1/(x-1)', {'x': 2}, bounds)
        result = self.form(graph, bounds, roots, epsilon='0.1')
        self.assertEqual(result['final_boundary_matrix'], {'x': ['0', '1']})
        self.assertEqual([row['box']['x'] for row in result['candidate_boxes']],
                         [['-2', '-1/10'], ['11/10', '4']])
        self.assertEqual(len(result['excluded_neighborhoods']), 1)

    def test_conditional_sine_manifold_certificate_enables_candidates(self):
        from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
        bounds = {'x': (-10, 10), 'p': (-10, 10)}
        source = 'import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n  return c\n return c+1'
        graph = build_computation_graph(source, {'x': 2, 'p': 0.5}, 'f')
        search = apply_generalized_interval_newton(identify_critical_operations(graph), graph,
            bounds, max_seconds=10, max_subdivisions=4, hard_timeout=False)
        result = self.form(graph, bounds, search['boundary_coverage_results'], epsilon='0.05')
        self.assertEqual(search['newton_results']['status'], 'COMPLETE')
        self.assertEqual(len(search['newton_results']['R_man']), 1)
        self.assertFalse(search['newton_results']['U'])
        self.assertEqual(search['newton_results']['R_man'][0]['parameter_variables'], ['x'])
        self.assertEqual(search['newton_results']['final_boundary_matrix'],
                         {'x': ['-10', '10'], 'p': ['-1', '1']})
        self.assertTrue(result['candidate_boxes'])
        self.assertTrue(result['newton_coverage_complete'])
        self.assertFalse(result['c1_certified'])

    def test_step5_reuses_stored_final_matrix_without_recomputing_hull(self):
        bounds = {'x': (-2, 4)}
        graph, roots = self.prepare('def f(x):\n return 1/x', {'x': 2}, bounds)
        roots['final_boundary_matrix'] = {'x': ['0', '1']}
        with patch('Find_Cont_Diff_Interval.box_exclusion.final_boundary_hull',
                   side_effect=AssertionError('Use the stored Step 4 matrix')):
            result = self.form(graph, bounds, roots, epsilon='0.1')
        self.assertEqual(result['final_boundary_matrix'], roots['final_boundary_matrix'])
        self.assertEqual([row['box']['x'] for row in result['candidate_boxes']],
                         [['-2', '-1/10'], ['11/10', '4']])

    def test_invalid_inputs_and_output_root_coverage_are_rejected(self):
        bounds = {'x': (-2, 4)}
        graph, roots = self.prepare('def f(x):\n return x+1', {'x': 0}, bounds)
        for wrong in (None, dict(roots, mode='coupled_boundary_roots')):
            with self.assertRaises(ValueError):
                self.form(graph, bounds, wrong)
        with self.assertRaises(ValueError):
            self.form(graph, {'x': (-3, 4)}, roots)
        for epsilon in (0, -1):
            with self.assertRaises(ValueError):
                self.form(graph, bounds, roots, epsilon=epsilon)

    def test_deadline_never_fabricates_candidate_or_verified_region(self):
        bounds = {'x': (-2, 4)}
        graph, roots = self.prepare('def f(x):\n return x+1', {'x': 0}, bounds)
        with patch('Apply_Interval_Newton_Method.bounded_analysis.checkpoint',
                   side_effect=BudgetExceeded({'reason': 'test deadline'})):
            result = form_candidate_input_intervals(graph, bounds, roots, max_seconds=1, hard_timeout=False)
        self.assertFalse(result['candidate_boxes'])
        self.assertEqual(result['unresolved_boxes'][0]['box'], roots['initial_box'])
        self.assertEqual(result['trust_region_status'], 'NOT_VERIFIED')
        self.assertFalse(result['complete'])
        self.assertTrue(result['newton_coverage_complete'])
        self.assertIn('candidate-formation', result['reason'])
