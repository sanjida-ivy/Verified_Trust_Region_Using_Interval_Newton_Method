"""Budgeted simultaneous root search with explicit coverage and certificate scope.

An exact witness proves existence, not uniqueness. A fixed parameter slice
does not cover its surrounding parameter box. Neither can silently delete
unresolved full-dimensional coverage.
"""
from collections import deque
from fractions import Fraction
from itertools import combinations
import math

import sympy as sp

from ExecutionTracing.runtime import Interval, BudgetExceeded, checkpoint, _outward_grid
from .bounded_analysis import bounded_analysis
from .vector_newton import box_intervals, exact_box, evaluate_box, _smooth, krawczyk_image
from .derivatives import interval_jacobian, METHODS
from .joint_newton import boundary_newton_box


def _inside(box, region):
    return all(region[k].lo <= v.lo <= v.hi <= region[k].hi for k, v in box.items())


def safe_box_difference(box, region):
    """Closed-box covering of box minus region; shared faces may be retained.

    A lower-dimensional region never deletes full-dimensional coverage.
    Returned boxes may overlap on faces, but cannot omit uncovered points.
    """
    overlap = {k: v.intersect(region[k]) for k, v in box.items()}
    if any(v is None for v in overlap.values()):
        return [box]
    if _inside(box, region):
        return []
    if any(v.width == 0 and box[k].width > 0 for k, v in overlap.items()):
        return [box]
    core, pieces = dict(box), []
    for k, span in overlap.items():
        if core[k].lo < span.lo:
            pieces.append(dict(core, **{k: Interval(core[k].lo, span.lo)}))
            core[k] = Interval(span.lo, core[k].hi)
        if span.hi < core[k].hi:
            pieces.append(dict(core, **{k: Interval(span.hi, core[k].hi)}))
            core[k] = Interval(core[k].lo, span.hi)
    return pieces


def _uncovered(box, records):
    pieces = [box]
    for record in records:
        checkpoint('certified_system.covered_difference')
        if record.get('uniqueness_scope') != 'full_box':
            continue
        region = box_intervals(record['uniqueness_box'])
        pieces = [part for piece in pieces for part in safe_box_difference(piece, region)]
    return pieces


def _exact_witness(equations, variables, box, function_extension=None):
    point = {v: Interval.point(box[str(v)].mid) for v in variables}
    try:
        values = (function_extension(exact_box({str(v): point[v] for v in variables}))
                  if function_extension else [evaluate_box(eq, point) for eq in equations])
        if len(values) == len(equations) and all(isinstance(value, Interval) and value.lo == value.hi == 0 for value in values):
            return exact_box({str(v): point[v] for v in variables})
    except BudgetExceeded:
        raise
    except (ValueError, ArithmeticError, TypeError, NotImplementedError):
        pass
    return None


def _compatibility(equations, rows, variables):
    """Prove omitted equations identically follow from the selected equations."""
    chosen = [equations[i] for i in rows]
    identities = []
    for i, equation in enumerate(equations):
        if i in rows:
            continue
        checkpoint('certified_system.compatibility')
        if equation == 0:
            identities.append(dict(row=i, kind='ZERO_IDENTITY'))
            continue
        proof = None
        for j, source in zip(rows, chosen):
            if source == 0:
                continue
            ratio = sp.cancel(equation / source)
            if not ratio.free_symbols and sp.simplify(equation - ratio * source) == 0:
                proof = dict(row=i, kind='EXACT_CONSTANT_MULTIPLE', source_row=j, multiplier=str(ratio))
                break
        if proof is None and all(eq.is_polynomial(*variables) for eq in chosen + [equation]):
            quotients, remainder = sp.reduced(equation, chosen, *variables)
            if sp.expand(remainder) == 0:
                proof = dict(row=i, kind='EXACT_POLYNOMIAL_IDENTITY', quotients=list(map(str, quotients)))
        if proof is None:
            return None
        identities.append(proof)
    return identities


