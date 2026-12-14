"""Reproduce the four worked examples with the implemented solvers."""
import contextlib
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import sympy as sp
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from CriticalOperationDetection import identify_critical_operations
from PythonToComputationGraph import build_computation_graph

root = Path(__file__).resolve().parent
examples = [
    ('componentwise', 'def f(x,y):\n return 1/(x+y-3)', {'x': 4, 'y': 4}, {'x': (0,4), 'y': (0,4)}),
    ('matrix', 'def f(x,y):\n return x*x-2, y-x', {'x': 1.5, 'y': 1.5}, {'x': (1,2), 'y': (1,2)}),
    ('selected_block', 'def f(x,p):\n return x*x-p', {'x': 1.5, 'p': 2.5}, {'x': (1,2), 'p': (0,5)}),
    ('krawczyk', 'def f(x):\n return x*x-2', {'x': 1.5}, {'x': (0,2)}),
]
results = {}
with (root/'solver-trace.txt').open('w', encoding='utf-8') as trace, contextlib.redirect_stdout(trace):
    for name, source, nominal, bounds in examples:
        graph = build_computation_graph(source, nominal, 'f')
        records = identify_critical_operations(graph)
        if name == 'componentwise':
            result = apply_joint_interval_newton(records, graph, bounds, roots_only=True,
                refine_around_nominal=True, max_iterations=50, tolerance=1e-8,
                max_subdivisions=32, max_seconds=30, hard_timeout=False)
            assert not result['incomplete']
            assert result['subdivisions'] == 0
            assert result['root_vectors'][0]['box'] == {'x': ['0','3'], 'y': ['0','3']}
        else:
            result = apply_coupled_boundary_newton(records, graph, bounds,
                equation_source='program_outputs', tolerance=1e-8, max_iterations=50,
                max_subdivisions=32, max_seconds=30, hard_timeout=False)
            assert result['search_complete'] and result['certified_boxes']
        results[name] = dict(source=source, nominal=nominal, domains=bounds, result=result)

assert results['krawczyk']['result']['newton_checks'][0]['history'][0]['operator'] == 'KRAWCZYK'
assert results['matrix']['result']['newton_checks'][0]['history'][0]['operator'] == 'INTERVAL_NEWTON'
assert results['selected_block']['result']['status'] == 'VERIFIED_PATCH'
(root/'calculated-examples.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
for name, data in results.items():
    result = data['result']
    print('\n', name, result.get('status', result.get('mode')), 'splits:', result['subdivisions'])
    for check in result['newton_checks']:
        print('decision:', check['status'], 'certificate:', check.get('existence_certificate'))
        for i, h in enumerate(check.get('history', [])):
            print('k=',i, 'operator=',h.get('operator','COMPONENTWISE'))
            for key in ('box','midpoint','f_midpoint','jacobian','gradient','newton_box','intersection','contraction_norm'):
                if key in h:
                    def compact(value):
                        if isinstance(value, dict): return {k:compact(v) for k,v in value.items()}
                        if isinstance(value, list): return [compact(v) for v in value]
                        try: return str(value) if len(str(value))<25 else f'{float(Fraction(value)):.15g}'
                        except (ValueError,TypeError): return value
                    print(key, compact(h[key]))
