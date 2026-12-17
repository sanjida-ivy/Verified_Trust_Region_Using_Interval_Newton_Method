"""Midpoint Interval Newton with exact rational/outward interval arithmetic."""
from fractions import Fraction
from copy import deepcopy
import math

import sympy as sp
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SUBDIVISIONS, MAX_NEWTON_ITERATIONS

SELECTED_ROOT_VARIABLE = True
INTERNAL_ARITHMETIC_BOUNDARIES = True
MULTI_ROOT_ISOLATION = True
AUTO_INPUT_ROOT_SEARCH = True
ROOT_SEARCH_STOP_REASONS = True
INTERVAL_AD_BACKENDS = True
LOCAL_PARAMETER_COVERAGE = True
VECTOR_INTERVAL_EVALUATION = True

from ExecutionTracing.runtime import (
    Interval, elementary, monotone_function, pi_interval,
    RuntimeLimits, runtime_budget, checkpoint,
    _outward_grid,
)


def _branch_condition(condition, variable, interval):
    """Decide a symbolic guard throughout X, returning None if it can switch."""
    if condition == sp.true:
        return True
    if condition == sp.false:
        return False
    if condition.func in (sp.And, sp.Or):
        values = [_branch_condition(arg, variable, interval) for arg in condition.args]
        if condition.func == sp.And:
            return False if False in values else True if all(value is True for value in values) else None
        return True if True in values else False if all(value is False for value in values) else None
    if condition.func == sp.Not:
        value = _branch_condition(condition.args[0], variable, interval)
        return None if value is None else not value
    relation = getattr(condition, 'rel_op', None)
    if relation is None:
        raise ValueError('Unsupported internal arithmetic branch condition.')
    difference = evaluate(condition.lhs, variable, interval)-evaluate(condition.rhs, variable, interval)
    yes, no = {
        '<': (difference.hi < 0, difference.lo >= 0),
        '<=': (difference.hi <= 0, difference.lo > 0),
        '>': (difference.lo > 0, difference.hi <= 0),
        '>=': (difference.lo >= 0, difference.hi < 0),
        '==': (difference.lo == difference.hi == 0, not difference.contains_zero()),
        '!=': (not difference.contains_zero(), difference.lo == difference.hi == 0),
    }[relation]
    return True if yes else False if no else None


