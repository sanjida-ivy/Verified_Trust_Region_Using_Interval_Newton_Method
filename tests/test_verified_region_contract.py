"""The thesis workflow requires definedness, C1 and the nominal path jointly."""
import contextlib
from fractions import Fraction
import io
import unittest
from unittest.mock import patch

import sympy as sp

from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.rectangular_newton import rectangular_interval_newton
from Apply_Interval_Newton_Method.vector_newton import vector_interval_newton, krawczyk_image
from Apply_Interval_Newton_Method.verification import verify_execution_box
from ExecutionTracing.runtime import Interval, BudgetExceeded
from Find_Cont_Diff_Interval.nominal_path_region import find_nominal_path_region
from Verify.verification import verify_candidate_boxes


class VerifiedRegionContractTests(unittest.TestCase):
    def setUp(self):
        redirect = contextlib.redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def graph(self, source, nominal):
        return build_computation_graph(source, nominal, 'f')

    def region(self, graph, bounds, **kwargs):
        return find_nominal_path_region(graph, bounds, max_seconds=5, hard_timeout=False,
                                       max_subdivisions=kwargs.pop('max_subdivisions', 32), **kwargs)

    def verify(self, graph, bounds, **kwargs):
        return verify_candidate_boxes(graph, [{'box': {k: list(map(str, v)) for k, v in bounds.items()}}],
                                      seconds=5, max_subdivisions=kwargs.pop('max_subdivisions', 0), **kwargs)['boxes'][0]

    def test_sqrt_endpoint_is_safe_but_never_a_verified_region(self):
        graph = self.graph('import math\ndef f(x):\n return math.sqrt(x)', {'x': 1})
        region = self.region(graph, {'x': (0, 1)}, resolution='.125')
        self.assertTrue(region['candidate_boxes'])
        self.assertTrue(region['c1_certified'])
        self.assertTrue(region['unresolved_boxes'])
        self.assertTrue(all(Fraction(b['box']['x'][0]) > 0 for b in region['candidate_boxes']))
        row = self.verify(graph, {'x': (0, 1)})
        self.assertEqual(row['defined_outputs'], 'YES')
        self.assertEqual(row['nominal_path'], 'YES')
        self.assertEqual(row['smoothness'], 'UNKNOWN')
        self.assertEqual(row['verified_region'], 'UNKNOWN')
        self.assertIn('strictly positive', row['smoothness_reason'])

    def test_positive_sqrt_has_all_three_independent_guarantees(self):
        graph = self.graph('import math\ndef f(x):\n return math.sqrt(x)', {'x': 1})
        row = self.verify(graph, {'x': ('.25', 2)})
        self.assertEqual(row['verified_region'], 'CERTIFIED')
        self.assertEqual(row['smoothness'], 'YES')

    def test_safe_alternate_path_is_not_the_verified_nominal_region(self):
        graph = self.graph('def f(x):\n if x>0:\n  return x\n return -x', {'x': 1})
        row = self.verify(graph, {'x': (-2, -1)})
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertEqual(row['smoothness'], 'YES')
        self.assertEqual(row['nominal_path'], 'NO')
        self.assertEqual(row['verified_region'], 'UNKNOWN')

    def test_independent_verification_does_not_trust_candidate_c1_flag(self):
        graph = self.graph('def f(x):\n return abs(x)', {'x': 1})
        row = verify_candidate_boxes(graph, [{'box': {'x': ['-1', '1']}, 'c1_certified': True}],
                                     seconds=5, max_subdivisions=0)['boxes'][0]
        self.assertNotEqual(row['smoothness'], 'YES')
        self.assertNotEqual(row['verified_region'], 'CERTIFIED')

    def test_fixed_range_and_while_traces_prove_c1_region(self):
        for source, nominal, bounds in [
            ('def f(x):\n for i in range(2):\n  x+=1\n return x', 1, (0, 2)),
            ('def f(x):\n while x<3:\n  x+=1\n return x', 1.5, ('1.1', '1.9')),
        ]:
            with self.subTest(source=source):
                graph = self.graph(source, {'x': nominal})
                result = self.region(graph, {'x': bounds}, max_subdivisions=0)
                self.assertEqual(len(result['candidate_boxes']), 1)
                self.assertTrue(result['complete'])
                self.assertEqual(self.verify(graph, bounds={'x': bounds})['verified_region'], 'CERTIFIED')

    def test_nested_loop_constant_comparisons_and_break(self):
        source = ('def f(x):\n for i in range(3):\n  if i==1:\n   continue\n'
                  '  for j in range(2):\n   x+=1\n   if x>100:\n    break\n return x')
        graph = self.graph(source, {'x': 2})
        self.assertTrue(self.region(graph, {'x': (1, 3)}, max_subdivisions=0)['candidate_boxes'])
        self.assertEqual(self.verify(graph, {'x': (1, 3)})['verified_region'], 'CERTIFIED')

    def test_empty_variable_range_and_loop_kink_fail_closed(self):
        cases = [
            ('def f(x):\n for i in range(x):\n  x=1/0\n return x', 0, (0, 1)),
            ('def f(x):\n for i in range(2):\n  x=abs(x)\n return x', 1, (-1, 1)),
            ('def f(x):\n while x<3:\n  x+=1\n return x', 2.5, ('2.5', '3.5')),
        ]
        for source, nominal, bounds in cases:
            graph = self.graph(source, {'x': nominal})
            result = self.region(graph, {'x': bounds}, max_subdivisions=0)
            self.assertFalse(result['candidate_boxes'])
            self.assertTrue(result['unresolved_boxes'])

    def test_truth_guards_are_strict_even_when_negated(self):
        graph = self.graph('def f(x):\n if not x:\n  return 1\n return 2', {'x': 1})
        self.assertEqual(self.verify(graph, {'x': (1, 2)})['verified_region'], 'CERTIFIED')
        graph = self.graph('def f(x):\n if not x:\n  return 1\n return 2', {'x': 0})
        self.assertFalse(self.region(graph, {'x': (0, 0)})['candidate_boxes'])
        self.assertNotEqual(self.verify(graph, {'x': (0, 0)})['smoothness'], 'YES')

    def test_integer_input_at_one_point_does_not_prove_a_c1_range_bound(self):
        graph = self.graph('def f(n):\n for i in range(n):\n  pass\n return n', {'n': 2})
        result = self.region(graph, {'n': (2, 2)}, max_subdivisions=0)
        self.assertFalse(result['candidate_boxes'])
        self.assertTrue(result['unresolved_boxes'])
        row = self.verify(graph, {'n': (2, 2)})
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertNotEqual(row['smoothness'], 'YES')

    def test_disjoint_boundaries_are_enclosed_separately(self):
        graph = self.graph('def f(x):\n return 1/x+1/(x-1)', {'x': 2})
        records = identify_critical_operations(graph)
        roots = apply_joint_interval_newton(records, graph, {'x': (-2, 3)}, roots_only=True,
                                            hard_timeout=False, max_seconds=5)
        self.assertEqual({tuple(row['box']['x']) for row in roots['root_vectors']}, {('0', '0'), ('1', '1')})
        common = apply_coupled_boundary_newton(records, graph, {'x': (-2, 3)}, hard_timeout=False)
        self.assertEqual(common['status'], 'NO_ROOT')

    def test_output_zeros_require_explicit_selection(self):
        graph = self.graph('def f(x):\n return x-1', {'x': 0})
        boundaries = apply_coupled_boundary_newton([], graph, {'x': (-2, 2)}, hard_timeout=False)
        self.assertEqual(boundaries['equation_source'], 'critical_boundaries')
        self.assertFalse(boundaries['equations'])
        outputs = apply_coupled_boundary_newton([], graph, {'x': (-2, 2)}, hard_timeout=False,
                                                equation_source='program_outputs')
        self.assertTrue(outputs['certified_boxes'])
        self.assertEqual(outputs['equation_source'], 'program_outputs')

    def test_smoothness_budget_retains_every_unfinished_piece(self):
        graph = self.graph('def f(x):\n return x+1', {'x': 1})
        from Verify import verification
        original = verification.checkpoint
        def stop_c1(label):
            if label == 'verify.c1_piece':
                raise BudgetExceeded({'reason': 'test'})
            return original(label)
        with patch.object(verification, 'checkpoint', side_effect=stop_c1):
            row = self.verify(graph, {'x': (0, 2)})
        self.assertEqual(row['status'], 'CERTIFIED')
        self.assertEqual(row['nominal_path'], 'YES')
        self.assertEqual(row['verified_region'], 'UNKNOWN')
        self.assertEqual(row['smoothness_unresolved_pieces'][0]['exact_bounds'], row['box'])


