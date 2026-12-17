"""Resolve recorded critical boundary equations for root search and verification."""
from CriticalOperationDetection.symbolic_expression import _graph_resolver, _expression
import math
import sympy as sp


MAX_PARAMETER_MEMBERS = 4096


class ParameterFamilyLimit(ValueError):
    """Finite enumeration is unavailable on this search region."""


def boundary_equations(records, graph, symbols, *, internal_arithmetic=False,
                       variable=None, bounds=None, fixed_inputs=None, input_domains=None,
                       nominal_only=False):
    expand = None
    equations = []
    for record in records:
        readable = record.get('b_i', ())
        if isinstance(readable, str):
            readable = (readable,)
        metadata = record.get('boundaries', ())
        if nominal_only and (not metadata or not any('resolution_status' in boundary for boundary in metadata)):
            raise ValueError('Nominal boundary metadata is missing; identify critical operations again.')
        if metadata and any('resolution_status' in boundary for boundary in metadata):
            for boundary in metadata:
                if nominal_only:
                    equations.extend(_nominal_boundary_equations(boundary, symbols, variable,
                                      bounds, fixed_inputs, input_domains))
                    continue
                if boundary.get('resolution_status') == 'PARAMETERIZED' and (
                        input_domains is not None or any('rounding' in p for p in boundary.get('parameters', []))):
                    if variable is None and input_domains is None:
                        raise ValueError('Enumerate the integer boundary family within D before Interval Newton.')
                    members = _guarded_family_members(boundary, symbols, variable, bounds,
                                                      fixed_inputs, input_domains)
                    # Scalar searches enumerate alternatives separately. A coupled
                    # boundary row represents their union, hence the product.
                    equations.extend(members if input_domains is None else
                                     [sp.Mul(*members) if members else sp.Integer(1)])
                    continue
                if boundary.get('resolution_status') == 'PARAMETERIZED' and variable is not None:
                    from .interval_newton import evaluate
                    from ExecutionTracing.runtime import Interval
                    from fractions import Fraction
                    parameters = boundary.get('parameters', [])
                    if len(parameters) != 1 or parameters[0]['name'] != 'k':
                        raise ValueError('Unsupported boundary parameter family.')
                    k = sp.Symbol('k', integer=True)
                    source = boundary.get('arithmetic_boundary_function', boundary['boundary_function'])
                    expression = _expression(source, {**symbols, 'k': k}).subs(fixed_inputs or {})
                    coefficient = sp.expand(expression).coeff(k)
                    offset = expression.subs(k, 0)
                    if sp.simplify(expression-offset-k*coefficient) != 0:
                        raise ValueError('Boundary family must be affine in its integer parameter.')
                    if coefficient == 0:
                        equations.append(offset)
                        continue
                    domain = Interval(*(Fraction(str(v)) for v in bounds))
                    divisor = evaluate(coefficient, variable, domain)
                    if divisor.contains_zero():
                        raise ParameterFamilyLimit('Integer boundary family cannot be finitely bounded: its coefficient includes zero within D. Narrow D to exclude denominator zero.')
                    ratio = evaluate(offset, variable, domain) / -divisor
                    lower, upper = math.ceil(ratio.lo), math.floor(ratio.hi)
                    if upper-lower+1 > MAX_PARAMETER_MEMBERS:
                        raise ParameterFamilyLimit('Integer boundary family exceeds 4096 members; narrow D.')
                    excluded = set(parameters[0].get('exclude', []))
                    equations.extend(expression.subs(k, value) for value in range(lower, upper+1)
                                     if value not in excluded)
                    continue
                if boundary.get('resolution_status') != 'RESOLVED':
                    raise ValueError(f"Boundary equation unresolved for {record['operation_expression']}: "
                                     f"{boundary.get('resolution_reason') or 'Identify critical operations again.'}")
                if boundary.get('relation') != '= 0':
                    raise ValueError('Only zero boundary equations are supported.')
                source = (boundary.get('arithmetic_boundary_function', boundary['boundary_function'])
                          if internal_arithmetic else boundary['boundary_function'])
                equations.append(_expression(source, symbols))
            continue
        for index, source in enumerate(readable):
            if metadata and expand is None:
                expand = _graph_resolver(graph, symbols)
            equations.append(expand(metadata[index]['expression']) if index < len(metadata)
                             else _expression(source, symbols))
    return equations


