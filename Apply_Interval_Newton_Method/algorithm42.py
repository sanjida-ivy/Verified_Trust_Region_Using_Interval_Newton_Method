"""Algorithm 1: interval Newton, augmented GIGS and parametric verification."""
from collections import deque
from fractions import Fraction
from itertools import combinations
import math

import sympy as sp

from ExecutionTracing.runtime import Interval, BudgetExceeded, checkpoint, _outward_grid
from .bounded_analysis import bounded_analysis
from .certified_system import _relational_intersection
from .derivatives import interval_jacobian, METHODS
from .vector_newton import box_intervals, exact_box, evaluate_box, _smooth, inverse_enclosure

ALGORITHM42_VERSION = 3


def _matrix_data(matrix):
    return [[[str(value.lo), str(value.hi)] for value in row] for row in matrix]


def _vector_data(vector):
    return [[str(value.lo), str(value.hi)] for value in vector]


def _sum(values):
    return sum(values, Interval.point(0))


def parametric_certificate(equations, variables, box, method, precision):
    """Prove one dependent zero for every parameter, using the full parameter box.

    Strict inclusion and an enclosing infinity-norm bound certify a uniform
    contraction. A midpoint slice or a pseudoinverse is not such a proof.
    Failure of any attempted partition simply leaves Case B in control.
    """
    m, n = len(equations), len(variables)
    if not 0 < m < n:
        return None, []
    mapping = {v: box[str(v)] for v in variables}
    smooth = [_smooth(eq, mapping) for eq in equations]
    jacobian = interval_jacobian(smooth, variables, mapping, method)
    midpoint = sp.Matrix([[sp.Rational(v.mid) for v in row] for row in jacobian])
    checkpoint('algorithm42.parametric_partition')
    pivots = tuple(midpoint.rref()[1])
    if len(pivots) != m:
        return None, [dict(reason='Dependent midpoint Jacobian has insufficient rank.')]
    # Prefer independent midpoint columns; bound alternative-partition work.
    partitions = [pivots]
    for cols in combinations(range(n), m):
        if cols != pivots:
            partitions.append(cols)
        if len(partitions) >= 32:
            break
    attempts = []
    for cols in partitions:
        checkpoint('algorithm42.parametric_partition')
        dependent = [variables[j] for j in cols]
        parameters = [v for v in variables if v not in dependent]
        attempt = dict(dependent_variables=list(map(str, dependent)),
                       parameter_variables=list(map(str, parameters)))
        attempts.append(attempt)
        try:
            center_matrix = midpoint[:, list(cols)]
            if center_matrix.det() == 0:
                attempt['reason'] = 'Dependent midpoint Jacobian is singular.'
                continue
            inverse = center_matrix.inv()
            preconditioner = [[Interval.point(Fraction(v)) for v in row] for row in inverse.tolist()]
            jy = [[row[j] for j in cols] for row in jacobian]
            error = [[Interval.point(int(i == j)) - _sum(
                preconditioner[i][k] * jy[k][j] for k in range(m))
                for j in range(m)] for i in range(m)]
            norm = max(sum(max(abs(v.lo), abs(v.hi)) for v in row) for row in error)
            # Dependent coordinates alone are replaced by their centers.
            partial_center = dict(mapping)
            partial_center.update({v: Interval.point(mapping[v].mid) for v in dependent})
            residual = [evaluate_box(eq, partial_center) for eq in smooth]
            image = {str(v): _outward_grid(partial_center[v] - _sum(
                preconditioner[i][k] * residual[k] for k in range(m)) + _sum(
                error[i][j] * (mapping[w] - partial_center[w])
                for j, w in enumerate(dependent)), digits=precision)
                for i, v in enumerate(dependent)}
            interior = all(box[name].lo < span.lo and span.hi < box[name].hi
                           for name, span in image.items())
            attempt.update(kind='PARAMETRIC_KRAWCZYK', domain=exact_box(box),
                dependent_box=exact_box({str(v): mapping[v] for v in dependent}),
                parameter_box=exact_box({str(v): mapping[v] for v in parameters}),
                dependent_midpoint={str(v): str(partial_center[v].lo) for v in dependent},
                partial_residual=_vector_data(residual), dependent_jacobian=_matrix_data(jy),
                preconditioner=_matrix_data(preconditioner), error_matrix=_matrix_data(error),
                image=exact_box(image), contraction_norm=str(norm),
                interior_inclusion=interior, verified=interior and norm < 1)
            if attempt['verified']:
                return attempt, attempts
        except BudgetExceeded:
            raise
        except (ValueError, ArithmeticError, NotImplementedError) as error:
            attempt['reason'] = str(error)
    return None, attempts