def _square_krawczyk(equations, variables, box, method, precision, jacobian_extension=None,
                     function_extension=None):
    interval_map = {v: box[str(v)] for v in variables}
    smooth = [_smooth(eq, interval_map) for eq in equations]
    midpoint = {v: Interval.point(interval_map[v].mid) for v in variables}
    jacobian = (jacobian_extension(exact_box(box)) if jacobian_extension else
                interval_jacobian(smooth, variables, interval_map, method))
    residual = (function_extension(exact_box({str(v): midpoint[v] for v in variables}))
                if function_extension else [evaluate_box(eq, midpoint) for eq in smooth])
    n = len(variables)
    if len(jacobian) != n or any(len(row) != n for row in jacobian) or len(residual) != n:
        raise ValueError('Validated interval extension has the wrong shape.')
    if any(not isinstance(value, Interval) for row in jacobian for value in row) or any(
            not isinstance(value, Interval) for value in residual):
        raise ValueError('Validated extensions must return Interval values.')
    image, preconditioner, norm = krawczyk_image(jacobian, [midpoint[v] for v in variables],
                                               residual, [interval_map[v] for v in variables])
    images = {str(v): _outward_grid(image[i], digits=precision) for i, v in enumerate(variables)}
    intersection = {k: box[k].intersect(value) for k, value in images.items()}
    history = dict(box=exact_box(box), operator='KRAWCZYK',
        midpoint={str(v): str(midpoint[v].lo) for v in variables},
        f_midpoint=[[str(v.lo), str(v.hi)] for v in residual],
        jacobian=[[[str(v.lo), str(v.hi)] for v in row] for row in jacobian],
        preconditioner=[[[str(v.lo), str(v.hi)] for v in row] for row in preconditioner],
        contraction_norm=str(norm), newton_box=exact_box(images))
    if any(value is None for value in intersection.values()):
        return None, None, history
    history['intersection'] = exact_box(intersection)
    certificate = None
    if norm < 1 and _inside(images, box):
        certificate = dict(kind='KRAWCZYK_INCLUSION', image=exact_box(images),
                           contraction_norm=str(norm), uniqueness_box=exact_box(box))
    return intersection, certificate, history


def _relational_intersection(domain, numerator, denominator):
    """Hull of domain intersect {d: a*d=b, a in denominator, b in numerator}.

    Intersect the two unbounded quotient branches before taking their hull.
    This avoids infinities and preserves both branches when zero is a pivot.
    """
    if not denominator.contains_zero():
        return domain.intersect(numerator / denominator)
    if numerator.contains_zero():
        return domain
    if denominator.lo == denominator.hi == 0:
        return None
    if numerator.hi < 0:
        numerator, denominator = -numerator, -denominator
    pieces = []
    if denominator.lo < 0:
        upper = min(domain.hi, numerator.lo / denominator.lo)
        if domain.lo <= upper:
            pieces.append(Interval(domain.lo, upper))
    if denominator.hi > 0:
        lower = max(domain.lo, numerator.lo / denominator.hi)
        if lower <= domain.hi:
            pieces.append(Interval(lower, domain.hi))
    return Interval(min(p.lo for p in pieces), max(p.hi for p in pieces)) if pieces else None


def _gauss_seidel(equations, variables, box, method, precision, jacobian_extension=None,
                   function_extension=None, history=None):
    """One generalized row-wise sweep with a fixed mean-value linearization."""
    mapping = {v: box[str(v)] for v in variables}
    smooth = [_smooth(eq, mapping) for eq in equations]
    midpoint = {v: Interval.point(mapping[v].mid) for v in variables}
    jac = (jacobian_extension(exact_box(box)) if jacobian_extension else
           interval_jacobian(smooth, variables, mapping, method))
    residual = (function_extension(exact_box({str(v): midpoint[v] for v in variables}))
                if function_extension else [evaluate_box(eq, midpoint) for eq in smooth])
    m, n = len(equations), len(variables)
    if len(jac) != m or any(len(row) != n for row in jac) or len(residual) != m:
        raise ValueError('Validated interval extension has the wrong shape.')
    if any(not isinstance(value, Interval) for row in jac for value in row) or any(
            not isinstance(value, Interval) for value in residual):
        raise ValueError('Validated extensions must return Interval values.')
    matrix, rhs = jac, [-value for value in residual]
    if m == n:
        center = sp.Matrix([[sp.Rational(v.mid.numerator, v.mid.denominator) for v in row] for row in jac])
        try:
            inverse = center.inv()
        except (ValueError, ZeroDivisionError, sp.matrices.exceptions.NonInvertibleMatrixError):
            inverse = None
        if inverse is not None:
            c = [[Interval.point(Fraction(v)) for v in row] for row in inverse.tolist()]
            matrix = [[sum((c[i][k] * jac[k][j] for k in range(n)), Interval.point(0))
                       for j in range(n)] for i in range(n)]
            rhs = [-sum((c[i][k] * residual[k] for k in range(n)), Interval.point(0)) for i in range(n)]
    current = dict(box)
    trace = dict(operator='GENERALIZED_INTERVAL_GAUSS_SEIDEL', box=exact_box(box),
        midpoint={str(v): str(midpoint[v].lo) for v in variables},
        jacobian=[[[str(value.lo), str(value.hi)] for value in row] for row in jac],
        f_midpoint=[[str(value.lo), str(value.hi)] for value in residual])
    if history is not None:
        history.append(trace)
    for i in range(m):
        for j, v in enumerate(variables):
            checkpoint('certified_system.gauss_seidel')
            r = rhs[i] - sum((matrix[i][k] * (current[str(other)] - midpoint[other])
                             for k, other in enumerate(variables) if k != j), Interval.point(0))
            correction = _relational_intersection(current[str(v)] - midpoint[v], r, matrix[i][j])
            if correction is None:
                trace['status'] = 'NO_ROOT'
                return None
            image = _outward_grid(midpoint[v] + correction, digits=precision)
            current[str(v)] = current[str(v)].intersect(image)
    trace.update(intersection=exact_box(current), status='CONTRACTED' if current != box else 'UNCHANGED')
    return current