def _nominal_boundary_equations(boundary, symbols, variable, bounds, fixed_inputs, input_domains):
    """Pass the marked algebraic formulas directly; guards stay in metadata."""
    branches = boundary.get('all_branch_combinations', [])
    if (boundary.get('branch_expansion_status') != 'COMPLETE' or not branches
            or any(branch.get('on_nominal_path') is None for branch in branches)):
        raise ValueError('Nominal boundary selection is unresolved; identify critical operations again for the current nominal inputs.')
    selected = [branch for branch in branches if branch.get('on_nominal_path') is True]
    if not selected:
        raise ValueError('No nominal branch was selected for a recorded boundary.')
    alternatives = []
    for branch in selected:
        bindings = {'k': sp.Symbol('k', integer=True), **symbols,
                    **{name: sp.Symbol(name, integer=True) for name in branch.get('parameters', [])}}
        substitutions = {bindings[name]: value for name, value in branch.get('nominal_parameters', {}).items()}
        function = _expression(branch['function'], bindings).subs(substitutions)
        expression = function
        parameters = [parameter for parameter in boundary.get('parameters', [])
                      if bindings.get(parameter['name']) in expression.free_symbols]
        if parameters:
            if variable is None and input_domains is None:
                raise ValueError('Enumerate the nominal integer boundary family within D before Interval Newton.')
            task = {**boundary, 'boundary_function': sp.sstr(expression), 'parameters': parameters}
            members = _guarded_family_members(task, symbols, variable, bounds, fixed_inputs, input_domains)
            expression = sp.Mul(*members) if members else sp.Integer(1)
        if expression.free_symbols-set(symbols.values()):
            raise ValueError('Nominal boundary retains unresolved integer parameters.')
        alternatives.append(expression)
    return alternatives


def _guarded_family_members(boundary, symbols, variable, bounds, fixed_inputs, input_domains):
    """Finite outward enumeration of all integer cells intersecting D."""
    from fractions import Fraction
    from ExecutionTracing.runtime import Interval
    from .interval_newton import evaluate
    parameters = boundary.get('parameters', [])
    bindings = {**symbols, **{p['name']: sp.Symbol(p['name'], integer=True) for p in parameters}}
    expression = _expression(boundary['boundary_function'], bindings)
    if expression.is_number:
        return [expression]
    environment = ({symbols[name]: Interval(*(Fraction(str(v)) for v in limits))
                    for name, limits in input_domains.items()} if input_domains is not None else
                   {variable: Interval(*(Fraction(str(v)) for v in bounds))})
    for symbol, value in (fixed_inputs or {}).items():
        environment[symbol] = Interval.point(Fraction(str(value)))
    choices = [{}]
    # Nested cells are constructed inside-out; the outer boundary k depends on
    # their values only through its original argument's interval enclosure.
    ordered = [p for p in parameters if p['name'] != 'k'] + [p for p in parameters if p['name'] == 'k']
    for parameter in ordered:
        if 'argument' not in parameter:
            raise ParameterFamilyLimit('Integer family has no bounded enumeration argument; identify critical operations again.')
        argument = _expression(parameter['argument'], bindings)
        next_choices = []
        for choice in choices:
            try:
                interval = evaluate(argument.subs(choice), environment, None, allow_branch_hull=True)
            except (ValueError, ArithmeticError, NotImplementedError) as error:
                raise ParameterFamilyLimit(f'Integer family cannot be bounded on D: {error}') from error
            rounding = parameter['rounding']
            lower = math.ceil(interval.lo) if rounding != 'floor' else math.floor(interval.lo)
            upper = math.floor(interval.hi) if rounding == 'integer_values' else (
                math.ceil(interval.hi) if rounding == 'ceil' else math.floor(interval.hi))
            if upper-lower+1+len(next_choices) > MAX_PARAMETER_MEMBERS:
                raise ParameterFamilyLimit('Integer boundary family exceeds 4096 members; narrow D.')
            excluded = parameter.get('exclude', [])
            next_choices.extend({**choice, bindings[parameter['name']]: value}
                                for value in range(lower, upper+1) if value not in excluded)
        choices = next_choices
    return list(dict.fromkeys(expression.subs(choice).subs(fixed_inputs or {}) for choice in choices))
