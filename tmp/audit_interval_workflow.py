"""Reproducible audit probes; does not modify production code."""
import contextlib
from fractions import Fraction
import io
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.verification import verify_execution_box
from Apply_Interval_Newton_Method.vector_workflow import apply_vector_interval_newton
from ExecutionTracing.runtime import Interval, pi_interval
from Apply_Interval_Newton_Method.vector_newton import evaluate_box
import sympy as sp
from Find_Cont_Diff_Interval.box_exclusion import interval_boxes_from_roots, certify_differentiable_candidates

results = {}
with contextlib.redirect_stdout(io.StringIO()):
    for operation in ('%', '//'):
        graph = build_computation_graph(f'def f(x=1.2):\n return x {operation} 1', {'x': 1.2}, 'f')
        box = {'x': ('1', '1.5')}
        try:
            verify_execution_box(graph, box)
            c1 = True
        except ValueError:
            c1 = False
        classified = apply_vector_interval_newton(graph, box, max_subdivisions=0)
        results[operation] = dict(c1_accepted=c1, certified_boxes=classified['certified_boxes'],
            left_limit='1' if operation == '%' else '0', value_at_one='0' if operation == '%' else '1')

    source = 'import math\ndef f(x=3):\n if x >= math.pi:\n  return x\n return x+1'
    graph = build_computation_graph(source, {'x': 3}, 'f')
    records = identify_critical_operations(graph)
    root = apply_coupled_boundary_newton(records, graph, {'x': (3, 4)}, max_subdivisions=4, max_seconds=2)
    certified = root['certified_boxes']
    results['pi_boundary'] = dict(equations=root['equations'], status=root['status'],
        certified_boxes=[item['box'] for item in certified],
        contains_true_pi=[Interval(*map(Fraction, item['box']['x'])).intersect(pi_interval()) is not None
                          for item in certified],
        constants=[node for node in graph['nodes'] if node['kind'] == 'constant'])

    graph = build_computation_graph('def f(x=0.2):\n if x >= 0.1:\n  return x\n return x+1', {'x': .2}, 'f')
    root = apply_coupled_boundary_newton(identify_critical_operations(graph), graph, {'x': (0, 1)}, max_seconds=2)
    constant = next(node for node in graph['nodes'] if node['kind'] == 'constant' and node['value'] == .1)
    results['literal_constant'] = dict(graph_constant_bounds=constant['nominal_bounds'], equations=root['equations'],
        root_status=root['status'], root_boxes=[item['box'] for item in root['certified_boxes']])

    x = sp.Symbol('x', real=True)
    def delayed_equations(*args, **kwargs):
        time.sleep(.05)
        return [x]
    started = time.monotonic()
    with patch('Apply_Interval_Newton_Method.coupled_boundaries.boundary_equations', delayed_equations):
        timed = apply_coupled_boundary_newton([], {'nominal_inputs': {'x': 0}}, {'x': (-1, 1)}, max_seconds=.001)
    results['preprocessing_time_budget'] = dict(requested_seconds=.001, wall_seconds=time.monotonic()-started,
                                              solver_reported_seconds=timed.get('elapsed_seconds'))

    source = ('import math\ndef conditional_sine(x,p):\n c=math.sin(x)-p\n'
              ' if c>=0:\n  y=c\n else:\n  y=c+1\n return y')
    graph = build_computation_graph(source, {'x': 2., 'p': .5}, 'conditional_sine')
    records = identify_critical_operations(graph)
    domains = {'x': (-100, 100), 'p': (-100, 100)}
    root = apply_coupled_boundary_newton(records, graph, domains, max_subdivisions=64, max_seconds=5)
    coverage = apply_joint_interval_newton(records, graph, domains, roots_only=True,
        refine_around_nominal=True, max_subdivisions=64, max_seconds=5)
    region = interval_boxes_from_roots(coverage, domains, nominal_inputs=graph['nominal_inputs'])
    checked = certify_differentiable_candidates(graph, region, max_subdivisions=64, max_seconds=5)
    results['conditional_sine'] = dict(root_status=root['status'], initial_domain=root['initial_box'],
        root_boxes=[item['box'] for item in root['certified_boxes']],
        parameter_variables=[item.get('parameter_variables') for item in root['certified_boxes']],
        boundary_boxes=len(coverage['root_vectors']), coverage_incomplete=coverage['incomplete'],
        region_boxes=checked['candidate_boxes'], unresolved_region_boxes=checked['unresolved_boxes'])
    x, p = sp.symbols('x p', real=True)
    results['conditional_sine']['certified_residual_bounds'] = [
        [str(value.lo), str(value.hi)] for item in checked['candidate_boxes']
        for value in [evaluate_box(sp.sin(x)-p, {x: Interval(*map(Fraction,item['box']['x'])),
                                                p: Interval(*map(Fraction,item['box']['p']))})]]

Path('tmp/interval_audit_probes.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
print(json.dumps(results, indent=2))