def contract(equations, variables, box, method, precision, sweeps):
    """Compute Case A or B, keeping the Newton image separate from X intersect N."""
    mapping = {v: box[str(v)] for v in variables}
    c = {v: Interval.point(mapping[v].mid) for v in variables}
    smooth = [_smooth(eq, mapping) for eq in equations]
    residual = [evaluate_box(eq, c) for eq in smooth]
    jacobian = interval_jacobian(smooth, variables, mapping, method)
    m, n = len(equations), len(variables)
    trace = dict(box=exact_box(box),
        midpoint={str(v): str(c[v].lo) for v in variables},
        f_midpoint=[[str(value.lo), str(value.hi)] for value in residual],
        jacobian=_matrix_data(jacobian),
        sweeps=0)
    inverse = None
    if m == n:
        try:
            inverse = inverse_enclosure(jacobian)
        except BudgetExceeded:
            raise
        except (ValueError, ArithmeticError) as error:
            trace['regularity_failure'] = str(error)
    if inverse is not None:
        trace.update(case='A', operator='INTERVAL_NEWTON', regularity_verified=True,
                     inverse_enclosure=_matrix_data(inverse))
        image = {str(v): _outward_grid(c[v] - _sum(inverse[j][i] * residual[i] for i in range(m)),
                                       digits=precision) for j, v in enumerate(variables)}
    else:
        trace.update(case='B', operator='PRECONDITIONED_GENERALIZED_INTERVAL_GAUSS_SEIDEL', regularity_verified=False)
        image = _preconditioned_gigs(jacobian, residual, variables, mapping, c, precision, sweeps, trace)
        if image is None:
            return None, trace
    updated = {name: box[name].intersect(span) for name, span in image.items()}
    interior = trace['case'] == 'A' and all(
        box[name].lo < span.lo and span.hi < box[name].hi for name, span in image.items())
    trace.update(newton_box=exact_box(image), interior_inclusion=interior,
                 unique_verified=interior)
    if any(span is None for span in updated.values()):
        trace['status'] = 'NO_ROOT'
        return None, trace
    trace['intersection'] = exact_box(updated)
    return updated, trace


def _preconditioned_gigs(jacobian, residual, variables, mapping, c, precision, sweeps, trace):
    m, n = len(jacobian), len(variables)
    midpoint_matrix = sp.Matrix([[sp.Rational(value.mid.numerator, value.mid.denominator)
                                 for value in row] for row in jacobian])
    checkpoint('algorithm42.pseudoinverse')
    # Exact rational midpoint pseudoinverse, including rank-deficient matrices.
    pseudo = midpoint_matrix.pinv()
    preconditioner = [[Interval.point(Fraction(value)) for value in row] for row in pseudo.tolist()]
    matrix_b = [[_outward_grid(_sum(preconditioner[i][k] * jacobian[k][j] for k in range(m)), digits=precision)
                 for j in range(n)] for i in range(n)]
    rhs_b = [_outward_grid(-_sum(preconditioner[i][k] * residual[k] for k in range(m)), digits=precision)
             for i in range(n)]
    # Retain ALL original rows: C*J alone can hide inconsistent equations.
    augmented = jacobian + matrix_b
    rhs_augmented = [-value for value in residual] + rhs_b
    trace.update(midpoint_jacobian=[[str(value) for value in row] for row in midpoint_matrix.tolist()],
        preconditioner=_matrix_data(preconditioner), preconditioned_jacobian=_matrix_data(matrix_b),
        preconditioned_rhs=_vector_data(rhs_b), augmented_jacobian=_matrix_data(augmented),
        augmented_rhs=_vector_data(rhs_augmented))
    d = [mapping[v] - c[v] for v in variables]
    for sweep in range(sweeps):
        before = list(d)
        for i, row in enumerate(augmented):
            for j in range(len(variables)):
                checkpoint('algorithm42.gauss_seidel')
                rhs = _outward_grid(rhs_augmented[i] - _sum(row[k] * d[k] for k in range(n) if k != j), digits=precision)
                span = _relational_intersection(d[j], rhs, row[j])
                if span is None:
                    trace.update(status='NO_ROOT', sweeps=sweep + 1)
                    return None
                d[j] = d[j].intersect(_outward_grid(span, digits=precision))
        trace['sweeps'] = sweep + 1
        if d == before:
            break
    trace['correction'] = {str(v): _vector_data([d[j]])[0] for j, v in enumerate(variables)}
    return {str(v): c[v] + d[j] for j, v in enumerate(variables)}