@bounded_analysis('simultaneous_roots')
def solve_certified_system(equations, variables, bounds, *, tolerance=1e-8,
        max_iterations=50, max_subdivisions=256, max_seconds=60, precision_limit=80,
        differentiation_method='Symbolic Differentiation', function_extension=None,
        jacobian_extension=None):
    """Implement the all-equation queue/contract/certify/branch algorithm.

    Optional [F] and [J] callbacks are trusted validated interval extensions;
    this function checks their shapes/types, not the truth of user proofs.
    P bounds outward grid precision; exact rational operations remain exact.
    The elementary-function backend uses up to 80 decimal grid places, so
    P below 80 is unsupported rather than silently exceeded.
    """
    result = dict(mode='coupled_boundary_roots', status='INVALID_INPUT', R=[], U=[],
        certified_boxes=[], unresolved_boxes=[], excluded_boxes=[], newton_checks=[],
        search_complete=False, subdivisions=0, diagnostics=[])
    try:
        variables = list(variables)
        if not variables or any(not isinstance(v, sp.Symbol) for v in variables) or len(set(variables)) != len(variables):
            raise ValueError('Supply distinct symbolic variables.')
        names = list(map(str, variables))
        if len(set(names)) != len(names) or set(bounds) != set(names):
            raise ValueError('Supply exactly one finite interval per variable.')
        initial = box_intervals(bounds)
        equations = [sp.sympify(eq).xreplace({v: sp.Rational(v) for v in sp.sympify(eq).atoms(sp.Float)}) for eq in equations]
        if not equations:
            raise ValueError('Supply at least one equation for a simultaneous root task.')
        if any(not isinstance(eq, sp.Expr) or eq.free_symbols - set(variables) or eq.has(sp.nan, sp.zoo, sp.oo, -sp.oo) for eq in equations):
            raise ValueError('Equations must be finite expressions in the declared variables.')
        tau = Fraction(str(tolerance))
        if tau <= 0 or type(max_iterations) is not int or max_iterations < 1:
            raise ValueError('Tolerance and local iteration limit must be positive.')
        if type(max_subdivisions) is not int or max_subdivisions < 0 or not math.isfinite(float(max_seconds)) or max_seconds <= 0:
            raise ValueError('Invalid subdivision or time budget.')
        if type(precision_limit) is not int or not 80 <= precision_limit <= 4096:
            raise ValueError('The current backend supports precision limits from 80 to 4096 decimal grid places.')
        if differentiation_method not in METHODS:
            raise ValueError('Unknown derivative method.')
        if (function_extension is None) != (jacobian_extension is None):
            raise ValueError('Supply both validated [F] and [J], or neither.')
        if function_extension is not None and (not callable(function_extension) or not callable(jacobian_extension)):
            raise ValueError('Validated interval extensions must be callable.')
        if function_extension is not None:
            values = function_extension(exact_box(initial))
            matrix = jacobian_extension(exact_box(initial))
            if len(values) != len(equations) or len(matrix) != len(equations) or any(len(row) != len(variables) for row in matrix):
                raise ValueError('Validated interval extensions have the wrong shape.')
            if any(not isinstance(value, Interval) for value in values) or any(
                    not isinstance(value, Interval) for row in matrix for value in row):
                raise ValueError('Validated extensions must return Interval values.')
    except BudgetExceeded:
        raise
    except (ValueError, TypeError, ArithmeticError, AttributeError) as error:
        result['reason'] = str(error)
        return result
    m, n = len(equations), len(variables)
    result.update(variables=names, equations=list(map(str, equations)), initial_box=exact_box(initial),
        jacobian_shape=[m, n], system_type='square' if m == n else 'overdetermined' if m > n else 'underdetermined',
        equation_source='critical_boundaries', equation_semantics='simultaneous', precision_limit=precision_limit,
        scope='Common zeros of all extracted equations simultaneously; not a union of unsafe boundaries.')
    records, unknown, checks = result['R'], result['U'], result['newton_checks']
    pending = deque([initial] if equations else [])
    active, subdivisions, witnesses = None, 0, set()

    def retain(box, reason):
        unknown.append(dict(box=exact_box(box), status='UNRESOLVED', reason=reason, root_verified=False))

    def add_record(box, certificate, uniqueness=None, scope=None):
        key = tuple((k, tuple(v)) for k, v in exact_box(box).items())
        if key in witnesses and uniqueness is None:
            return
        witnesses.add(key)
        root_bounds = exact_box(box)
        uniqueness_bounds = exact_box(uniqueness) if uniqueness else None
        if not _inside(box, initial) or (uniqueness is not None and not _inside(uniqueness, initial)):
            raise ValueError('Certificate enclosure or uniqueness region leaves the initial domain.')
        records.append(dict(box=root_bounds, B=root_bounds, W=uniqueness_bounds,
            certificate=certificate, root_verified=True,
            status='VERIFIED_SLICE' if scope == 'parameter_slice' else 'VERIFIED_ROOT' if uniqueness else 'EXACT_ROOT',
            unique=scope == 'full_box', uniqueness_scope=scope,
            uniqueness_box=uniqueness_bounds,
            existence_certificate=certificate))

    try:
        while pending:
            active = pending.popleft()
            checkpoint('certified_system.box')
            pieces = _uncovered(active, records)
            if not pieces:
                active = None
                continue
            active = pieces[0]
            pending.extend(pieces[1:])
            check = dict(box=exact_box(active), initial_box=exact_box(active), history=[], status='UNRESOLVED')
            checks.append(check)
            reason = 'No full-box uniqueness certificate was established.'
            certificate_domains = [dict(active)]
            for _ in range(max_iterations):
                checkpoint('certified_system.contract')
                before = exact_box(active)
                mapping = {v: active[str(v)] for v in variables}
                values = (function_extension(exact_box(active)) if function_extension else
                          [evaluate_box(eq, mapping) for eq in equations])
                if len(values) != m or any(not isinstance(value, Interval) for value in values):
                    raise ValueError('Validated [F] must return one Interval per equation.')
                if any(not value.contains_zero() for value in values):
                    active = None
                    break
                # Row contractions apply to the simultaneous system, not to independent zero-set unions.
                if function_extension is None:
                    for eq in equations:
                        local = boundary_newton_box(eq, variables, active, max_iterations=1,
                            differentiation_method=differentiation_method)
                        check['history'].extend(local.get('history', []))
                        if local['status'] == 'NO_BOUNDARY':
                            active = None
                            break
                        active = box_intervals(local['box'])
                if active is None:
                    break
                active = _gauss_seidel(equations, variables, active, differentiation_method,
                    precision_limit, jacobian_extension, function_extension, check['history'])
                if active is None or exact_box(active) == before:
                    break
                certificate_domains.append(dict(active))
            if active is None:
                check.update(status='NO_ROOT', disposition='NO_ROOT', reason='An all-equation value or contractor excludes common roots.')
                result['excluded_boxes'].append(dict(box=check['initial_box'], reason=check['reason']))
                continue
            uniqueness = None
            if m >= n:
                for domain, rows in ((domain, rows) for domain in certificate_domains
                                     for rows in ([tuple(range(n))] if m == n else combinations(range(m), n))):
                    checkpoint('certified_system.certificate')
                    selected = [equations[i] for i in rows]
                    selected_f = (lambda db, rows=rows: [function_extension(db)[i] for i in rows]) if function_extension else None
                    selected_j = (lambda db, rows=rows: [jacobian_extension(db)[i] for i in rows]) if jacobian_extension else None
                    try:
                        contracted, certificate, history = _square_krawczyk(selected, variables, domain,
                            differentiation_method, precision_limit, selected_j, selected_f)
                        check['history'].append(history)
                        if contracted is None:
                            active = None
                            break
                        if certificate is not None:
                            identities = [] if m == n else _compatibility(equations, rows, variables)
                            if identities is not None:
                                uniqueness = dict(domain)
                                certificate.update(selected_rows=list(rows), omitted_equation_proofs=identities)
                                root_box = {k: active[k].intersect(contracted[k]) for k in active}
                                if any(value is None for value in root_box.values()):
                                    raise ValueError('Contraction and certified root enclosure are inconsistent.')
                                add_record(root_box, certificate, uniqueness, 'full_box')
                                active = root_box
                                break
                    except BudgetExceeded:
                        raise
                    except (ValueError, ArithmeticError, TypeError, NotImplementedError) as error:
                        reason = str(error)
            else:
                # Exact rational parameter midpoint slices: a certificate covers that slice only.
                for columns in combinations(range(n), m):
                    checkpoint('certified_system.slice')
                    if not columns:
                        break
                    dependent = [variables[i] for i in columns]
                    parameters = [v for v in variables if v not in dependent]
                    point = {v: sp.Rational(active[str(v)].mid.numerator, active[str(v)].mid.denominator) for v in parameters}
                    sliced = [eq.subs(point) for eq in equations]
                    block = {str(v): active[str(v)] for v in dependent}
                    def full_slice(db):
                        return {**db, **{str(v): [str(value), str(value)] for v, value in point.items()}}
                    slice_f = (lambda db: function_extension(full_slice(db))) if function_extension else None
                    slice_j = (lambda db: [[row[j] for j in columns]
                                          for row in jacobian_extension(full_slice(db))]) if jacobian_extension else None
                    try:
                        contracted, certificate, _ = _square_krawczyk(sliced, dependent, block,
                            differentiation_method, precision_limit, slice_j, slice_f)
                        if certificate is not None:
                            root_box = dict(active)
                            region = dict(active)
                            root_box.update(contracted)
                            for v, value in point.items():
                                root_box[str(v)] = region[str(v)] = Interval.point(Fraction(value))
                            certificate.update(parameter_values={str(v): str(value) for v, value in point.items()},
                                               dependent_variables=list(map(str, dependent)))
                            # Remove a slice only if all parameter intervals are already points.
                            scope = 'full_box' if all(active[str(v)].width == 0 for v in parameters) else 'parameter_slice'
                            add_record(root_box, certificate, region, scope)
                            if scope == 'full_box':
                                uniqueness = region
                            break
                    except BudgetExceeded:
                        raise
                    except (ValueError, ArithmeticError, TypeError, NotImplementedError) as error:
                        reason = str(error)
            if active is None:
                check.update(status='NO_ROOT', disposition='NO_ROOT', reason='A square subsystem excludes any common root.')
                continue
            if uniqueness is not None:
                check.update(box=exact_box(active), status='VERIFIED_ROOT', disposition='CERTIFIED', reason='Krawczyk uniqueness and every omitted equation proved.')
                pending = deque(part for box in pending for part in _uncovered(box, records))
                active = None
                continue
            witness = _exact_witness(equations, variables, active, function_extension)
            if witness is not None:
                point = box_intervals(witness)
                add_record(point, dict(kind='EXACT_ALL_EQUATION_WITNESS', point=witness))
                if all(value.width == 0 for value in active.values()):
                    check.update(box=exact_box(active), status='EXACT_ROOT', disposition='CERTIFIED', reason='The entire box is an exact root point; no surrounding uniqueness claimed.')
                    active = None
                    continue
            check.update(box=exact_box(active), reason=reason)
            widths = {k: v.width for k, v in active.items() if v.width > 0}
            if max(v.width for v in active.values()) <= tau or not widths or subdivisions >= max_subdivisions:
                check['disposition'] = 'UNRESOLVED'
                retain(active, 'Width/subdivision/precision stopping limit; ' + reason)
            else:
                name = max(widths, key=widths.get)
                span = active[name]
                left, right = dict(active), dict(active)
                left[name], right[name] = Interval(span.lo, span.mid), Interval(span.mid, span.hi)
                pending.extend((left, right))
                subdivisions += 1
                check['disposition'] = 'SUBDIVIDED'
            active = None
    except BudgetExceeded:
        if active is not None:
            retain(active, 'Time budget reached during the active box.')
        unknown.extend(dict(box=exact_box(box), status='UNRESOLVED', reason='Time budget reached before processing.', root_verified=False) for box in pending)
        pending.clear()
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        if active is not None:
            retain(active, 'Unsupported or invalid interval operation: ' + str(error))
        unknown.extend(dict(box=exact_box(box), status='UNRESOLVED', reason='Unprocessed after interval-operation failure.', root_verified=False) for box in pending)
        result['diagnostics'].append(str(error))
    # Only full-box uniqueness certificates can remove remaining coverage.
    remaining = []
    try:
        for item in unknown:
            for part in _uncovered(box_intervals(item['box']), records):
                remaining.append(dict(item, box=exact_box(part)))
    except BudgetExceeded:
        remaining = unknown
    result.update(U=remaining, unresolved_boxes=remaining, certified_boxes=records,
        subdivisions=subdivisions, status='INCOMPLETE' if remaining else 'COMPLETE',
        search_complete=not remaining,
        reason='Uncertified possible-root coverage remains.' if remaining else 'Every part of the domain was excluded or covered by a valid certificate.',
        precision_policy='Exact rational endpoints; outward grids capped at P; elementary backend uses at most 80 grid places.')
    return result


