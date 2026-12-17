"""Select local formulas using recorded nominal branches, not root feasibility."""
import math
from fractions import Fraction

import sympy as sp

from ExecutionTracing.runtime import Interval
from .symbolic_expression import _expression


def annotate_nominal_branches(rows, nodes, incoming, parameters, symbols):
    def bounds(reference):
        node = nodes[reference]
        limits = node.get('nominal_bounds')
        return Interval(*(Fraction(value) for value in limits)) if limits else Interval.point(Fraction(node['value']))

    def operands(reference):
        refs = nodes[reference].get('operands')
        return refs if refs is not None else [source for _, source in sorted(incoming.get(reference, []))]

    def selected(reference):
        node = nodes[reference]
        operation = node.get('operation', node['label'])
        refs = operands(reference)
        if operation in ('abs', 'fabs', 'relu', 'trunc'):
            argument = bounds(refs[0])
            return 0 if argument.lo >= 0 else 1 if argument.hi < 0 else None
        if operation in ('min', 'max'):
            values = [bounds(ref) for ref in refs]
            for index, value in enumerate(values):
                if all(index == other or (
                    (value.hi < argument.lo if other < index else value.hi <= argument.lo)
                    if operation == 'min' else
                    (value.lo > argument.hi if other < index else value.lo >= argument.hi))
                    for other, argument in enumerate(values)):
                    return index
            return None
        if node['kind'] == 'comparison':
            return 0 if node['value'] else 1
        return 0

    nominal_parameters = {}
    for reference, symbol in parameters.items():
        if nodes[reference].get('operation', nodes[reference]['label']) == '%':
            refs = operands(reference)
            quotient = bounds(refs[0])/bounds(refs[1])
            lower, upper = math.floor(quotient.lo), math.floor(quotient.hi)
        else:
            value = bounds(reference)
            lower, upper = value.lo, value.hi
        if lower == upper and Fraction(lower).denominator == 1:
            nominal_parameters[str(symbol)] = int(lower)
    environment = {symbols[node['label']]: bounds(node['id']) for node in nodes.values()
                   if node['kind'] == 'input'}
    bindings = {'k': sp.Symbol('k', integer=True), **symbols,
                **{str(symbol): symbol for symbol in parameters.values()}}
    substitutions = {symbol: nominal_parameters[str(symbol)] for symbol in parameters.values()
                     if str(symbol) in nominal_parameters}
    for row in rows:
        decisions = [selected(reference) for reference in row['choices']]
        mismatched = any(actual is not None and actual != choice
                         for actual, choice in zip(decisions, row['choices'].values()))
        nominal = False if mismatched else None if None in decisions else True
        if nominal is True and len(substitutions) != len(parameters):
            nominal = None
        if nominal is True:
            from Apply_Interval_Newton_Method.interval_newton import _branch_condition
            try:
                selection = _expression(row.get('nominal_selection_condition', 'True'), bindings).subs(substitutions)
                # Integer boundary-family indices are not execution choices;
                # retain their alternatives with their explicit family guards.
                nominal = (True if selection.free_symbols-set(environment) else
                           _branch_condition(selection, environment, None))
            except (ValueError, ArithmeticError, TypeError, NotImplementedError):
                nominal = None
        row['on_nominal_path'] = nominal
        row['nominal_parameters'] = nominal_parameters
        if nominal is True:
            function = _expression(row['function'], bindings).subs(substitutions)
            row['nominal_function'] = sp.sstr(function)
            row['nominal_equation'] = f'{sp.sstr(function)} = 0'