@bounded_analysis('simultaneous_roots')
def solve_algorithm42(equations, variables, bounds, *, tolerance=1e-8,
        max_iterations=50, max_subdivisions=256, max_seconds=60, precision_limit=80,
        differentiation_method='Symbolic Differentiation', contraction_factor=0.5, max_sweeps=20):
    result = dict(mode='coupled_boundary_roots', algorithm='4.2', algorithm_version=ALGORITHM42_VERSION, status='INVALID_INPUT',
        R=[], R_iso=[], R_man=[], R_cand=[], U=[], certified_boxes=[], candidate_boxes=[], unresolved_boxes=[],
        excluded_boxes=[], newton_checks=[], diagnostics=[], subdivisions=0, search_complete=False)
    try:
        variables = list(variables)
        names = list(map(str, variables))
        if not variables or any(not isinstance(v, sp.Symbol) for v in variables) or len(set(names)) != len(names):
            raise ValueError('Supply distinct symbolic variables.')
        if set(bounds) != set(names):
            raise ValueError('Supply exactly one finite interval per variable.')
        initial = box_intervals(bounds)
        equations = [sp.sympify(eq).xreplace({v: sp.Rational(v) for v in sp.sympify(eq).atoms(sp.Float)}) for eq in equations]
        if not equations or any(not isinstance(eq, sp.Expr) or eq.free_symbols - set(variables)
                               or eq.has(sp.nan, sp.zoo, sp.oo, -sp.oo) for eq in equations):
            raise ValueError('Supply equations in the declared variables.')
        tau = Fraction(str(tolerance))
        rho = Fraction(str(contraction_factor))
        if not 0 < rho < 1 or type(max_sweeps) is not int or max_sweeps < 1:
            raise ValueError('Contraction factor must be in (0,1) and the GIGS sweep limit must be positive.')
        if tau <= 0 or type(max_iterations) is not int or max_iterations < 1:
            raise ValueError('Tolerance and sweep limit must be positive.')
        if type(max_subdivisions) is not int or max_subdivisions < 0 or not math.isfinite(float(max_seconds)) or max_seconds <= 0:
            raise ValueError('Invalid search budget.')
        if type(precision_limit) is not int or not 80 <= precision_limit <= 4096 or differentiation_method not in METHODS:
            raise ValueError('Invalid precision or differentiation method.')
    except (ValueError, TypeError, ArithmeticError) as error:
        result['reason'] = str(error)
        return result
    m, n = len(equations), len(variables)
    result.update(variables=names, equations=list(map(str, equations)), initial_box=exact_box(initial),
        jacobian_shape=[m, n], system_type='square' if m == n else 'overdetermined' if m > n else 'underdetermined',
        equation_semantics='simultaneous', contraction_factor=str(rho), max_sweeps=max_sweeps)
    pending, active = deque([initial]), None

    def retain(box, reason):
        result['U'].append(dict(box=exact_box(box), status='UNRESOLVED', root_verified=False, reason=reason))

    try:
        while pending:
            active = pending.popleft()
            check = dict(initial_box=exact_box(active), box=exact_box(active), history=[])
            result['newton_checks'].append(check)
            iteration = 0
            while True:
                checkpoint('algorithm42.box')
                iteration += 1
                mapping = {v: active[str(v)] for v in variables}
                if any(not evaluate_box(eq, mapping).contains_zero() for eq in equations):
                    check.update(status='NO_ROOT', disposition='NO_ROOT', reason='An equation interval excludes zero.')
                    result['excluded_boxes'].append(dict(box=check['initial_box'], reason=check['reason']))
                    break
                before = active
                updated, trace = contract(equations, variables, before,
                    differentiation_method, precision_limit, max_sweeps)
                trace['iteration'] = iteration
                check['history'].append(trace)
                if updated is None:
                    check.update(status='NO_ROOT', disposition='NO_ROOT', reason='The correction intersection is empty.')
                    result['excluded_boxes'].append(dict(box=check['initial_box'], reason=check['reason']))
                    break
                active = updated
                check['box'] = exact_box(active)
                narrow = max(span.width for span in active.values()) <= tau
                verified = trace['unique_verified']
                manifold = None
                if m < n:
                    manifold, attempts = parametric_certificate(equations, variables, before,
                        differentiation_method, precision_limit)
                    trace['parametric_checks'] = attempts
                    trace['manifold_verified'] = manifold is not None
                if manifold is not None:
                    trace['verification_case'] = 'C'
                    # The parametric image encloses every dependent root, too.
                    # Keep this contraction so the boundary hull is useful to
                    # candidate formation (e.g. sin(x)-p gives p in [-1,1]).
                    for name, image in box_intervals(manifold['image']).items():
                        intersection = active[name].intersect(image)
                        if intersection is None:
                            raise ValueError('Parametric certificate conflicts with the root-preserving contractor.')
                        active[name] = intersection
                    check['box'] = exact_box(active)
                    trace['parametric_intersection'] = exact_box(active)
                    reason = 'Case C: strict parametric inclusion and contraction prove one dependent solution for every parameter value.'
                    record = dict(box=exact_box(active), status='VERIFIED_MANIFOLD',
                        root_verified=True, unique=False, uniqueness_scope='per_parameter',
                        reason=reason, existence_certificate=manifold,
                        dependent_variables=manifold['dependent_variables'],
                        parameter_variables=manifold['parameter_variables'],
                        certificate_domain=exact_box(before))
                    result['R'].append(record)
                    check.update(status=record['status'], disposition='ACCEPTED', reason=reason)
                    break
                if narrow or verified:
                    reason = 'Case A: regular interval Jacobian and strict Newton inclusion prove a unique root.' if verified else 'Width tolerance reached; candidate enclosure only.'
                    record = dict(box=exact_box(active), status='VERIFIED_ROOT' if verified else 'CANDIDATE_ROOT',
                        root_verified=verified, unique=verified, reason=reason, interior_inclusion=verified)
                    if verified:
                        record.update(uniqueness_scope='full_box', uniqueness_box=exact_box(before),
                            existence_certificate=dict(kind='INTERVAL_NEWTON_INCLUSION',
                                image=trace['newton_box'], inverse_enclosure=trace['inverse_enclosure'],
                                domain=exact_box(before)))
                    result['R'].append(record)
                    check.update(status=record['status'], disposition='ACCEPTED', reason=reason)
                    break
                width_before = max(v.width for v in before.values())
                width_after = max(v.width for v in active.values())
                trace.update(width_before=str(width_before), width_after=str(width_after),
                             sufficient_contraction=width_after <= rho * width_before)
                if width_after <= rho * width_before:
                    if iteration >= max_iterations:
                        retain(active, 'Newton iteration limit reached.')
                        check.update(status='UNRESOLVED', disposition='UNRESOLVED')
                        break
                    continue
                if result['subdivisions'] >= max_subdivisions:
                    retain(active, 'Subdivision limit reached.')
                    check.update(status='UNRESOLVED', disposition='UNRESOLVED')
                    break
                name = max(active, key=lambda key: active[key].width)
                span = active[name]
                left, right = dict(active), dict(active)
                left[name], right[name] = Interval(span.lo, span.mid), Interval(span.mid, span.hi)
                pending.extend((left, right))
                result['subdivisions'] += 1
                check.update(status='SUBDIVIDED', disposition='SUBDIVIDED', split_variable=name)
                break
            active = None
    except BudgetExceeded:
        if active is not None:
            retain(active, 'Time budget reached.')
        for box in pending:
            retain(box, 'Time budget reached before processing.')
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        if active is not None:
            retain(active, str(error))
        for box in pending:
            retain(box, 'Unprocessed after interval evaluation failure.')
        result['diagnostics'].append(str(error))
    result.update(status='INCOMPLETE' if result['U'] else 'COMPLETE', search_complete=not result['U'],
        R_iso=[r for r in result['R'] if r.get('unique')],
        R_man=[r for r in result['R'] if r['status'] == 'VERIFIED_MANIFOLD'],
        R_cand=[r for r in result['R'] if not r['root_verified']],
        candidate_boxes=[r for r in result['R'] if not r['root_verified']],
        certified_boxes=[r for r in result['R'] if r['root_verified']], unresolved_boxes=result['U'],
        reason='Possible-root boxes remain unresolved.' if result['U'] else 'All boxes excluded or accepted as root enclosures.')
    return result
