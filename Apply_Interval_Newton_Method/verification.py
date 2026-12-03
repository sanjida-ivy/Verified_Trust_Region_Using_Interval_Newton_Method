"""Verified scalar coordinate regions; no joint multidimensional claims."""
import ast
from fractions import Fraction
import math

import sympy as sp
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS

from ExecutionTracing.nominal_executor import execute_with_nominal_inputs
from ExecutionTracing.runtime import (
    Interval, compare, evaluate_operation, truth, runtime_budget, RuntimeLimits,
    BudgetExceeded, ProvedViolation, checkpoint,
)
from Apply_Interval_Newton_Method.boundary_equations import boundary_equations
from Apply_Interval_Newton_Method.interval_newton import interval_newton, evaluate, interval_text
from Apply_Interval_Newton_Method.root_isolation import isolate_boundary_roots

STORED_BOUNDARY_EQUATIONS = True
PROVED_DOMAIN_EXCLUSIONS = True


def verify_execution(graph, name, candidate, nominal):
    """Prove a midpoint execution path and its scalar operations C1 on X.

    Every branch decision must be constant throughout X. Unknown operations,
    unstable selectors, integer crossings and variable-input loops fail closed.
    """
    source_tree = ast.parse(graph['source'])
    scope = source_tree if graph['entry_point'] is None else next(
        node for node in source_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == graph['entry_point'])
    if any(isinstance(node, (ast.For, ast.While)) for node in ast.walk(scope)):
        raise ValueError('Variable-input loop verification is unsupported.')
    incoming = {}
    for edge in graph['edges']:
        if edge['kind'] == 'data':
            incoming.setdefault(edge['target'], []).append((edge['operand'], edge['source']))
    branch_decisions = {event['condition_id']: event['taken']
                        for event in graph['execution_trace'] if event['event'] == 'branch'}
    values = {}
    for node in graph['nodes']:
        checkpoint('verify.program_interval')
        if node.get('piecewise_owner'):
            continue
        kind, node_id = node['kind'], node['id']
        if kind == 'input':
            values[node_id] = candidate if node['label'] == name else Interval.point(nominal[node['label']])
            continue
        if kind == 'constant':
            values[node_id] = Interval(*(Fraction(value) for value in node['nominal_bounds']))
            continue
        references = node.get('operands')
        if references is None:
            references = [ref for _, ref in sorted(incoming.get(node_id, []))]
        arguments = [values[ref] for ref in references]
        if kind in ('assignment', 'output') and len(arguments) == 1:
            values[node_id] = arguments[0]
            continue
        operation = node.get('operation', node['label'])
        if kind == 'comparison':
            if references[0] != references[1] and (arguments[0]-arguments[1]).contains_zero():
                raise ValueError('A comparison switching boundary is not excluded.')
            values[node_id] = compare(operation, *arguments)
            if node_id in branch_decisions and truth(values[node_id]) != branch_decisions[node_id]:
                raise ValueError('Execution path is not stable throughout the interval.')
            continue
        if kind != 'operation':
            raise ValueError(f'Unsupported node: {kind}')
        argument = arguments[0]
        if operation in ('abs', 'fabs', 'relu') and argument.contains_zero():
            raise ValueError('An absolute-value/ReLU boundary is not excluded.')
        if operation == 'sqrt' and argument.hi <= 0:
            reason = ('Square-root argument is strictly negative throughout the interval: outside the real domain.'
                      if argument.hi < 0 else
                      'Square-root argument is nonpositive throughout the interval: no continuously differentiable region.')
            raise ProvedViolation(reason)
        if operation == 'sqrt' and argument.lo <= 0:
            raise ValueError('Square root requires a strictly positive argument for this C1 proof.')
        if operation in ('asin', 'acos') and not (-1 < argument.lo <= argument.hi < 1):
            raise ValueError('Inverse trig derivative boundary is not excluded.')
        if operation in ('min', 'max'):
            selected = any(all(i == j or references[i] == references[j] or
                               (value.hi < other.lo if operation == 'min' else value.lo > other.hi)
                               for j, other in enumerate(arguments))
                           for i, value in enumerate(arguments))
            if not selected:
                raise ValueError('Cannot prove a fixed smooth min/max selection.')
        if operation in ('floor', 'ceil', 'trunc'):
            raise ValueError('Integer/discontinuous operations are not supported by this C1 verifier.')
        values[node_id] = evaluate_operation(operation, arguments)
    path = []
    for event in graph['execution_trace']:
        if event['event'] == 'branch':
            taken = truth(values[event['condition_id']])
            if taken != event['taken']:
                raise ValueError('Execution path is not stable throughout the interval.')
            path.append((event.get('line'), taken))
    if not graph['outputs']:
        raise ValueError('No numerical output is available for verification.')
    for output in graph['outputs']:
        if output not in values:
            raise ValueError('Final output was not verified.')
    return tuple(path)


