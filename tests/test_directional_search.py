"""Independent side expansion, per-increment Newton, and safe combination tests."""
import unittest
from fractions import Fraction as F
from unittest.mock import patch
from PythonToComputationGraph import build_computation_graph as build
from CriticalOperationDetection import identify_critical_operations as detect
from Find_Non_Differentiable_Points.trust_region_verifier import find_verified_trust_region as find, certify_box
from Find_Non_Differentiable_Points.trust_region_verifier import BoundaryEvaluator, METHODS


class DirectionalSearchTests(unittest.TestCase):
    def setup_case(self, expression='1/x', nominal=None, source=None):
        nominal = nominal or {'x': 1}
        source = source or 'import math\ndef f('+','.join(nominal)+'):\n return '+expression
        graph = build(source, nominal, 'f')
        return graph, detect(graph)

    def test_independent_1d_sides_and_final_combination(self):
        g, records = self.setup_case('1/(x*(x-3))')
        for method in METHODS:
            result = find(g, records, {'x': (-2, 5)}, differentiation_method=method)
            left, right = result['left_region_box']['x'], result['right_region_box']['x']
            self.assertEqual(left[1], 1)
            self.assertEqual(right[0], 1)
            self.assertGreater(left[0], 0)
            self.assertLess(right[1], 3)
            self.assertEqual(result['region']['x'], (left[0], right[1]))
            self.assertEqual(result['combination_status'], 'CERTIFIED')
            for label in ('left', 'right'):
                state = result['directional_regions'][label]
                self.assertTrue(state['certified'])
                self.assertEqual(state['certificate']['box'], state['region'])
                history = state['safe_region_list']
                for a, b in zip(history, history[1:]):
                    self.assertLessEqual(b['x'][0], a['x'][0])
                    self.assertGreaterEqual(b['x'][1], a['x'][1])

    def test_newton_precedes_certification_at_every_increment(self):
        g, records = self.setup_case()
        for method in METHODS:
            result = find(g, records, {'x': (0, 4)}, differentiation_method=method)
            increments = [e for e in result['search_events'] if e['phase'].startswith(('left:', 'right:'))]
            self.assertTrue(increments)
            for event in increments:
                self.assertEqual(event['stages'], ['INTERVAL_NEWTON_ANALYSIS', 'WHOLE_BOX_CERTIFICATION'])
                evidence = [item for item in result['newton_checks'] if item['candidate_id'] == event['candidate_id']]
                self.assertTrue(evidence)
                self.assertTrue(all(item['executed_method'] == method for item in evidence))
                self.assertTrue(all(item['box'] == event['box'] for item in evidence))
            safe_increments = [c for c in result['checks'] if c['phase'].endswith(':increment') and c['certified']]
            self.assertTrue(safe_increments)
            self.assertTrue(all(c['newton_checks'] for c in safe_increments))

    def test_blocked_left_does_not_stop_right(self):
        g, records = self.setup_case()
        result = find(g, records, {'x': (0, '6.125')})
        self.assertEqual(result['right_region_box']['x'][1], F('6.125'))
        self.assertGreater(result['left_region_box']['x'][0], 0)
        self.assertEqual(result['per_face']['x:upper']['stop_reason'], 'SEARCH_LIMIT')
        self.assertNotEqual(result['per_face']['x:lower']['stop_reason'], 'SEARCH_LIMIT')

    def test_initial_region_is_split_about_nominal(self):
        g, records = self.setup_case()
        result = find(g, records, {'x': ('1/2', 2)})
        self.assertEqual(result['left_safe_region_list'][0], {'x': (F(7, 8), F(1))})
        self.assertEqual(result['right_safe_region_list'][0], {'x': (F(1), F(9, 8))})
        phases = [e['phase'] for e in result['search_events']]
        self.assertIn('left:seed', phases)
        self.assertIn('right:seed', phases)
        for phase in ('left:seed', 'right:seed'):
            self.assertTrue(next(c for c in result['checks'] if c['phase'] == phase)['newton_checks'])

    def test_coupled_sides_cannot_be_blindly_combined(self):
        g, records = self.setup_case('1/(1+x-y)', {'x': 0, 'y': 0})
        result = find(g, records, {'x': (-1, 1), 'y': (-1, 1)})
        self.assertTrue(result['certified'])
        self.assertTrue(result['directional_regions']['left']['certified'])
        self.assertTrue(result['directional_regions']['right']['certified'])
        self.assertEqual(result['combination_status'], 'PARTIAL')
        self.assertTrue(result['combination_failures'])
        combined = result['combined_candidate']
        self.assertLessEqual(1+combined['x'][0]-combined['y'][1], 0)
        saved = result['region']
        self.assertGreater(1+saved['x'][0]-saved['y'][1], 0)
        self.assertTrue(certify_box(BoundaryEvaluator(g), records, saved)['certified'])

    def test_branch_example_keeps_independent_states(self):
        source = 'def f(x,T):\n h=x-T\n if x>T:\n  result=x\n else:\n  result=T\n return result'
        g, records = self.setup_case(nominal={'x': 1, 'T': .5}, source=source)
        for method in METHODS:
            result = find(g, records, {'x': (-2, 3), 'T': (-2, 3)}, differentiation_method=method)
            left, right = result['left_region_box'], result['right_region_box']
            self.assertEqual(left['x'][1], 1)
            self.assertEqual(left['T'][1], F(1, 2))
            self.assertEqual(right['x'][0], 1)
            self.assertEqual(right['T'][0], F(1, 2))
            self.assertGreater(left['x'][0], F(1, 2))
            self.assertLess(left['x'][0], F(3, 4))
            self.assertGreater(right['T'][1], F(3, 4))
            self.assertLess(right['T'][1], 1)
            self.assertEqual(left['T'][0], -2)
            self.assertEqual(right['x'][1], 3)
            self.assertGreater(result['region']['x'][0], result['region']['T'][1])
            self.assertEqual(result['combination_status'], 'PARTIAL')

    def test_newton_root_or_unknown_is_not_the_safe_region(self):
        g, records = self.setup_case('1/((x-1)**2)', {'x': 2})
        result = find(g, records, {'x': (-2, 4)})
        self.assertTrue(result['certified'])
        self.assertGreater(result['region']['x'][0], 1)
        self.assertEqual(result['region']['x'][1], 4)
        self.assertTrue(any(c['status'] == 'ROOT_ENCLOSURE' for c in result['newton_checks']))
        for box in result['combined_safe_region_list']:
            self.assertLessEqual(box['x'][0], 2)
            self.assertGreaterEqual(box['x'][1], 2)
        g, records = self.setup_case('1/(math.sqrt(x)+1)')
        for method in METHODS:
            result = find(g, records, {'x': (0, 3)}, differentiation_method=method)
            self.assertTrue(result['certified'])
            self.assertEqual(result['region']['x'][0], 0)
            self.assertTrue(result['derivative_backend_limitations'])
            self.assertTrue(any(c['status'] == 'UNRESOLVED' for c in result['newton_checks']))

    def test_no_root_claim_cannot_override_failed_whole_box_check(self):
        g, records = self.setup_case()
        with patch('Find_Non_Differentiable_Points.trust_region_verifier.isolate_root', return_value={'status': 'NO_ROOT', 'steps': []}):
            result = find(g, records, {'x': (-2, 2)})
        self.assertGreater(result['region']['x'][0], 0)
        self.assertTrue(any(not c['certified'] for c in result['checks']))

    def test_shared_newton_limit_keeps_last_complete_certificate(self):
        g, records = self.setup_case()
        result = find(g, records, {'x': (-2, 2)}, policy={'max_newton_steps': 2})
        self.assertTrue(result['certified'])
        self.assertFalse(result['search_complete'])
        self.assertEqual(result['newton_count'], 2)
        self.assertEqual(result['certificate']['box'], result['region'])
        self.assertEqual(result['directional_regions']['left']['certificate']['box'], result['left_region_box'])

    def test_fixed_inputs_and_singletons_remain_fixed(self):
        g, records = self.setup_case('x+y', {'x': 1, 'y': 2})
        result = find(g, records, {'x': (1, 1), 'y': (0, 4)}, uncertain_inputs=[])
        self.assertEqual(result['region'], {'x': (1, 1), 'y': (2, 2)})
        self.assertTrue(all(state['search_complete'] for state in result['directional_regions'].values()))
        self.assertTrue(result['search_complete'])


    def test_timeout_recovers_side_certificates_and_only_last_joint_box(self):
        import subprocess
        import tempfile
        import pickle
        from pathlib import Path
        from unittest.mock import MagicMock
        from Find_Non_Differentiable_Points.trust_region_verifier import run_verification, _worker
        g, records = self.setup_case('1/(1+x-y)', {'x': 0, 'y': 0})
        def interrupted(command, **options):
            request, output = command[-2:]
            _worker(request, output)
            Path(output).write_bytes(b'interrupted final candidate')
            process = MagicMock()
            process.wait.side_effect = subprocess.TimeoutExpired(command, 1)
            process.poll.return_value = 0
            process.returncode = 0
            return process
        with patch('Find_Non_Differentiable_Points.trust_region_verifier.subprocess.Popen', side_effect=interrupted):
            result = run_verification(g, records, 0, '1/4', {'x': (-1, 1), 'y': (-1, 1)})
        self.assertTrue(result['certified'])
        self.assertFalse(result['search_complete'])
        self.assertEqual(result['certificate']['box'], result['region'])
        self.assertEqual(result['combination_status'], 'INCOMPLETE')
        for state in result['directional_regions'].values():
            self.assertTrue(state['certified'])
            self.assertEqual(state['certificate']['box'], state['region'])
        self.assertGreater(1+result['region']['x'][0]-result['region']['y'][1], 0)
