"""Regression cases for every correctness finding in the source audit."""
import contextlib
from fractions import Fraction
import io
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import sympy as sp
from CriticalOperationDetection import identify_critical_operations
from CriticalOperationDetection.symbolic_expression import _graph_resolver
from PythonToComputationGraph import build_computation_graph
from Apply_Interval_Newton_Method.bounded_analysis import bounded_analysis
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.vector_newton import vector_interval_newton
from Apply_Interval_Newton_Method.verification import verify_execution_box
from ExecutionTracing.runtime import pi_interval


@bounded_analysis('vector_roots')
def slow_preprocessing(bounds, marker, *, max_seconds=1):
    # Importable by the worker: proves a non-cooperative symbolic-like task
    # actually started and is then terminated by its supervising deadline.
    Path(marker).write_text('started',encoding='utf-8')
    time.sleep(10)
    raise AssertionError('The deadline must terminate this worker.')


class AuditCorrectionTests(unittest.TestCase):
    def setUp(self):
        capture=contextlib.redirect_stdout(io.StringIO())
        capture.__enter__()
        self.addCleanup(capture.__exit__,None,None,None)

    def roots(self, source, nominal, bounds):
        graph=build_computation_graph(source,nominal,'f')
        result=apply_coupled_boundary_newton(identify_critical_operations(graph),graph,bounds,max_seconds=5)
        self.assertEqual(result['status'],'VERIFIED_ROOT')
        return graph,result

    def test_float_constant_uses_exact_execution_value(self):
        graph,result=self.roots('def f(x):\n if x>=0.1:\n  return x\n return x+1',{'x':.2},{'x':(0,1)})
        constant=next(n for n in graph['nodes'] if n['kind']=='constant' and n['value']==.1)
        self.assertEqual(result['certified_boxes'][0]['box']['x'],constant['nominal_bounds'])

    def test_pi_is_not_replaced_by_a_display_decimal(self):
        _,result=self.roots('import math\ndef f(x):\n if x>=math.pi:\n  return x\n return x+1',{'x':3},{'x':(3,4)})
        lo,hi=map(Fraction,result['certified_boxes'][0]['box']['x'])
        self.assertLessEqual(lo,pi_interval().lo)
        self.assertGreaterEqual(hi,pi_interval().hi)
        self.assertIn('pi',result['equations'][0])

    def test_unknown_nonpoint_constant_is_not_silently_scalarized(self):
        graph=dict(nodes=[dict(id='n1',kind='constant',label='approximate',expression='approximate',value=.1,
                               nominal_bounds=['0','1'])],edges=[])
        with self.assertRaisesRegex(ValueError,'non-point'):
            _graph_resolver(graph,{})('n1')

    def test_modulo_and_floor_division_endpoints_rejected(self):
        for expression in ('x%1','x//1'):
            graph=build_computation_graph(f'def f(x):\n return {expression}',{'x':1.2},'f')
            for bounds in ((1,'1.5'),(1,1)):
                with self.assertRaisesRegex(ValueError,'integer quotient boundary'):
                    verify_execution_box(graph,{'x':bounds})
            verify_execution_box(graph,{'x':('1.1','1.5')})

    def test_negated_truth_guard_still_excludes_zero(self):
        source='def f(x):\n if not x:\n  return 1\n return 0'
        graph=build_computation_graph(source,{'x':0},'f')
        with self.assertRaisesRegex(ValueError,'truth switching boundary'):
            verify_execution_box(graph,{'x':(0,0)})
        graph=build_computation_graph(source,{'x':1},'f')
        verify_execution_box(graph,{'x':(1,2)})

    def test_hard_deadline_covers_noncooperative_preprocessing(self):
        with tempfile.TemporaryDirectory() as directory:
            marker=str(Path(directory)/'started.txt')
            started=time.monotonic()
            result=slow_preprocessing({'x':(-1,1)},marker,max_seconds=1.5)
            elapsed=time.monotonic()-started
            self.assertTrue(Path(marker).exists(),'The worker must reach the slow operation.')
            self.assertLess(elapsed,4)
            self.assertFalse(result['search_complete'])
            self.assertFalse(result['root_verified'])
            self.assertEqual(result['unresolved_boxes'][0]['box'],{'x':['-1','1']})
            self.assertGreaterEqual(result['elapsed_seconds'],1)

    def test_preprocessing_is_included_in_reported_elapsed_time(self):
        x=sp.Symbol('x',real=True)
        def delayed(*args,**kwargs):
            time.sleep(.05)
            return [x]
        with patch('Apply_Interval_Newton_Method.coupled_boundaries.boundary_equations',delayed):
            result=apply_coupled_boundary_newton([],{'nominal_inputs':{'x':0}}, {'x':(-1,1)},
                max_seconds=.01,hard_timeout=False)
        self.assertFalse(result['root_verified'])
        self.assertFalse(result['search_complete'])
        self.assertGreaterEqual(result['elapsed_seconds'],.04)

    def test_tiny_budget_never_fabricates_empty_root_set(self):
        x=sp.Symbol('x',real=True)
        result=vector_interval_newton([x-1],[x],{'x':(0,2)},max_seconds=.001)
        self.assertEqual(result['status'],'UNRESOLVED')
        self.assertFalse(result['certified_boxes'])
        self.assertFalse(result['search_complete'])
        self.assertTrue(result['unresolved_boxes'])

    def test_source_error_remains_an_error(self):
        x=sp.Symbol('x',real=True)
        with self.assertRaises(ValueError):
            vector_interval_newton([x],[x],{'y':(0,2)},max_seconds=5)