def _closed(left, right):
    """Round retained endpoints inward when exposing them as doubles to plots."""
    lo, hi = float(left), float(right)
    if Fraction(lo) < left:
        lo = math.nextafter(lo, math.inf)
    if Fraction(hi) > right:
        hi = math.nextafter(hi, -math.inf)
    if lo > hi:
        return None
    return {'lower': lo, 'upper': hi,
            'interval': f'[{lo:.17g}, {hi:.17g}]',
            'exact_bounds': [str(Fraction(lo)), str(Fraction(hi))]}


def verify_intervals(records, graph, domains, epsilon, tolerance, max_iterations, max_subdivisions,
                     *, candidate_intervals=None, differentiation_method='Symbolic Differentiation'):
    epsilon, tolerance = Fraction(str(epsilon)), Fraction(str(tolerance))
    if epsilon <= 0 or tolerance <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError('Epsilon, tolerance and maximum iterations must be positive.')
    if type(max_subdivisions) is not int or max_subdivisions < 0:
        raise ValueError('Maximum subdivisions must be a nonnegative integer.')
    symbols = {name: sp.Symbol(name, real=True) for name in domains}
    nominal = graph['nominal_inputs']
    if candidate_intervals is not None:
        if set(candidate_intervals) != set(domains):
            raise ValueError('Prepare candidate intervals for every input first.')
        for name, group in candidate_intervals.items():
            lower, upper = (Fraction(str(value)) for value in domains[name])
            for item in group['intervals']:
                left, right = Fraction(item['lower']), Fraction(item['upper'])
                if not lower <= left <= right <= upper:
                    raise ValueError(f'Candidate interval for {name} must lie within D.')
    fixed = {symbols[name]: sp.Rational(value) for name, value in nominal.items()}
    output = {'verified_intervals': {}, 'excluded_boundaries': {}, 'unresolved': {},
              'excluded_domains': {}, 'newton_checks': [], 'status': 'VERIFIED', 'scope': 'Coordinate intervals; other inputs fixed nominal.',
              'differentiation_method': differentiation_method}
    for name, variable in symbols.items():
        domain = Interval(*(Fraction(str(value)) for value in domains[name]))
        if not domain.lo <= Fraction(nominal[name]) <= domain.hi:
            raise ValueError(f'Nominal {name} must lie within D.')
        try:
            equations = boundary_equations(records, graph, symbols, internal_arithmetic=True,
                variable=variable, bounds=(domain.lo, domain.hi),
                fixed_inputs={other:value for other,value in fixed.items() if other != variable})
            functions = list(dict.fromkeys(equation.subs({other:value for other,value in fixed.items() if other != variable}) for equation in equations))
        except (ValueError, ArithmeticError, NotImplementedError) as error:
            output['verified_intervals'][name] = {'intervals': [], 'reason': str(error)}
            output['unresolved'][name] = [{'interval': interval_text(domain), 'reason': str(error)}]
            output['excluded_boundaries'][name] = []
            output['excluded_domains'][name] = []
            continue
        roots, uncertain, verified = [], [], []
        remaining = max_subdivisions
        output['excluded_boundaries'][name] = roots
        output['unresolved'][name] = uncertain
        excluded_domains = output['excluded_domains'][name] = []

        def split(box, pending, reason):
            nonlocal remaining
            if remaining and box.width > tolerance:
                remaining -= 1
                pending.extend((Interval(box.lo, box.mid), Interval(box.mid, box.hi)))
            else:
                uncertain.append({'interval': interval_text(box), 'exact_bounds': [str(box.lo), str(box.hi)],
                                  'reason': reason})

        try:
            with runtime_budget(RuntimeLimits(seconds=ANALYSIS_SECONDS), nominal):
                for equation in (functions if candidate_intervals is None else ()):
                    search = isolate_boundary_roots(equation, variable, (domain.lo, domain.hi),
                                                    tolerance, max_iterations, remaining, differentiation_method=differentiation_method)
                    remaining -= search['subdivisions']
                    for check in search['newton_checks']:
                        check.update(input=name)
                        output['newton_checks'].append(check)
                    roots.extend({'function': str(equation), 'interval': root['interval'],
                                  'exact_bounds': root['exact_bounds'], 'status': 'VERIFIED_ROOT'}
                                 for root in search['roots'])
                    uncertain.extend(search['unresolved_intervals'])
                # Exclude both proved roots and still-possible boundary regions.
                exclusions = sorted((Fraction(item['exact_bounds'][0])-epsilon,
                                     Fraction(item['exact_bounds'][1])+epsilon)
                                    for item in roots+uncertain)
                candidates, cursor = [], domain.lo
                for left, right in exclusions:
                    if cursor <= min(left, domain.hi):
                        candidates.append(Interval(cursor, min(left, domain.hi)))
                    cursor = max(cursor, right)
                if cursor <= domain.hi:
                    candidates.append(Interval(cursor, domain.hi))
                if candidate_intervals is not None:
                    group = candidate_intervals[name]
                    candidates = [Interval(Fraction(item['lower']), Fraction(item['upper']))
                                  for item in group['intervals']]
                    if group.get('reason') and not candidates:
                        uncertain.append({'interval': interval_text(domain), 'reason': group['reason']})
                pending = candidates
                while pending:
                    box = pending.pop()
                    try:
                        # Check all supplied equations, then the actual path on this piece.
                        evidence = []
                        for equation in functions:
                            if evaluate(equation, variable, box).contains_zero():
                                check = interval_newton(equation, variable, (box.lo, box.hi), tolerance, max_iterations, differentiation_method=differentiation_method)
                                if check['status'] != 'NO_ROOT':
                                    raise ValueError(f'Boundary exclusion unresolved: {equation}')
                            evidence.append(str(equation))
                        midpoint_inputs = dict(nominal, **{name: box.mid})
                        local = execute_with_nominal_inputs(graph['source'], midpoint_inputs, graph['entry_point'])
                        path = verify_execution(local, name, box, nominal)
                        item = _closed(box.lo, box.hi)
                        if item:
                            item.update(status='VERIFIED', contains_nominal=box.lo <= Fraction(nominal[name]) <= box.hi,
                                        path=list(path), boundaries_excluded=evidence)
                            verified.append(item)
                    except BudgetExceeded:
                        raise
                    except (ValueError, ArithmeticError, TypeError, KeyError, StopIteration, RecursionError) as error:
                        # A failed midpoint is not proof about the whole interval.
                        # Re-evaluate the known graph with interval inputs; branch
                        # decisions are checked before any downstream rejection.
                        violation = None
                        if violation is None:
                            try:
                                verify_execution(graph, name, box, nominal)
                            except BudgetExceeded:
                                raise
                            except ProvedViolation as proved:
                                violation = proved
                            except (ValueError, ArithmeticError, TypeError, KeyError, StopIteration, RecursionError):
                                pass
                        if violation is not None:
                            excluded_domains.append({'interval': interval_text(box),
                                'exact_bounds': [str(box.lo), str(box.hi)],
                                'status': 'EXCLUDED_DOMAIN', 'reason': str(violation)})
                        else:
                            split(box, pending, str(error))
        except (ValueError, ArithmeticError, TypeError, RecursionError) as error:
            uncertain.append({'interval': interval_text(domain), 'reason': f'Incomplete analysis: {error}'})
        verified.sort(key=lambda item: item['lower'])
        connected = []
        for item in verified:
            if connected and connected[-1]['upper'] == item['lower'] and connected[-1]['path'] == item['path']:
                previous = connected[-1]
                previous['upper'] = item['upper']
                previous['exact_bounds'][1] = item['exact_bounds'][1]
                previous['interval'] = f"[{previous['lower']:.17g}, {item['upper']:.17g}]"
                previous['contains_nominal'] |= item['contains_nominal']
            else:
                connected.append(item)
        output['verified_intervals'][name] = {'intervals': connected,
                                              'reason': '' if verified else 'No interval could be verified.'}
        if uncertain:
            output['status'] = 'PARTIAL' if any(output['verified_intervals'][key]['intervals']
                                               for key in output['verified_intervals']) else 'UNRESOLVED'
    any_verified = any(item['intervals'] for item in output['verified_intervals'].values())
    if any(output['unresolved'].values()):
        output['status'] = 'PARTIAL' if any_verified else 'UNRESOLVED'
    elif not all(item['intervals'] for item in output['verified_intervals'].values()):
        output['status'] = 'NO_VERIFIED_INTERVAL'
    return output