def evaluate(expression, variable, interval, *, allow_branch_hull=False):
    """Enclose a supported symbolic expression; never use floating lambdify."""
    checkpoint('symbolic.interval_evaluation')
    if expression.is_Symbol and isinstance(variable, dict):
        if expression not in variable:
            raise ValueError(f'No interval supplied for {expression}.')
        return variable[expression]
    if expression.func in (sp.Min, sp.Max):
        values = [evaluate(arg, variable, interval, allow_branch_hull=allow_branch_hull)
                  for arg in expression.args]
        is_min = expression.func == sp.Min
        for i, value in enumerate(values):
            if all(i == j or (value.hi < other.lo if is_min else value.lo > other.hi)
                   for j, other in enumerate(values)):
                return value
        if allow_branch_hull:
            combine = min if is_min else max
            return Interval(combine(value.lo for value in values),
                            combine(value.hi for value in values))
        raise ValueError('A min/max selection boundary is not excluded on X; subdivide before applying scalar Interval Newton.')
    if isinstance(expression, sp.Piecewise):
        possible = []
        for function, condition in expression.args:
            try:
                applies = _branch_condition(condition, variable, interval)
            except ValueError:
                if not allow_branch_hull:
                    raise
                applies = None
            if applies is None:
                if not allow_branch_hull:
                    raise ValueError('An internal arithmetic branch can switch on X; restrict the interval before applying scalar Interval Newton.')
            if applies is not False:
                possible.append(evaluate(function, variable, interval, allow_branch_hull=allow_branch_hull))
            if applies is True:
                break
        if possible:
            return Interval(min(value.lo for value in possible), max(value.hi for value in possible))
        raise ValueError('No internal arithmetic branch is defined on X.')
    if expression == variable:
        return interval
    if expression.is_Rational:
        return Interval.point(Fraction(int(expression.p), int(expression.q)))
    if expression == sp.pi:
        return pi_interval()
    if expression == sp.E:
        return monotone_function('exp', Interval.point(1))
    if expression.func in (sp.floor, sp.ceiling):
        value = evaluate(expression.args[0], variable, interval, allow_branch_hull=allow_branch_hull)
        rounding = math.floor if expression.func == sp.floor else math.ceil
        lower, upper = rounding(value.lo), rounding(value.hi)
        if lower != upper and not allow_branch_hull:
            raise ValueError('A rounding cell can switch on X; subdivide before Interval Newton.')
        return Interval(lower, upper)
    if expression.func == sp.Mod:
        a, b = [evaluate(arg, variable, interval, allow_branch_hull=allow_branch_hull)
                for arg in expression.args]
        ratio = a/b
        lower, upper = math.floor(ratio.lo), math.floor(ratio.hi)
        if lower != upper and not allow_branch_hull:
            raise ValueError('A remainder cell can switch on X; subdivide before Interval Newton.')
        return a-Interval(lower, upper)*b
    arguments = [evaluate(arg, variable, interval, allow_branch_hull=allow_branch_hull) for arg in expression.args]
    if expression.func == sp.Add:
        result = Interval.point(0)
        for arg in arguments:
            result = result + arg
        return result
    if expression.func == sp.Mul:
        result = Interval.point(1)
        for arg in arguments:
            result = result * arg
        return result
    if expression.func == sp.Pow:
        base, exponent = arguments
        if exponent.lo == exponent.hi and exponent.lo.denominator == 1:
            return base.power(int(exponent.lo))
        if allow_branch_hull and exponent.lo == exponent.hi == Fraction(1, 2):
            return monotone_function('sqrt', base)
        if base.lo <= 0:
            raise ValueError('A noninteger power requires a strictly positive base on the entire interval.')
        return monotone_function('exp', exponent * monotone_function('log', base))
    if expression.func in (sp.Abs, sp.sign):
        value = arguments[0]
        if value.contains_zero():
            if allow_branch_hull:
                return Interval(0, max(-value.lo, value.hi)) if expression.func == sp.Abs else Interval(-1, 1)
            raise ValueError('Cannot establish continuous differentiability across an absolute-value/sign boundary.')
        if expression.func == sp.sign:
            return Interval.point(1 if value.lo > 0 else -1)
        return value if value.lo > 0 else -value
    name = expression.func.__name__
    if name in ('log', 'exp'):
        return monotone_function(name, arguments[0])
    if name in ('sin', 'cos', 'tan', 'asin', 'acos', 'atan', 'sinh', 'cosh', 'tanh'):
        # Inverse trig endpoints do not have finite derivatives.
        if name in ('asin', 'acos') and not (-1 < arguments[0].lo <= arguments[0].hi < 1):
            raise ValueError('Inverse trig needs an argument strictly inside (-1, 1).')
        return elementary(name, arguments[0])
    raise ValueError(f'Unsupported symbolic expression: {expression}')


def interval_text(interval):
    if interval is None:
        return 'Empty'
    endpoints = []
    for value, direction in ((interval.lo, -math.inf), (interval.hi, math.inf)):
        rounded = float(value)
        if (direction < 0 and Fraction(rounded) > value) or (direction > 0 and Fraction(rounded) < value):
            rounded = math.nextafter(rounded, direction)
        endpoints.append(f'{rounded:.17g}')
    return f'[{endpoints[0]}, {endpoints[1]}]'


