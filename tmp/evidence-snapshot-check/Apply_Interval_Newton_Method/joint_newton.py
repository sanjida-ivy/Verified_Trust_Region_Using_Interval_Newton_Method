"""Automatic multivariate boundary Newton and joint interval-box certificates.

Each critical boundary is a surface g_i(x)=0. Its interval gradient contracts
an n-dimensional boundary enclosure with all other coordinate ranges retained
in the Newton residual. Different surfaces are never intersected as if they
were simultaneous equations. Program C1/path proof certifies retained boxes.
"""
from fractions import Fraction
import time

import sympy as sp

from ExecutionTracing.runtime import (
    Interval, RuntimeLimits, runtime_budget, checkpoint, BudgetExceeded, _outward_grid,
)
from .boundary_equations import boundary_equations
from .interval_newton import evaluate
from .vector_newton import box_intervals, exact_box, evaluate_box, _smooth
from .verification import verify_execution_box
from .terminal_trace import matrix as print_matrix, vector as print_vector, scalar as format_scalar
from .bounded_analysis import bounded_analysis

RECURSIVE_JOINT_ROOT_SEARCH = True
BOUNDARY_DEPENDENCY_SCHEMA = 3


def isolate_boundary_boxes(expression, variables, bounds, *, tolerance=1e-8,
                           max_iterations=50, max_subdivisions=256, derivatives=None, refine_around=None,
                           differentiation_method='Symbolic Differentiation'):
    """Interval Newton followed by bisection/retry on unresolved joint boxes.

    Only coordinates occurring in the boundary are split. A regular gradient
    gives an implicit-surface enclosure; unrestricted coordinates keep their
    complete ranges. Every unfinished box is retained when a limit is hit.
    Called inside the workflow's shared runtime budget.
    """
    from collections import deque
    tolerance = Fraction(str(tolerance))
    initial = box_intervals(bounds)
    derivatives = derivatives if derivatives is not None else {}
    pending = deque([initial])
    roots, unresolved, checks, excluded = [], [], [], []
    subdivisions, active = 0, None
    # As in the scalar isolator, poles are not roots. Search the numerator
    # where useful, then establish definedness of the original boundary on
    # every retained root enclosure.
    numerator, denominator = sp.fraction(sp.together(expression))
    transformed = bool(denominator.free_symbols & set(variables))
    search_equation = numerator if transformed else expression
    relevant = [str(v) for v in variables if v in search_equation.free_symbols]

    def retain(box, reason):
        unresolved.append(dict(equation=str(expression), initial_box=exact_box(initial), box=exact_box(box),
                               status='UNRESOLVED', reason=reason, root_verified=False))

    try:
        while pending:
            active = pending.popleft()
            checkpoint('joint.root_isolation')
            if search_equation == 0:
                retain(active, 'The boundary is identically zero; its roots are non-isolated.')
                active = None
                continue
            check = boundary_newton_box(search_equation, variables, active,
                                        max_iterations=max_iterations, derivatives=derivatives,
                                        differentiation_method=differentiation_method)
            check.update(equation=str(expression), search_equation=str(search_equation),
                         denominator_condition=str(denominator) if transformed else None,
                         check_id=len(checks), disposition='PENDING')
            checks.append(check)
            if check['status'] == 'NO_BOUNDARY':
                check['disposition'] = 'NO_BOUNDARY'
                excluded.append(dict(box=exact_box(active), reason=check['reason']))
                active = None
                continue
            contracted = box_intervals(check['box'])
            # A nonzero interval gradient component permits an implicit
            # surface. This does not claim existence of an isolated root.
            regular = check['status'] == 'BOUNDARY_ENCLOSURE' and any(
                component is not None and not (Fraction(component[0]) <= 0 <= Fraction(component[1]))
                for component in check['gradient'])
            if regular and transformed:
                try:
                    evaluate_box(expression, {v: contracted[str(v)] for v in variables})
                except BudgetExceeded:
                    raise
                except (ValueError, ArithmeticError, TypeError, NotImplementedError) as error:
                    regular = False
                    check['reason'] = 'The original boundary is not proved defined: ' + str(error)
            refine = False
            if regular and refine_around is not None and all(
                    contracted[name].lo <= Fraction(str(value)) <= contracted[name].hi
                    for name, value in refine_around.items()):
                # Refine only when the nominal point is proved off this
                # boundary. Otherwise a regular surface enclosure is retained.
                try:
                    point = {v: Interval.point(Fraction(str(refine_around[str(v)]))) for v in variables}
                    refine = not evaluate_box(expression, point).contains_zero()
                except BudgetExceeded:
                    raise
                except (ValueError, ArithmeticError, TypeError, NotImplementedError):
                    pass
            if regular and not refine:
                check['disposition'] = 'BOUNDARY'
                roots.append(check)
                active = None
                continue
            split_name = max(relevant, key=lambda name: contracted[name].width) if relevant else None
            if split_name is None or subdivisions >= max_subdivisions or contracted[split_name].width <= tolerance:
                reason = ('Subdivision limit reached.' if subdivisions >= max_subdivisions else
                          'Minimum dependent-coordinate width reached without resolving the boundary.')
                check['disposition'] = 'UNRESOLVED'
                retain(contracted, reason + ' ' + check['reason'])
            else:
                interval = contracted[split_name]
                left, right = dict(contracted), dict(contracted)
                left[split_name] = Interval(interval.lo, interval.mid)
                right[split_name] = Interval(interval.mid, interval.hi)
                pending.extend((left, right))
                check['disposition'] = 'SUBDIVIDED'
                subdivisions += 1
            active = None
    except BudgetExceeded:
        for box in ([active] if active is not None else []) + list(pending):
            retain(box, 'Shared root-search time limit reached.')
        for check in checks:
            if check['disposition'] == 'PENDING':
                check['disposition'] = 'UNRESOLVED'
    return dict(equation=str(expression), roots=roots, unresolved_boxes=unresolved,
                newton_checks=checks, excluded_boxes=excluded, subdivisions=subdivisions,
                search_complete=not unresolved)


