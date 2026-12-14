"""Joint box search for coupled roots or the recorded C1 program path."""
from fractions import Fraction
from collections import deque
import time

import sympy as sp

from ExecutionTracing.runtime import RuntimeLimits, runtime_budget, checkpoint, BudgetExceeded
from CriticalOperationDetection.symbolic_expression import _expression, _graph_resolver
from .vector_newton import box_intervals, exact_box, vector_interval_newton
from .verification import verify_execution_box
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SAMPLES, MAX_SUBDIVISIONS
from .bounded_analysis import bounded_analysis

EPSILON_BOX_CANDIDATES = True
ORIGINAL_VERIFY_PROCEDURE = True
JOINT_EXCLUSION_GRAPH = True


@bounded_analysis('workflow')
def apply_vector_interval_newton(graph, input_domains, *, task='Differentiable boxes',
                                 equations=None, tolerance=1e-8, max_iterations=50,
                                 max_subdivisions=256, max_seconds=60,
                                 differentiation_method='Symbolic Differentiation'):
    """Search with one shared time/subdivision budget and retain every unknown.

    Differentiable-box search proves the nominal path jointly; it does not
    solve a collection of boundary surfaces as an isolated root.
    Coupled-root search uses the supplied equations, or graph
    outputs when equations is absent. Graph-derived roots require path proof.
    """
    if task not in ('Differentiable boxes', 'Coupled roots'):
        raise ValueError('Unknown vector task.')
    if set(input_domains) != set(graph['nominal_inputs']) or not input_domains:
        raise ValueError('Supply a domain for every nominal input.')
    tolerance = Fraction(str(tolerance))
    if tolerance <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError('Tolerance and maximum iterations must be positive.')
    if type(max_subdivisions) is not int or max_subdivisions < 0:
        raise ValueError('Maximum subdivisions must be nonnegative.')
    limits = RuntimeLimits(seconds=max_seconds)
    names = list(graph['nominal_inputs'])
    symbols = {name: sp.Symbol(name, real=True) for name in names}
    derived = not equations
    expressions = []
    if task == 'Coupled roots':
        if derived:
            expand = _graph_resolver(graph, symbols)
            expressions = [expand(output) for output in graph['outputs']]
        else:
            expressions = [_expression(eq, symbols) for eq in equations]
        if len(expressions) != len(names):
            from .rectangular_newton import rectangular_interval_newton
            return rectangular_interval_newton(
                expressions, list(symbols.values()), input_domains, tolerance=tolerance,
                max_iterations=max_iterations, max_subdivisions=max_subdivisions, max_seconds=max_seconds,
                box_validator=(lambda box: verify_execution_box(graph, box)) if derived else None,
                differentiation_method=differentiation_method)
    pending = deque([box_intervals(input_domains)])
    certified, excluded, unresolved, checks = [], [], [], []
    subdivisions = 0
    started = time.monotonic()
    active = None

    def unknown(box, reason):
        unresolved.append(dict(box=exact_box(box), reason=reason))

    try:
        with runtime_budget(limits):
            while pending:
                # Fairly explore both sides of switches and poles. Depth
                # first search can spend its entire budget near one boundary
                # before reaching a valid output root elsewhere in D.
                active = pending.popleft()
                checkpoint('vector.box_search')
                reason = ''
                if task == 'Differentiable boxes':
                    try:
                        path = verify_execution_box(graph, active)
                        certified.append(dict(box=exact_box(active), status='CERTIFIED',
                                              path=[list(item) for item in path],
                                              reason='All outputs are defined and C1; the recorded path is stable jointly.'))
                        active = None
                        continue
                    except BudgetExceeded:
                        raise
                    except (ValueError, ArithmeticError, TypeError, KeyError) as error:
                        reason = str(error)
                else:
                    remaining = max_seconds - (time.monotonic() - started)
                    if remaining <= 0:
                        raise BudgetExceeded({'reason': 'Shared vector time limit reached.'})
                    result = vector_interval_newton(
                        expressions, list(symbols.values()), active, tolerance, max_iterations,
                        max_seconds=remaining,
                        box_validator=(lambda box: verify_execution_box(graph, box)) if derived else None,
                        differentiation_method=differentiation_method)
                    checks.append(result)
                    if result['status'] == 'NO_ROOT':
                        excluded.append(dict(box=exact_box(active), reason=result['reason']))
                        active = None
                        continue
                    if result['root_verified']:
                        certified.append(result)
                        active = None
                        continue
                    active = box_intervals(result['box'])
                    reason = result['reason']
                widest = max(active, key=lambda name: active[name].width)
                if subdivisions >= max_subdivisions or active[widest].width <= tolerance:
                    stop = 'Subdivision limit reached.' if subdivisions >= max_subdivisions else 'Minimum box width reached.'
                    unknown(active, stop + ' ' + reason)
                else:
                    from ExecutionTracing.runtime import Interval
                    interval = active[widest]
                    left, right = dict(active), dict(active)
                    left[widest] = Interval(interval.lo, interval.mid)
                    right[widest] = Interval(interval.mid, interval.hi)
                    pending.extend((right, left))
                    subdivisions += 1
                active = None
    except BudgetExceeded:
        for box in ([active] if active is not None else []) + list(pending):
            unknown(box, 'Shared vector time limit reached.')
    return dict(mode='vector_boxes' if task == 'Differentiable boxes' else 'vector_roots',
                task=task, variables=names, initial_box=exact_box(box_intervals(input_domains)),
                equations=list(map(str, expressions)), certified_boxes=certified,
                excluded_boxes=excluded, unresolved_boxes=unresolved, newton_checks=checks,
                search_complete=not unresolved, subdivisions=subdivisions,
                elapsed_seconds=time.monotonic()-started,
                scope=('Joint C1 boxes on the recorded nominal path. Other paths remain unresolved.'
                       if task == 'Differentiable boxes' else
                       'Coupled zero equations on joint boxes.' +
                       (' Graph-derived equations require recorded-path validity.' if derived else
                        ' Explicit equations are independent of program smoothness.')))


def verify_vector_boxes(graph, result, *, max_seconds=ANALYSIS_SECONDS,
                        max_samples=MAX_SAMPLES, max_subdivisions=MAX_SUBDIVISIONS):
    """Use the original Verify engine, upgraded to simultaneous interval boxes."""
    if result.get('mode') not in ('vector_boxes', 'vector_interval_candidates'):
        raise ValueError('Vector box verification requires differentiable-box results.')
    from Verify.verification import verify_candidate_boxes
    checked = verify_candidate_boxes(graph, result.get('candidate_boxes', result.get('certified_boxes', [])),
                                      seconds=max_seconds, max_samples=max_samples,
                                      max_subdivisions=max_subdivisions)
    checked['excluded_neighborhoods'] = result.get('excluded_neighborhoods', [])
    checked['epsilon'] = result.get('epsilon')
    return checked
