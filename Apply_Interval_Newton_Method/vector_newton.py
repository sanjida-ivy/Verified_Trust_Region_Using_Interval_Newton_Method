"""Midpoint matrix Interval Newton: N(X) = m - V(X) F(m).

V encloses the inverses of all matrices in J(X). One- and two-dimensional
systems use interval reciprocal/adjugate formulas; larger systems use verified
interval elimination on identity columns. Unknown is never a certificate.
"""
from fractions import Fraction

import sympy as sp

from ExecutionTracing.runtime import (
    Interval, RuntimeLimits, runtime_budget, checkpoint, _outward_grid,
)
from .interval_newton import evaluate, _branch_condition
from .terminal_trace import matrix as print_matrix, vector as print_vector, scalar as format_scalar
from .bounded_analysis import bounded_analysis

MATRIX_INVERSE_NEWTON_VERSION = 2


def box_intervals(bounds):
    return {name: value if isinstance(value, Interval) else
            Interval(*(Fraction(str(v)) for v in value)) for name, value in bounds.items()}


def exact_box(box):
    return {str(name): [str(value.lo), str(value.hi)] for name, value in box.items()}


def evaluate_box(expression, box):
    """Evaluate with a mapping from SymPy symbols to enclosing intervals."""
    return evaluate(expression, box, None)


def _smooth(expression, box):
    """Select only branches proved smooth throughout the complete box."""
    if isinstance(expression, sp.Piecewise):
        for value, condition in expression.args:
            decision = _branch_condition(condition, box, None)
            if decision is None:
                raise ValueError('A piecewise branch can switch on the box.')
            if decision:
                return _smooth(value, box)
        raise ValueError('No piecewise branch is defined throughout the box.')
    if expression.func in (sp.Abs, sp.sign):
        argument = _smooth(expression.args[0], box)
        value = evaluate_box(argument, box)
        if value.contains_zero():
            raise ValueError('An abs/sign boundary intersects the box.')
        if expression.func == sp.sign:
            return sp.Integer(1 if value.lo > 0 else -1)
        return argument if value.lo > 0 else -argument
    if expression.func in (sp.Min, sp.Max):
        arguments = [_smooth(arg, box) for arg in expression.args]
        values = [evaluate_box(arg, box) for arg in arguments]
        for i, value in enumerate(values):
            if all(i == j or (value.hi < other.lo if expression.func == sp.Min else
                              value.lo > other.hi) for j, other in enumerate(values)):
                return arguments[i]
        raise ValueError('A min/max selection cannot be fixed throughout the box.')
    if not expression.args:
        return expression
    return expression.func(*(_smooth(arg, box) for arg in expression.args))


def _sum(values):
    result = Interval.point(0)
    for value in values:
        result = result + value
    return result


def verified_linear_solve(matrix, rhs):
    """Enclose all interval-system solutions, or reject an unproved pivot."""
    n = len(rhs)
    midpoint = sp.Matrix([[sp.Rational(v.mid.numerator, v.mid.denominator)
                           for v in row] for row in matrix])
    try:
        inverse = midpoint.inv()
    except (ValueError, ZeroDivisionError, sp.matrices.exceptions.NonInvertibleMatrixError) as error:
        raise ValueError('Midpoint Jacobian is singular; subdivide the box.') from error
    coefficients = [[Interval.point(Fraction(int(v.p), int(v.q))) for v in row]
                    for row in inverse.tolist()]
    a = [[_sum(coefficients[i][k] * matrix[k][j] for k in range(n))
          for j in range(n)] for i in range(n)]
    b = [_sum(coefficients[i][k] * rhs[k] for k in range(n)) for i in range(n)]
    for k in range(n):
        checkpoint('vector.interval_elimination')
        if a[k][k].contains_zero():
            raise ValueError('Interval Jacobian regularity is unproved; a pivot contains zero.')
        for i in range(k + 1, n):
            factor = a[i][k] / a[k][k]
            for j in range(k + 1, n):
                a[i][j] = _outward_grid(a[i][j] - factor * a[k][j], digits=60)
            b[i] = _outward_grid(b[i] - factor * b[k], digits=60)
    solution = [None] * n
    for i in reversed(range(n)):
        solution[i] = _outward_grid((b[i] - _sum(a[i][j] * solution[j]
                                   for j in range(i + 1, n))) / a[i][i], digits=60)
    return solution