def _root_vectors(records, graph, initial, symbols, *, tolerance, max_iterations,
                  max_subdivisions, max_seconds, refine_around_nominal=False,
                  differentiation_method='Symbolic Differentiation'):
    names = list(symbols)
    equations, errors, searches, checks, vectors = [], [], [], [], []
    derivatives, seen = {}, set()
    started = time.monotonic()
    timed_out = False
    with runtime_budget(RuntimeLimits(seconds=max_seconds)):
        try:
            for index, record in enumerate(records):
                checkpoint('joint.boundary_equations')
                try:
                    equations.extend(boundary_equations([record], graph, symbols, internal_arithmetic=True))
                except BudgetExceeded:
                    raise
                except (ValueError, ArithmeticError, NotImplementedError) as error:
                    errors.append(dict(record=index, reason=str(error)))
            for equation in equations:
                search = isolate_boundary_boxes(equation, list(symbols.values()), initial,
                    tolerance=tolerance, max_iterations=max_iterations,
                    max_subdivisions=max(0, max_subdivisions-sum(item['subdivisions'] for item in searches)),
                    derivatives=derivatives,
                    refine_around=graph['nominal_inputs'] if refine_around_nominal else None,
                    differentiation_method=differentiation_method)
                searches.append(search)
                checks.extend(search['newton_checks'])
        except BudgetExceeded:
            timed_out = True

    # A timeout can occur between equations or during extraction, before a
    # local search has a chance to retain its pending boxes. Explicitly cover
    # those obligations too; an incomplete flag alone is not an enclosure.
    processed = len(searches)
    unprocessed = equations[processed:]
    def unknown_search(equation, reason):
        item = dict(equation=str(equation), box=exact_box(initial),
                    status='UNRESOLVED', reason=reason, root_verified=False)
        return dict(equation=str(equation), roots=[], unresolved_boxes=[item],
                    excluded_boxes=[], newton_checks=[], subdivisions=0,
                    search_complete=False)

    for equation in unprocessed:
        searches.append(unknown_search(equation, 'Phase deadline reached before this boundary search completed.'))
    for error in errors:
        searches.append(unknown_search('Unresolved boundary extraction',
            'Boundary extraction failed: ' + error['reason']))
    if timed_out:
        # Extraction itself may have stopped before an equation was known.
        # Retaining D is safe also when all known equations were processed.
        searches.append(unknown_search('Unresolved boundary coverage',
            'Phase deadline reached; unprocessed boundary obligations retain the full input domain.'))

    for search in searches:
        equation = search['equation']
        try:
            dependencies = sp.sympify(equation, locals=symbols).free_symbols
        except (ValueError, TypeError, SyntaxError):
            dependencies = set(symbols.values())
        for item in search['roots'] + search['unresolved_boxes']:
            key = (item['equation'], tuple(tuple(item['box'][name]) for name in names))
            if key not in seen:
                seen.add(key)
                vectors.append(dict(equation=item['equation'], box=item['box'],
                    vector=[item['box'][name] for name in names],
                    root_variables=[name for name, symbol in symbols.items() if symbol in dependencies],
                    free_variables=[name for name, symbol in symbols.items() if symbol not in dependencies],
                    status=item['status'], reason=item.get('reason', ''), root_verified=False))
    return dict(mode='vector_boundary_roots', variables=names, dimension=len(names),
                initial_box=exact_box(initial), root_vectors=vectors, newton_checks=checks,
                equations=list(dict.fromkeys(map(str, equations))),
                boundary_semantics='union_of_individual_zero_sets',
                boundary_errors=errors, boundary_searches=searches,
                subdivisions=sum(search['subdivisions'] for search in searches),
                incomplete=timed_out or bool(errors) or len(searches) != len(equations) or
                           any(not search['search_complete'] for search in searches),
                elapsed_seconds=time.monotonic()-started)