@bounded_analysis('simultaneous_roots')
def apply_recorded_system(records, graph, input_domains, *, tolerance=1e-8,
        max_iterations=50, max_subdivisions=256, max_seconds=60, precision_limit=80,
        differentiation_method='Symbolic Differentiation', algorithm_only=False,
        contraction_factor=0.5, max_sweeps=20, nominal_only=False):
    """Extract F under the same supervised budget as the numerical search."""
    from .boundary_equations import boundary_equations
    symbols = {name: sp.Symbol(name, real=True) for name in graph['nominal_inputs']}
    try:
        initial = box_intervals(input_domains)
        if set(initial) != set(symbols) or any(not initial[k].lo <= Fraction(v) <= initial[k].hi
                                               for k, v in graph['nominal_inputs'].items()):
            raise ValueError('The finite input domain must contain the complete nominal input.')
    except BudgetExceeded:
        raise
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        return dict(mode='coupled_boundary_roots', status='INVALID_INPUT', reason=str(error),
            R=[], U=[dict(box=input_domains, status='UNRESOLVED', reason=str(error), root_verified=False)],
            certified_boxes=[], unresolved_boxes=[dict(box=input_domains, reason=str(error), root_verified=False)],
            excluded_boxes=[], newton_checks=[], search_complete=False, variables=list(symbols),
            equations=[], initial_box=input_domains, subdivisions=0, diagnostics=[str(error)])
    try:
        equations = list(dict.fromkeys(boundary_equations(records, graph, symbols,
                                        internal_arithmetic=True, input_domains=input_domains,
                                        nominal_only=nominal_only)))
    except BudgetExceeded:
        raise
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        unknown = [dict(box=exact_box(initial), status='UNRESOLVED', reason=str(error), root_verified=False)]
        return dict(mode='coupled_boundary_roots', status='INCOMPLETE', reason='Equation extraction is unresolved: '+str(error),
            R=[], U=unknown, certified_boxes=[], unresolved_boxes=unknown, excluded_boxes=[],
            newton_checks=[], search_complete=False, variables=list(symbols), equations=[],
            initial_box=exact_box(initial), subdivisions=0, diagnostics=[str(error)])
    if not equations:
        return dict(mode='coupled_boundary_roots', status='COMPLETE', reason='No recorded boundary-root task.',
            R=[], U=[], certified_boxes=[], unresolved_boxes=[], excluded_boxes=[], newton_checks=[],
            search_complete=True, variables=list(symbols), equations=[], initial_box=exact_box(initial),
            subdivisions=0, diagnostics=[], no_equation_task=True, jacobian_shape=[0, len(symbols)])
    if algorithm_only:
        from .algorithm42 import solve_algorithm42
        solver = solve_algorithm42
    else:
        solver = solve_certified_system
    algorithm_options = dict(contraction_factor=contraction_factor, max_sweeps=max_sweeps) if algorithm_only else {}
    return solver(equations, list(symbols.values()), input_domains,
        tolerance=tolerance, max_iterations=max_iterations, max_subdivisions=max_subdivisions,
        max_seconds=max_seconds, precision_limit=precision_limit,
        differentiation_method=differentiation_method, **algorithm_options)