def inverse_enclosure(matrix):
    """Enclose inverses of every matrix in the interval Jacobian."""
    n = len(matrix)
    if n == 1:
        return [[Interval.point(1) / matrix[0][0]]]
    if n == 2:
        a, b = matrix[0]
        c, d = matrix[1]
        determinant = a*d - b*c
        if determinant.contains_zero():
            raise ValueError('Interval determinant contains zero; subdivide to establish an inverse enclosure.')
        return [[d/determinant, -b/determinant],
                [-c/determinant, a/determinant]]
    columns = [verified_linear_solve(matrix, [Interval.point(int(i == j)) for i in range(n)])
               for j in range(n)]
    return [[columns[j][i] for j in range(n)] for i in range(n)]


def krawczyk_image(jacobian, midpoint, residual, box):
    """Return K(X), an exact midpoint preconditioner, and a contraction proof.

    Every zero in X lies in K(X). Closed inclusion plus ||I-C*J(X)||_inf < 1
    proves a unique zero by the contraction theorem. A midpoint inverse alone
    is never a certificate. All matrix products use enclosing arithmetic.
    """
    n = len(jacobian)
    center = sp.Matrix([[sp.Rational(v.mid.numerator, v.mid.denominator) for v in row]
                        for row in jacobian])
    try:
        inverse = center.inv()
    except (ValueError, ZeroDivisionError, sp.matrices.exceptions.NonInvertibleMatrixError) as error:
        raise ValueError('Midpoint Jacobian is singular; Krawczyk preconditioning is unavailable.') from error
    c = [[Interval.point(Fraction(int(v.p), int(v.q))) for v in row] for row in inverse.tolist()]
    remainder = [[Interval.point(int(i == j)) - _sum(c[i][k] * jacobian[k][j] for k in range(n))
                  for j in range(n)] for i in range(n)]
    norm = max(sum(max(abs(v.lo), abs(v.hi)) for v in row) for row in remainder)
    image = [_outward_grid(midpoint[i] - _sum(c[i][k] * residual[k] for k in range(n))
               + _sum(remainder[i][j] * (box[j] - midpoint[j]) for j in range(n)), digits=60)
             for i in range(n)]
    return image, c, norm