def interval_newton(expression, variable, bounds, tolerance=1e-8, max_iterations=MAX_NEWTON_ITERATIONS,
                    differentiation_method='Symbolic Differentiation'):
    """Apply the linked algorithm to one C1 boundary equation on X0.

    A strict Newton inclusion proves existence; a nonzero derivative proves
    at most one root. A narrow interval alone proves neither existence nor uniqueness.
    """
    tolerance = Fraction(str(tolerance))
    if tolerance <= 0 or type(max_iterations) is not int or max_iterations < 1:
        raise ValueError('Tolerance and maximum iterations must be positive.')
    current = Interval(*(Fraction(str(value)) for value in bounds))
    if expression.free_symbols - {variable}:
        raise ValueError('Fix all other inputs at their nominal values first.')
    from .derivatives import prepare_derivative
    derivative, slope_at = prepare_derivative(expression, variable, differentiation_method)
    history, existence = [], False
    result = {'function': str(expression), 'derivative': str(derivative), 'differentiation_method': differentiation_method,
              'initial_interval': interval_text(current),
              'initial_exact_bounds': [str(current.lo), str(current.hi)], 'iterations': 0,
              'derivative_interval': '', 'tolerance_reached': False,
              'history': history, 'root_verified': False, 'unique': False}

    def finish(status, reason):
        result.update(status=status, reason=reason, interval=interval_text(current),
                      exact_bounds=None if current is None else [str(current.lo), str(current.hi)],
                      tolerance_reached=current is not None and current.width <= tolerance,
                      iterations=len(history), root_verified=existence, unique=existence)
        return result

    try:
        with runtime_budget(RuntimeLimits(seconds=ANALYSIS_SECONDS)):
            # Definedness/smoothness of every supported subexpression and its
            # symbolic derivative must be established on the complete X0.
            evaluate(expression, variable, current)
            slope_at(current)
            for _ in range(max_iterations):
                slope = slope_at(current)
                result['derivative_interval'] = interval_text(slope)
                if slope.contains_zero():
                    return finish('NOT_APPLICABLE', 'The derivative interval contains zero; standard Interval Newton stops.')
                midpoint = Interval.point(current.mid)
                value = evaluate(expression, variable, midpoint)
                # Outward rounding keeps successive rational denominators
                # bounded while retaining the enclosing Newton formula.
                newton = _outward_grid(midpoint - value / slope, digits=60)
                intersection = current.intersect(newton)
                history.append({'Iteration': len(history)+1, 'X': interval_text(current),
                                "F′(X)": interval_text(slope), 'Midpoint': str(current.mid),
                                'f(midpoint)': interval_text(value), 'N': interval_text(newton),
                                'Intersection': interval_text(intersection),
                                'width_before': str(current.width),
                                'width_after': None if intersection is None else str(intersection.width),
                                'lower_after': None if intersection is None else str(intersection.lo),
                                'upper_after': None if intersection is None else str(intersection.hi),
                                'shrink_percent': None if intersection is None or current.width == 0 else
                                    float(100*(current.width-intersection.width)/current.width)})
                if intersection is None:
                    current = None
                    existence = False
                    return finish('NO_ROOT', 'The Newton intersection is empty: no root in the initial interval.')
                existence = existence or (current.lo <= newton.lo and newton.hi <= current.hi)
                existence = existence or value.lo == value.hi == 0
                # Exact endpoint roots also establish existence on a closed X0.
                if not existence:
                    for endpoint in (current.lo, current.hi):
                        endpoint_value = evaluate(expression, variable, Interval.point(endpoint))
                        if endpoint_value.lo == endpoint_value.hi == 0:
                            existence = True
                unchanged = intersection == current
                current = intersection
                if current.width <= tolerance:
                    return finish('VERIFIED_ROOT' if existence else 'UNRESOLVED',
                                  'Tolerance reached; a unique root is proved.' if existence else
                                  'Tolerance reached without a root-existence proof.')
                if unchanged:
                    return finish('VERIFIED_ROOT' if existence else 'UNRESOLVED',
                                  'Contraction stalled; unique root enclosure retained.' if existence else
                                  'Contraction stalled without a root-existence proof.')
            return finish('VERIFIED_ROOT' if existence else 'UNRESOLVED',
                          'Iteration limit reached; unique root enclosure retained.' if existence else
                          'Iteration limit reached without a root-existence proof.')
    except (ValueError, ArithmeticError, TypeError, NotImplementedError, RecursionError) as error:
        return finish('UNRESOLVED', str(error))


