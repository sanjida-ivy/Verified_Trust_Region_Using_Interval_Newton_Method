"""Finite loop proofs must establish every guard and range bound."""
import unittest
from PythonToComputationGraph import build_computation_graph
from Verify import verify_candidate_intervals
from Verify.verification import _prove_path
from ExecutionTracing.runtime import Interval
from tests.test_conditional_sine_newton import SOURCE


class LoopVerificationTests(unittest.TestCase):
    def test_trace_is_indexed_once_instead_of_once_per_node(self):
        class CountedTrace(list):
            scans = 0
            def __iter__(self):
                self.scans += 1
                return super().__iter__()
        graph = build_computation_graph(
            'def f(x):\n for i in range(100):\n  x+=1\n return x', {'x': 1}, 'f')
        trace = CountedTrace(graph['execution_trace'])
        graph['execution_trace'] = trace
        _prove_path(graph, 'x', Interval(0, 2), graph['nominal_inputs'])
        self.assertEqual(trace.scans, 1)

    def check(self, source, nominal, bounds, entry='f', **options):
        graph = build_computation_graph(source, nominal, entry)
        candidates = {name: {'intervals': [{'lower': lo, 'upper': hi}]}
                      for name, (lo, hi) in bounds.items()}
        return verify_candidate_intervals(graph, candidates, **options)

    def test_conditional_sine_nominal_two_iterations(self):
        result = self.check(SOURCE, {'x': 2., 'p': .5},
                            {'x': (1.999, 2.001), 'p': (.499, .501)}, 'conditional_sine')
        self.assertEqual(result['totals']['CERTIFIED'], 2, result)
        for group in result['inputs'].values():
            self.assertEqual(group['intervals'][0]['nominal_path'], 'YES')

    def test_while_exhaustion_and_zero_iterations(self):
        source = 'def f(x):\n while x<3:\n  x+=1\n else:\n  x+=10\n return x'
        result = self.check(source, {'x': 2.5}, {'x': (2.1, 2.9)}, max_subdivisions=0)
        self.assertEqual(result['totals']['CERTIFIED'], 1, result)
        result = self.check(source, {'x': 4}, {'x': (3.1, 4.9)}, max_subdivisions=0)
        self.assertEqual(result['totals']['CERTIFIED'], 1, result)

    def test_unstable_iteration_count_fails_closed(self):
        source = 'def f(x):\n while x<3:\n  x+=1\n return x'
        result = self.check(source, {'x': 2.5}, {'x': (2.5, 3.5)}, max_subdivisions=0)
        self.assertEqual(result['totals']['UNKNOWN'], 1, result)

    def test_nested_range_continue_break_and_else(self):
        source = '''def f(x):
 for i in range(3):
  if i==1:
   continue
  for j in range(2):
   x+=1
   if x>100:
    break
 else:
  x+=10
 return x
'''
        result = self.check(source, {'x': 2}, {'x': (1, 3)}, max_subdivisions=0)
        self.assertEqual(result['totals']['CERTIFIED'], 1, result)

    def test_fixed_range_break(self):
        source = 'def f(x):\n for i in range(10):\n  x+=1\n  if x>3:\n   break\n return x'
        result = self.check(source, {'x': 2.5}, {'x': (2.1, 2.9)}, max_subdivisions=0)
        self.assertEqual(result['totals']['CERTIFIED'], 1, result)

    def test_variable_empty_range_cannot_hide_unsafe_body(self):
        source = 'def f(x):\n for i in range(x):\n  x=1/0\n return x'
        graph = build_computation_graph(source, {'x': 0}, 'f')
        with self.assertRaisesRegex(ValueError, 'Range bounds'):
            _prove_path(graph, 'x', Interval(0, 1), graph['nominal_inputs'])

    def test_nonterminating_region_stays_unknown(self):
        source = 'def f(x):\n while x<0:\n  x-=1\n return x'
        result = self.check(source, {'x': 1}, {'x': (-1, 1)}, seconds=.1, max_subdivisions=0)
        self.assertEqual(result['totals']['UNKNOWN'], 1, result)

    def test_loop_domain_violation_is_unsafe(self):
        source = 'def f(x):\n for i in range(2):\n  x=1/x\n return x'
        result = self.check(source, {'x': 1}, {'x': (-1, 1)}, max_subdivisions=0)
        self.assertEqual(result['totals']['UNSAFE'], 1, result)