@bounded_analysis('vector_roots')
def vector_interval_newton(equations, variables, bounds, tolerance=1e-8,
                           max_iterations=50, *, max_seconds=60, box_validator=None,
                           differentiation_method='Symbolic Differentiation'):
    """Contract a square C1 system on a box, with explicit proof status.

    variables are ordered SymPy symbols; bounds is keyed by their names.
    A validator may additionally certify program-definedness and path stability.
    Closed Newton inclusion proves existence (Theorem 9.8); verified interval
    regularity proves uniqueness. Small width alone proves nothing.
    """
    variables = list(variables)
    equations = [sp.sympify(eq) for eq in equations]
    equations = [eq.xreplace({v: sp.Rational(str(v)) for v in eq.atoms(sp.Float)}) for eq in equations]
    if not variables or len(equations) != len(variables) or len(set(variables)) != len(variables):
        raise ValueError('Vector Interval Newton requires n equations in n distinct variables.')
    if any(not isinstance(v, sp.Symbol) for v in variables):
        raise ValueError('Variables must be SymPy symbols.')
    if set(map(str, variables)) != set(bounds):
        raise ValueError('Supply one interval for every vector variable.')
    if any(eq.free_symbols - set(variables) for eq in equations):
        raise ValueError('An equation contains an undeclared variable.')
    tolerance = Fraction(str(tolerance))
    if tolerance <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError('Tolerance and maximum iterations must be positive.')
    limits = RuntimeLimits(seconds=max_seconds)
    current = box_intervals(bounds)
    history, certified = [], False
    certificate = None
    initial = exact_box(current)
    print('\n=== Coupled-system Interval Newton ===', flush=True)
    print('Variable order: ' + ', '.join(map(str, variables)), flush=True)
    print_vector('1. Initial interval vector X_0:', [current[str(v)] for v in variables])

    def finish(status, reason):
        return dict(mode='vector_roots', status=status, reason=reason,
                    variables=list(map(str, variables)), equations=list(map(str, equations)),
                    initial_box=initial, box=exact_box(current), history=history,
                    iterations=len(history), root_verified=certified, unique=certified,
                    existence_certificate=certificate,
                    tolerance_reached=max(v.width for v in current.values()) <= tolerance,
                    scope='Coupled roots in a joint interval box; all coordinates vary simultaneously.')

    try:
        with runtime_budget(limits):
            for _ in range(max_iterations):
                checkpoint('vector.newton_iteration')
                print(f'\n--- Iteration {_ + 1} ---', flush=True)
                print_vector('Current interval vector X:', [current[str(v)] for v in variables])
                if box_validator:
                    box_validator(current)
                box = {v: current[str(v)] for v in variables}
                smooth = [_smooth(eq, box) for eq in equations]
                values = [evaluate_box(eq, box) for eq in smooth]
                if any(not value.contains_zero() for value in values):
                    print('Stopped: F(X) excludes zero in at least one row; no root in this box.', flush=True)
                    return finish('NO_ROOT', 'A component enclosure excludes zero on the box.')
                from .derivatives import interval_jacobian
                jacobian = interval_jacobian(smooth, variables, box, differentiation_method)
                midpoint = {v: Interval.point(box[v].mid) for v in variables}
                print_vector('2. Midpoint vector m = mid(X):', [midpoint[v].lo for v in variables])
                f_midpoint = [evaluate_box(eq, midpoint) for eq in smooth]
                print_vector('3. Function result matrix F(m):', f_midpoint)
                print_matrix('4. Interval Jacobian J(X) (rows: functions; columns: variable order):', jacobian)
                rhs = [-value for value in f_midpoint]
                operator, regular, contraction_norm = 'INTERVAL_NEWTON', True, None
                try:
                    inverse = inverse_enclosure(jacobian)
                except (ValueError, ArithmeticError):
                    # Dependency in determinant/elimination bounds need not
                    # prevent an independent preconditioned contraction proof.
                    operator = 'KRAWCZYK'
                    k_image, inverse, contraction_norm = krawczyk_image(
                        jacobian, [midpoint[v] for v in variables], f_midpoint,
                        [box[v] for v in variables])
                    regular = contraction_norm < 1
                print_matrix('5. Matrix inverse enclosure V(X):' if operator == 'INTERVAL_NEWTON' else '5. Exact Krawczyk preconditioner C:', inverse)
                print('5. Substituted calculation: ' + ('N(X) = m - V(X) F(m).' if operator == 'INTERVAL_NEWTON' else 'K(X) = m - C F(m) + (I-C J(X))(X-m).'), flush=True)
                print_matrix('J(X) =', jacobian)
                print_vector('-F(m) =', rhs)
                print_vector('m =', [midpoint[v].lo for v in variables])
                if operator == 'INTERVAL_NEWTON':
                    print('With values: N(X) = ' + str([str(midpoint[v].lo) for v in variables])
                          + ' - ' + str([[format_scalar(value) for value in row] for row in inverse])
                          + ' * ' + str([format_scalar(value) for value in f_midpoint]), flush=True)
                else:
                    print('Krawczyk includes the enclosing remainder (I-C J(X))(X-m).', flush=True)
                step = [_sum(inverse[i][j]*rhs[j] for j in range(len(variables)))
                        for i in range(len(variables))]
                print_vector('Matrix product V(X) F(m):' if operator == 'INTERVAL_NEWTON' else 'Matrix product C F(m):', [-value for value in step])
                print_vector('Enclosed correction s:' if operator == 'INTERVAL_NEWTON' else 'Enclosed center correction -C F(m):', step)
                newton = {str(v): _outward_grid(midpoint[v] + step[i], digits=60)
                          for i, v in enumerate(variables)}
                if operator == 'KRAWCZYK':
                    newton = {str(v): k_image[i] for i, v in enumerate(variables)}
                    print('Using the preconditioned Krawczyk image; contraction norm bound: '
                          + str(contraction_norm), flush=True)
                intersection = {name: value.intersect(newton[name]) for name, value in current.items()}
                print_vector('5. Final Newton interval vector N(X) = m - V(X) F(m):' if operator == 'INTERVAL_NEWTON' else '5. Final Krawczyk interval vector K(X):', [newton[str(v)] for v in variables])
                print_vector('6. Updated interval vector X_new = X intersect N(X):',
                             [intersection[str(v)] if intersection[str(v)] is not None else 'EMPTY' for v in variables])
                history.append(dict(box=exact_box(current), newton_box=exact_box(newton), operator=operator,
                                    intersection={name: ([str(value.lo), str(value.hi)] if value is not None else None)
                                                  for name, value in intersection.items()},
                                    contraction_norm=str(contraction_norm) if contraction_norm is not None else None,
                                    midpoint={str(v): str(midpoint[v].lo) for v in variables},
                                    negative_f_midpoint=[[str(v.lo), str(v.hi)] for v in rhs],
                                    correction=[[str(v.lo), str(v.hi)] for v in
                                        (step if operator == 'INTERVAL_NEWTON' else
                                         [newton[str(v)] - midpoint[v] for v in variables])],
                                    inverse_enclosure=([[[str(v.lo), str(v.hi)] for v in row] for row in inverse]
                                                       if operator == 'INTERVAL_NEWTON' else None),
                                    preconditioner=([[[str(v.lo), str(v.hi)] for v in row] for row in inverse]
                                                    if operator == 'KRAWCZYK' else None),
                                    f_midpoint=[[str(v.lo), str(v.hi)] for v in f_midpoint],
                                    jacobian=[[[str(v.lo), str(v.hi)] for v in row] for row in jacobian]))
                if any(value is None for value in intersection.values()):
                    return finish('NO_ROOT', 'The vector Newton intersection is empty.')
                # Theorem 9.8 permits closed inclusion, including roots on a
                # box face. inverse_enclosure has proved every matrix in
                # J(X) nonsingular, enclosing all inverse actions on -F(m).
                if certificate is None and regular and all(current[name].lo <= value.lo and value.hi <= current[name].hi
                                               for name, value in newton.items()):
                    certificate = dict(kind='NEWTON_INCLUSION' if operator == 'INTERVAL_NEWTON' else 'KRAWCZYK_INCLUSION', box=exact_box(current),
                                       newton_box=exact_box(newton))
                    if operator == 'KRAWCZYK':
                        certificate['contraction_norm'] = str(contraction_norm)
                if certificate is None and regular and all(value.lo == value.hi == 0 for value in rhs):
                    certificate = dict(kind='EXACT_MIDPOINT_ROOT',
                                       point={str(v): str(midpoint[v].lo) for v in variables})
                if certificate is None and regular:
                    # A cheap exact root check complements inclusion when a
                    # root is on the boundary (textbook Example 9.7). Project
                    # the Newton enclosure center into X; proximity alone
                    # is never accepted as a zero.
                    candidate = {v: Interval.point(max(box[v].lo, min(box[v].hi, newton[str(v)].mid)))
                                 for v in variables}
                    candidate_values = [evaluate_box(eq, candidate) for eq in smooth]
                    if all(value.lo == value.hi == 0 for value in candidate_values):
                        certificate = dict(kind='EXACT_PROJECTED_ROOT',
                                           point={str(v): str(candidate[v].lo) for v in variables})
                certified = certificate is not None
                if certified:
                    print('Root existence proved: ' + certificate['kind'] +
                          '; uniqueness follows from verified Jacobian regularity.', flush=True)
                unchanged = intersection == current
                current = intersection
                # Reaching the requested width cannot replace an existence
                # proof. A few additional updates may establish inclusion in
                # an asymmetric enclosure after a Krawczyk contraction.
                if (certified and max(v.width for v in current.values()) <= tolerance) or unchanged:
                    return finish('VERIFIED_ROOT' if certified else 'UNRESOLVED',
                                  'Unique coupled root proved.' if certified else
                                  'Width limit or stalled contraction without an existence proof.')
            return finish('VERIFIED_ROOT' if certified else 'UNRESOLVED', 'Iteration limit reached.')
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        print(f'Interval Newton stopped: {error}', flush=True)
        return finish('VERIFIED_ROOT' if certified else 'UNRESOLVED', str(error))