def _apply_interval_newton(critical_operations, nominal_graph, input_domains, *,
                          epsilon=1e-6, tolerance=1e-8, max_iterations=MAX_NEWTON_ITERATIONS,
                          max_subdivisions=MAX_SUBDIVISIONS, candidate_intervals=None, roots_only=False,
                          root_variable=None, max_seconds=ANALYSIS_SECONDS, differentiation_method='Symbolic Differentiation'):
    """Isolate boundaries, construct closed candidates, and verify each path."""
    if roots_only:
        from .boundary_equations import boundary_equations, ParameterFamilyLimit
        from .root_isolation import isolate_boundary_roots
        symbols = {name: sp.Symbol(name, real=True) for name in input_domains}
        if not symbols:
            raise ValueError('At least one input variable is required for scalar root search.')
        if root_variable is not None and root_variable not in symbols:
            raise ValueError('The requested root variable is not an input.')
        analyzed_inputs = list(symbols) if root_variable is None else [root_variable]
        fixed = {symbols[name]: sp.Rational(value)
                 for name, value in nominal_graph['nominal_inputs'].items()}
        checks, searches, search_cache = [], [], {}
        for name, variable in symbols.items():
            if name not in analyzed_inputs:
                continue
            substitutions = {other: value for other, value in fixed.items() if other != variable}
            pairs = []
            operation_sources = []
            for record_index, record in enumerate(critical_operations):
                try:
                    options = dict(variable=variable, bounds=input_domains[name], fixed_inputs=substitutions)
                    source = boundary_equations([record], nominal_graph, symbols, **options)
                    arithmetic = boundary_equations([record], nominal_graph, symbols, internal_arithmetic=True, **options)
                    pairs.extend(zip(source, arithmetic))
                    operation_sources.extend((record_index, record.get('operation_expression', 'Unknown operation')) for _ in source)
                except (ValueError, ArithmeticError, NotImplementedError) as error:
                    searches.append({'input': name, 'function': record.get('operation_expression', ''),
                        'source_boundary_equations': record.get('boundary_equations', []),
                        'operation_expression': record.get('operation_expression', ''),
                        'critical_operation_index': record_index, 'fixed_inputs': {str(k):str(v) for k,v in substitutions.items()},
                        'failure_kind': 'parameter_family_limit' if isinstance(error, ParameterFamilyLimit) else 'boundary_error',
                        'domain': str(input_domains[name]), 'domain_exact_bounds': list(map(str,input_domains[name])), 'roots': [], 'newton_checks': [],
                        'subdivisions': 0, 'subdivision_limit': max_subdivisions, 'time_limit_seconds': max_seconds, 'elapsed_seconds': 0,
                        'unresolved_intervals': [{'interval': str(input_domains[name]), 'exact_bounds': list(map(str,input_domains[name])), 'reason': str(error)}],
                        'search_complete': False, 'stopping_reason': str(error), 'status': 'UNRESOLVED'})
            for boundary_index, (source_equation, original) in enumerate(pairs):
                equation = original.subs(substitutions)
                cache_key = (equation, variable, tuple(map(str, input_domains[name])))
                reused = cache_key in search_cache
                if not reused:
                    search_cache[cache_key] = isolate_boundary_roots(
                        equation, variable, input_domains[name], tolerance, max_iterations, max_subdivisions,
                        max_seconds=max_seconds, differentiation_method=differentiation_method)
                # Reuse a mathematical search without merging operation records
                # or allowing one record's provenance to overwrite another's.
                search = deepcopy(search_cache[cache_key])
                search['reused_search'] = reused
                metadata = {'input': name, 'boundary_index': boundary_index,
                            'critical_operation_index': operation_sources[boundary_index][0],
                            'operation_expression': operation_sources[boundary_index][1],
                            'source_boundary_equations': [str(source_equation) + ' = 0'],
                            'internal_arithmetic_equation': str(original) + ' = 0',
                            'fixed_inputs': {str(other): str(value) for other, value in substitutions.items()}}
                search.update(metadata)
                for check in search['newton_checks']+search['roots']:
                    check.update(metadata)
                checks.extend(search['newton_checks'])
                searches.append(search)
        return {'mode': 'boundary_roots', 'newton_checks': checks,
                'boundary_searches': searches,
                'search_complete': all(search['search_complete'] for search in searches),
                'analyzed_inputs': analyzed_inputs,
                'differentiation_method': differentiation_method,
                'scope': 'Coordinate roots; other inputs fixed at nominal values.'}
    from Apply_Interval_Newton_Method.verification import verify_intervals
    return verify_intervals(critical_operations, nominal_graph, input_domains,
                            epsilon, tolerance, max_iterations, max_subdivisions,
                            candidate_intervals=candidate_intervals, differentiation_method=differentiation_method)


def apply_interval_newton(critical_operations, nominal_graph, input_domains, *,
                          epsilon=1e-6, tolerance=1e-8, max_iterations=MAX_NEWTON_ITERATIONS,
                          max_subdivisions=MAX_SUBDIVISIONS, candidate_intervals=None, roots_only=False,
                          root_variable=None, max_seconds=ANALYSIS_SECONDS, differentiation_method='Symbolic Differentiation'):
    """Use the normal workflow; retry only unbounded parameter families locally."""
    options = dict(epsilon=epsilon, tolerance=tolerance, max_iterations=max_iterations,
                   max_subdivisions=max_subdivisions, candidate_intervals=candidate_intervals,
                   roots_only=roots_only, root_variable=root_variable, max_seconds=max_seconds,
                   differentiation_method=differentiation_method)
    result = _apply_interval_newton(critical_operations, nominal_graph, input_domains, **options)
    if roots_only and any(search.get('failure_kind') == 'parameter_family_limit'
                          for search in result['boundary_searches']):
        from .local_coverage import retain_local_parameter_coverage
        result = retain_local_parameter_coverage(
            result, critical_operations, nominal_graph, input_domains, options, _apply_interval_newton)
    return result