from Find_Cont_Diff_Interval.differentiable_interval import _inward_float

def find_differentiable_intervals(boundary_plot, domains, epsilon=1e-6):
    """Return all closed intervals outside epsilon neighborhoods of known roots.

    Boundary candidates come from coordinate slices; these are not C1 proofs.
    """
    if not math.isfinite(float(epsilon)) or float(epsilon) <= 0:
        raise ValueError('Epsilon must be finite and positive.')
    epsilon = Fraction(str(epsilon))
    results = {}
    for name, bounds in domains.items():
        lower, upper = (Fraction(str(bound)) for bound in bounds)
        if lower > upper:
            raise ValueError(f'D[{name}] lower bound exceeds its upper bound.')
        details = boundary_plot[name]
        if details['unresolved'] or details['continuous']:
            results[name] = {'intervals': [], 'reason': 'Boundary analysis is incomplete or non-isolated.'}
            continue
        points = sorted({Fraction(float(point)) for point in details['points']
                         if lower <= Fraction(float(point)) <= upper})
        intervals = []

        def retain(left, right):
            if left > right:
                return
            left, right = _inward_float(left, True), _inward_float(right, False)
            if left <= right:
                intervals.append({'lower': left, 'upper': right,
                                  'interval': f'[{left:.17g}, {right:.17g}]'})

        cursor = lower
        for point in points:
            retain(cursor, min(point-epsilon, upper))
            cursor = max(cursor, point+epsilon)
        retain(cursor, upper)
        results[name] = {'intervals': intervals,
                         'reason': '' if intervals else 'No closed intervals remain for this epsilon.'}
    return results