def boundary_newton_box(expression, variables, bounds, *, max_iterations=50, derivatives=None,
                        differentiation_method='Symbolic Differentiation'):
    """Enclose a boundary surface using interval Newton row contractions.

    For each nonzero gradient component D_j, solve the enclosing mean-value
    equation for X_j, retaining sum(k!=j) D_k*(X_k-m_k) in the residual.
    Narrowing proves enclosure/exclusion only, never isolated-root existence.
    """
    current = box_intervals(bounds)
    original = exact_box(current)
    print('\n=== Boundary-surface Interval Newton ===', flush=True)
    print(f'Boundary function: g(x) = {expression}', flush=True)
    print('Variable order: ' + ', '.join(map(str, variables)), flush=True)
    print_vector('1. Input box for this local Newton call (possibly contracted/subdivided from D):',
                 [current[str(v)] for v in variables])
    history = []
    jacobian = [None] * len(variables)
    value_bounds = None
    derivatives = derivatives if derivatives is not None else {}

    def finish(status, reason):
        return dict(equation=str(expression), initial_box=original, box=exact_box(current),
                    status=status, reason=reason, gradient=jacobian,
                    value=value_bounds, history=history, root_verified=False)

    try:
        for _ in range(max_iterations):
            checkpoint('joint.boundary_newton')
            print(f'\n--- Iteration {_ + 1} ---', flush=True)
            print_vector('Current interval vector X:', [current[str(v)] for v in variables])
            box = {v: current[str(v)] for v in variables}
            midpoint = {v: Interval.point(box[v].mid) for v in variables}
            print_vector('2. Midpoint vector m = mid(X):', [midpoint[v].lo for v in variables])
            value = evaluate(expression, box, None, allow_branch_hull=True)
            if value_bounds is None:
                value_bounds = [str(value.lo), str(value.hi)]
            # A value exclusion is valid even where a smooth branch cannot be
            # selected (e.g. the always-positive 1+abs(x-y)).
            try:
                smooth = _smooth(expression, box)
                center_value = evaluate_box(smooth, midpoint)
                print_vector('3. Function result matrix g(m):', [center_value])
                from .derivatives import interval_jacobian
                gradient = interval_jacobian([smooth], variables, box, differentiation_method)[0]
                print_matrix('4. Interval Jacobian J_g(X) (one boundary row; columns: variable order):', [gradient])
                if not history:
                    jacobian = [[str(d.lo), str(d.hi)] for d in gradient]
            except (ValueError, ArithmeticError, TypeError, NotImplementedError) as error:
                if not value.contains_zero():
                    return finish('NO_BOUNDARY', 'The boundary value enclosure excludes zero; ' + str(error))
                raise
            if not value.contains_zero():
                print('Stopped: g(X) excludes zero; no boundary in this box.', flush=True)
                return finish('NO_BOUNDARY', 'The boundary value enclosure excludes zero.')
            before = exact_box(current)
            coordinate_steps = []
            newton_box = dict(current)
            print('5. Coordinate Newton calculation: N_j(X) = m_j - R_j / J_j(X).', flush=True)
            print('R_j = g(m) + sum(k != j) J_k(X)*(X_k - m_k), tightened by partial-midpoint evaluation.', flush=True)
            for j, variable in enumerate(variables):
                if gradient[j].contains_zero():
                    coordinate_steps.append(dict(variable=str(variable),
                        derivative=[str(gradient[j].lo), str(gradient[j].hi)], skipped=True))
                    print(f'{variable}: derivative interval contains zero; retain current coordinate interval.', flush=True)
                    continue
                residual = center_value
                for k, other in enumerate(variables):
                    if k != j:
                        residual = residual + gradient[k] * (current[str(other)] - midpoint[other])
                # Direct partial-midpoint evaluation is often much sharper
                # than the mean-value residual (sin(X) stays in [-1,1]).
                # Every other input retains its full current interval.
                mixed = {other: midpoint[other] if other == variable else current[str(other)]
                         for other in variables}
                residual = residual.intersect(evaluate_box(smooth, mixed))
                if residual is None:
                    raise ValueError('The Newton residual enclosures could not be reconciled.')
                print(f'Substituted N_{variable}(X) = {midpoint[variable].lo} - '
                      f'({format_scalar(residual)}) / ({format_scalar(gradient[j])})', flush=True)
                image = _outward_grid(midpoint[variable] - residual / gradient[j], digits=60)
                coordinate_steps.append(dict(variable=str(variable),
                    residual=[str(residual.lo), str(residual.hi)],
                    derivative=[str(gradient[j].lo), str(gradient[j].hi)],
                    image=[str(image.lo), str(image.hi)],
                    input_interval=[str(current[str(variable)].lo), str(current[str(variable)].hi)]))
                print(f'N_{variable}(X) = {format_scalar(image)}', flush=True)
                newton_box[str(variable)] = image
                intersection = current[str(variable)].intersect(image)
                if intersection is None:
                    print_vector('5. Newton interval vector at exclusion:', [newton_box[str(v)] for v in variables])
                    print(f'6. X_new is EMPTY: coordinate {variable} has an empty intersection.', flush=True)
                    history.append(dict(box=before, newton_box=exact_box(newton_box),
                        midpoint={str(v): str(midpoint[v].lo) for v in variables},
                        f_midpoint=[[str(center_value.lo), str(center_value.hi)]],
                        coordinate_steps=coordinate_steps))
                    return finish('NO_BOUNDARY', 'The multivariate Newton box intersection is empty.')
                current[str(variable)] = intersection
            print_vector('5. Final Newton interval vector N(X) (sequential coordinate contractions):',
                         [newton_box[str(v)] for v in variables])
            print_vector('6. Updated interval vector X_new = X intersect N(X):', [current[str(v)] for v in variables])
            history.append(dict(box=before, newton_box=exact_box(newton_box),
                                f_midpoint=[[str(center_value.lo), str(center_value.hi)]],
                                coordinate_steps=coordinate_steps,
                                intersection=exact_box(current),
                                midpoint={str(v): str(midpoint[v].lo) for v in variables},
                                gradient=[[str(d.lo), str(d.hi)] for d in gradient]))
            if exact_box(current) == before:
                return finish('BOUNDARY_ENCLOSURE', 'Boundary enclosure retained; all inputs vary jointly.')
        return finish('BOUNDARY_ENCLOSURE', 'Iteration limit reached; boundary enclosure retained.')
    except BudgetExceeded:
        raise
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        print(f'Boundary Interval Newton stopped: {error}', flush=True)
        return finish('UNRESOLVED', str(error))


