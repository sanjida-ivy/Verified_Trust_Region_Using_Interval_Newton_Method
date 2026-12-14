"""Verified rectangular Newton contractions and parameterized root patches.

Shape conventions: m equations, n variables. No pseudoinverse is used as
an existence certificate. All unfinished boxes remain explicitly unresolved.
"""
from collections import deque
from fractions import Fraction
import time

import sympy as sp

from ExecutionTracing.runtime import Interval, RuntimeLimits, runtime_budget, checkpoint, BudgetExceeded, _outward_grid
from .vector_newton import box_intervals, exact_box, evaluate_box, _smooth, inverse_enclosure, _sum, krawczyk_image
from .joint_newton import boundary_newton_box
from .bounded_analysis import bounded_analysis


def rectangular_newton_box(equations, variables, bounds, *, max_iterations=50, box_validator=None,
                           differentiation_method='Symbolic Differentiation'):
    """Contract all rows; certify a regular parameter patch or compatible root."""
    current = box_intervals(bounds)
    history = []
    m, n = len(equations), len(variables)

    def finish(status, reason, **certificate):
        return dict(status=status, reason=reason, box=exact_box(current), history=history,
                    root_verified=status in ('VERIFIED_ROOT', 'VERIFIED_PATCH'),
                    unique=status == 'VERIFIED_ROOT', **certificate)

    try:
        for _ in range(max_iterations):
            checkpoint('rectangular.newton')
            if box_validator:
                box_validator(current)
            before = exact_box(current)
            # Each row contraction preserves every common root, even if a
            # different row later proves incompatible with the chosen subsystem.
            for eq in equations:
                check = boundary_newton_box(eq, variables, current, max_iterations=1,
                                            differentiation_method=differentiation_method)
                if check['status'] == 'NO_BOUNDARY':
                    return finish('NO_ROOT', 'An equation excludes a common root.')
                current = box_intervals(check['box'])
            box = {v: current[str(v)] for v in variables}
            smooth = [_smooth(eq, box) for eq in equations]
            from .derivatives import interval_jacobian
            jacobian = interval_jacobian(smooth, variables, box, differentiation_method)
            middle = {v: Interval.point(box[v].mid) for v in variables}
            # Exact rational midpoint rank only selects a subsystem. Interval
            # inverse_enclosure below proves regularity; selection proves nothing.
            center = sp.Matrix([[sp.Rational(d.mid.numerator, d.mid.denominator) for d in row]
                                for row in jacobian])
            if m < n:
                # Prefer interval-stable pivots (e.g. p rather than x in
                # sin(x)-p on a box crossing a cosine zero).
                order = sorted(range(n), key=lambda j: (
                    sum(jacobian[i][j].contains_zero() for i in range(m)),
                    sum(jacobian[i][j].width for i in range(m))))
                columns = [order[j] for j in center[:, order].rref()[1]]
                if len(columns) != m:
                    return finish('UNRESOLVED', 'Full row rank is unproved; subdivide.')
                rows = list(range(m))
            else:
                columns = list(range(n))
                rows = list(center.T.rref()[1])
                if len(rows) != n:
                    return finish('UNRESOLVED', 'Full column rank is unproved; subdivide.')
            dependent = [variables[j] for j in columns]
            parameters = [v for v in variables if v not in dependent]
            block = [[jacobian[i][j] for j in columns] for i in rows]
            mixed = {v: middle[v] if v in dependent else box[v] for v in variables}
            residual = [evaluate_box(smooth[i], mixed) for i in rows]
            operator, regular, norm = 'INTERVAL_NEWTON', True, None
            try:
                inverse = inverse_enclosure(block)
                images = {str(v): _outward_grid(middle[v] - _sum(inverse[j][k]*residual[k]
                           for k in range(len(rows))), digits=60) for j, v in enumerate(dependent)}
            except (ValueError, ArithmeticError):
                operator = 'KRAWCZYK'
                image, inverse, norm = krawczyk_image(block, [middle[v] for v in dependent], residual,
                                                [box[v] for v in dependent])
                images = {str(v): image[j] for j, v in enumerate(dependent)}
                regular = norm < 1
            history.append(dict(box=exact_box(current), jacobian=[[[str(d.lo), str(d.hi)] for d in row]
                           for row in jacobian], selected_rows=rows, dependent_variables=list(map(str, dependent)),
                           parameter_variables=list(map(str, parameters)), newton_box=exact_box(images),
                           midpoint={str(v): str(middle[v].lo) for v in dependent},
                           f_midpoint=[[str(d.lo), str(d.hi)] for d in residual],
                           inverse_enclosure=([[[str(d.lo), str(d.hi)] for d in row] for row in inverse]
                                              if operator == 'INTERVAL_NEWTON' else None),
                           preconditioner=([[[str(d.lo), str(d.hi)] for d in row] for row in inverse]
                                           if operator == 'KRAWCZYK' else None),
                           operator=operator, contraction_norm=str(norm) if norm is not None else None))
            inclusion = all(box[v].lo <= images[str(v)].lo and images[str(v)].hi <= box[v].hi
                            for v in dependent)
            contracted = dict(current)
            for v in dependent:
                intersection = current[str(v)].intersect(images[str(v)])
                if intersection is None:
                    return finish('NO_ROOT', 'A subsystem Newton intersection is empty.')
                contracted[str(v)] = intersection
            history[-1]['intersection'] = exact_box(contracted)
            if m < n and inclusion and regular:
                certificate_box = exact_box(current)
                current = contracted
                return finish('VERIFIED_PATCH', 'For every parameter value in this box, exactly one dependent-variable root exists.',
                              dependent_variables=list(map(str, dependent)), parameter_variables=list(map(str, parameters)),
                              unique_per_parameter=True, existence_certificate=dict(kind='PARAMETRIC_NEWTON_INCLUSION' if operator == 'INTERVAL_NEWTON' else 'PARAMETRIC_KRAWCZYK_INCLUSION',
                                  box=certificate_box, newton_box=exact_box(images)))
            if m > n:
                # Extra equations must follow exactly from the selected rows.
                # Constant linear identities support analytic expressions too.
                chosen = [smooth[i] for i in rows]
                compatible = True
                for i in range(m):
                    if i in rows:
                        continue
                    weights = center[rows, :].T.inv() * center[i, :].T
                    identity = sp.simplify(smooth[i] - sum(weights[k]*chosen[k] for k in range(n)))
                    if identity != 0:
                        # Polynomial division supplies an exact ideal identity
                        # when the remainder is zero; no approximate tolerance.
                        if all(eq.is_polynomial(*variables) for eq in chosen + [smooth[i]]):
                            _, remainder = sp.reduced(smooth[i], chosen, *variables)
                            identity = sp.expand(remainder)
                        if identity != 0:
                            compatible = False
                            break
                exact_root = all((value := evaluate_box(eq, middle)).lo == value.hi == 0 for eq in smooth)
                if regular and ((inclusion and compatible) or exact_root):
                    current = contracted
                    return finish('VERIFIED_ROOT', 'A unique common root is proved using a regular subsystem and exact compatibility.',
                                  existence_certificate=dict(kind='EXACT_COMMON_MIDPOINT' if exact_root else 'SUBSYSTEM_WITH_EXACT_IDENTITIES',
                                      selected_rows=rows, point={str(v): str(middle[v].lo) for v in variables} if exact_root else None))
            current = contracted
            if exact_box(current) == before:
                break
        return finish('UNRESOLVED', 'Contraction does not prove a root of the complete system; subdivide.')
    except BudgetExceeded:
        raise
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        return finish('UNRESOLVED', str(error))