class KrawczykFallbackTests(unittest.TestCase):
    def setUp(self):
        redirect = contextlib.redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        self.x, self.p = sp.symbols('x p', real=True)

    def test_fallback_proves_square_and_parametric_inclusion(self):
        with patch('Apply_Interval_Newton_Method.vector_newton.inverse_enclosure', side_effect=ValueError('unproved inverse')):
            square = vector_interval_newton([self.x**2-2], [self.x], {'x': ('1.3', '1.5')}, hard_timeout=False)
        self.assertTrue(square['root_verified'])
        self.assertEqual(square['existence_certificate']['kind'], 'KRAWCZYK_INCLUSION')
        self.assertIsNone(square['history'][0]['inverse_enclosure'])
        with patch('Apply_Interval_Newton_Method.rectangular_newton.inverse_enclosure', side_effect=ValueError('unproved inverse')):
            curve = rectangular_interval_newton([sp.sin(self.x)-self.p], [self.x, self.p],
                {'x': (-10, 10), 'p': (-2, 2)}, hard_timeout=False)
        self.assertTrue(curve['certified_boxes'])
        self.assertEqual(curve['certified_boxes'][0]['existence_certificate']['kind'], 'PARAMETRIC_KRAWCZYK_INCLUSION')

    def test_noncontractive_krawczyk_is_never_an_existence_certificate(self):
        # A regular midpoint does not prove regularity of the interval Jacobian.
        image, _, norm = krawczyk_image([[Interval(-1, 3)]], [Interval.point(0)],
                                       [Interval.point(0)], [Interval(-1, 1)])
        self.assertGreaterEqual(norm, 1)
        self.assertGreater(image[0].width, 0)
        with patch('Apply_Interval_Newton_Method.vector_newton.inverse_enclosure', side_effect=ValueError('unproved inverse')):
            result = vector_interval_newton([self.x**3-self.x], [self.x], {'x': (-2, 2)},
                                            max_iterations=1, hard_timeout=False)
        self.assertFalse(result['root_verified'])

    def test_krawczyk_exclusion_discards_only_root_free_box(self):
        with patch('Apply_Interval_Newton_Method.vector_newton.inverse_enclosure', side_effect=ValueError('unproved inverse')):
            result = vector_interval_newton([self.x+self.p-3, self.x-self.p+2], [self.x, self.p],
                {'x': (0, 2), 'p': (0, 2)}, hard_timeout=False)
        self.assertEqual(result['status'], 'NO_ROOT')
        self.assertFalse(result['root_verified'])
