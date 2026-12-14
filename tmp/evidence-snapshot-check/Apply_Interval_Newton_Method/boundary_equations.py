"""Resolve recorded critical boundary equations for root search and verification."""
from CriticalOperationDetection.symbolic_expression import _graph_resolver, _expression
import math
import sympy as sp


MAX_PARAMETER_MEMBERS = 4096


class ParameterFamilyLimit(ValueError):
    """Finite enumeration is unavailable on this search region."""


def boundary_equations(records, graph, symbols, *, internal_arithmetic=False,
                       variable=None, bounds=None, fixed_inputs=None):
    expand = None
    equations = []
    for record in records:
        readable = record.get('b_i', ())
        if isinstance(readable, str):
            readable = (readable,)
        metadata = record.get('boundaries', ())
        if metadata and any('resolution_status' in boundary for boundary in metadata):
            for boundary in metadata:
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