@bounded_analysis('vector_roots')
def rectangular_interval_newton(equations, variables, bounds, *, tolerance=1e-8,
                                max_iterations=50, max_subdivisions=256, max_seconds=60,
                                box_validator=None, differentiation_method='Symbolic Differentiation'):
    """Cover all possible common roots in bounds, retaining budget leftovers."""
    variables = list(variables)
    equations = [sp.sympify(eq) for eq in equations]
    equations = [eq.xreplace({v: sp.Rational(str(v)) for v in eq.atoms(sp.Float)}) for eq in equations]
    if not equations or not variables or len(equations) == len(variables):
        raise ValueError('Supply a nonempty rectangular system.')
    if len(set(variables)) != len(variables) or any(not isinstance(v, sp.Symbol) for v in variables):
        raise ValueError('Supply distinct symbolic variables.')
    if set(map(str, variables)) != set(bounds) or any(eq.free_symbols - set(variables) for eq in equations):
        raise ValueError('Supply exactly the declared variables and their bounds.')
    tolerance = Fraction(str(tolerance))
    if tolerance <= 0 or type(max_iterations) is not int or max_iterations < 1 or max_seconds <= 0:
        raise ValueError('Tolerance, iteration count and time must be positive.')
    if type(max_subdivisions) is not int or max_subdivisions < 0:
        raise ValueError('Subdivision limit must be nonnegative.')
    initial = box_intervals(bounds)
    pending = deque([initial])
    certified, excluded, unresolved, checks = [], [], [], []
    active, subdivisions = None, 0
    started = time.monotonic()
    with runtime_budget(RuntimeLimits(seconds=max_seconds)):
        try:
            while pending:
                active = pending.popleft()
                checkpoint('rectangular.search')
                check = rectangular_newton_box(equations, variables, active,
                    max_iterations=max_iterations, box_validator=box_validator,
                    differentiation_method=differentiation_method)
                checks.append(check)
                if check['status'] == 'NO_ROOT':
                    excluded.append(dict(box=exact_box(active), reason=check['reason']))
                elif check['root_verified']:
                    certified.append(check)
                else:
                    active = box_intervals(check['box'])
                    name = max(active, key=lambda key: active[key].width)
                    if subdivisions >= max_subdivisions or active[name].width <= tolerance:
                        unresolved.append(dict(box=exact_box(active), reason=check['reason'], root_verified=False))
                    else:
                        left, right = dict(active), dict(active)
                        left[name] = Interval(active[name].lo, active[name].mid)
                        right[name] = Interval(active[name].mid, active[name].hi)
                        pending.extend((left, right))
                        subdivisions += 1
                active = None
        except BudgetExceeded:
            unresolved.extend(dict(box=exact_box(box), reason='Shared rectangular search time limit reached.', root_verified=False)
                              for box in ([active] if active is not None else []) + list(pending))
    return dict(mode='vector_roots', variables=list(map(str, variables)), equations=list(map(str, equations)),
                initial_box=exact_box(initial), jacobian_shape=[len(equations), len(variables)],
                system_type='underdetermined' if len(equations) < len(variables) else 'overdetermined',
                certified_boxes=certified, excluded_boxes=excluded, unresolved_boxes=unresolved,
                newton_checks=checks, search_complete=not unresolved, subdivisions=subdivisions,
                elapsed_seconds=time.monotonic()-started)