@bounded_analysis('joint')
def apply_joint_interval_newton(records, graph, input_domains, *, tolerance=1e-8,
                                max_iterations=50, max_subdivisions=256, max_seconds=60,
                                epsilon=1e-6, roots_only=False, boundary_result=None,
                                refine_around_nominal=False, differentiation_method='Symbolic Differentiation'):
    """Return interval matrices and n-dimensional boxes without scalar slices."""
    if not input_domains or set(input_domains) != set(graph['nominal_inputs']):
        raise ValueError('Supply a domain interval for every input.')
    tolerance, epsilon = Fraction(str(tolerance)), Fraction(str(epsilon))
    if tolerance <= 0 or epsilon <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError('Tolerance, epsilon and maximum iterations must be positive.')
    if type(max_subdivisions) is not int or max_subdivisions < 0:
        raise ValueError('Maximum subdivisions must be nonnegative.')
    initial = box_intervals(input_domains)
    names = list(graph['nominal_inputs'])
    symbols = {name: sp.Symbol(name, real=True) for name in names}
    nominal = {name: Fraction(value) for name, value in graph['nominal_inputs'].items()}
    if any(not initial[name].lo <= value <= initial[name].hi for name, value in nominal.items()):
        raise ValueError('The input domain must contain the complete nominal input vector.')
    if roots_only:
        return _root_vectors(records, graph, initial, symbols, tolerance=tolerance,
                             max_iterations=max_iterations, max_subdivisions=max_subdivisions,
                             max_seconds=max_seconds, refine_around_nominal=refine_around_nominal,
                             differentiation_method=differentiation_method)
    pending = [initial]
    certified, unresolved, equations, checks, boundary_errors = [], [], [], [], []
    derivatives = {}
    subdivisions, active = 0, None
    started = time.monotonic()
    timed_out = False

    def unknown(box, reason):
        unresolved.append(dict(box=exact_box(box), reason=reason))

    def contains_nominal(box):
        return all(box[name].lo <= value <= box[name].hi for name, value in nominal.items())

    try:
        with runtime_budget(RuntimeLimits(seconds=max_seconds)):
            for index, record in enumerate(records):
                checkpoint('joint.boundary_equations')
                try:
                    equations.extend(boundary_equations([record], graph, symbols, internal_arithmetic=True))
                except (ValueError, ArithmeticError, NotImplementedError) as error:
                    boundary_errors.append(dict(record=index, reason=str(error)))
            for equation in equations:
                previous = next((check for check in (boundary_result or {}).get('newton_checks', [])
                                 if check['equation'] == str(equation) and check['initial_box'] == exact_box(initial)), None)
                checks.append(previous if previous is not None else
                              boundary_newton_box(equation, list(symbols.values()), initial,
                              max_iterations=max_iterations, derivatives=derivatives,
                              differentiation_method=differentiation_method))
            while pending:
                active = pending.pop()
                checkpoint('joint.box_search')
                try:
                    path = verify_execution_box(graph, active)
                    certified.append(dict(box=exact_box(active), status='CERTIFIED',
                                          path=[list(item) for item in path],
                                          reason='Joint definedness, C1 operations and recorded-path stability proved.'))
                    active = None
                    continue
                except BudgetExceeded:
                    raise
                except (ValueError, ArithmeticError, TypeError, KeyError) as error:
                    reason = str(error)
                widest = max(active, key=lambda name: active[name].width)
                if subdivisions >= max_subdivisions or active[widest].width <= tolerance:
                    stop = 'Subdivision limit reached.' if subdivisions >= max_subdivisions else 'Minimum box width reached.'
                    unknown(active, stop + ' ' + reason)
                    active = None
                    continue
                split_name, split_at = widest, active[widest].mid
                # Peel off a slab outside a contracted boundary enclosure.
                # Keep both children: contraction of a boundary is never used
                # to discard safe parts of the program's input domain.
                for equation in equations:
                    check = boundary_newton_box(equation, list(symbols.values()), active,
                                                max_iterations=1, derivatives=derivatives,
                                                differentiation_method=differentiation_method)
                    if check['status'] != 'BOUNDARY_ENCLOSURE':
                        continue
                    cut = None
                    for name, (lo, hi) in check['box'].items():
                        for point in (Fraction(lo)-epsilon, Fraction(hi)+epsilon):
                            if active[name].lo < point < active[name].hi:
                                cut = (name, point)
                                break
                        if cut:
                            break
                    if cut:
                        split_name, split_at = cut
                        break
                interval = active[split_name]
                left, right = dict(active), dict(active)
                left[split_name] = Interval(interval.lo, split_at)
                right[split_name] = Interval(split_at, interval.hi)
                children = [left, right]
                # Explore the nominal neighborhood first; every other box
                # remains pending and is retained if the budget expires.
                children.sort(key=contains_nominal)
                pending.extend(children)
                subdivisions += 1
                active = None
    except BudgetExceeded:
        timed_out = True
        for box in ([active] if active is not None else []) + pending:
            unknown(box, 'Shared multidimensional search time limit reached.')
    for equation in equations[len(checks):]:
        checks.append(dict(equation=str(equation), initial_box=exact_box(initial), box=exact_box(initial),
                           gradient=[None]*len(names), value=None, history=[], status='UNRESOLVED',
                           reason='Shared multidimensional search time limit reached.', root_verified=False))
    selected = next((item for item in certified if contains_nominal(box_intervals(item['box']))), None)
    selected_status = 'CERTIFIED' if selected else 'UNRESOLVED'
    if selected is None:
        selected = next((item for item in unresolved if contains_nominal(box_intervals(item['box']))),
                        dict(box=exact_box(initial)))
    return dict(mode='vector_boxes', variables=names, dimension=len(names),
                initial_box=exact_box(initial), interval_box=selected['box'],
                interval_box_status=selected_status,
                interval_box_matrix=[selected['box'][name] for name in names],
                equations=list(map(str, equations)), function_vector=[check['value'] for check in checks],
                jacobian_matrix=[check['gradient'] for check in checks],
                jacobian_shape=[len(equations), len(names)],
                newton_checks=checks, boundary_errors=boundary_errors,
                certified_boxes=certified, excluded_boxes=[], unresolved_boxes=unresolved,
                search_complete=not unresolved, subdivisions=subdivisions,
                elapsed_seconds=time.monotonic()-started,
                scope='All inputs vary simultaneously. Certified boxes prove the recorded program path is defined and C1; '
                      'unresolved boxes carry no safety or smoothness certificate.')
