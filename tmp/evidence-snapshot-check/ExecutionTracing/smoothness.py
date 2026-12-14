"""Sufficient C1 conditions for active primitives in a real-arithmetic trace.

These checks supplement enclosing evaluation (which proves definedness).
They deliberately reject uncertain switching surfaces rather than infer
smoothness from samples or a small interval width.
"""
import math


def require_smooth_operation(operation, arguments, references=(), *, depends_on_inputs=True,
                             dependent_arguments=None):
    if not depends_on_inputs:
        return  # A defined constant operation is constant as a function of inputs.
    argument = arguments[0]
    if operation in ('abs', 'fabs', 'relu') and argument.contains_zero():
        raise ValueError('An absolute-value/ReLU boundary is not excluded.')
    if operation == 'sqrt' and argument.lo <= 0:
        raise ValueError('Square root requires a strictly positive argument for this C1 proof.')
    if operation in ('asin', 'acos') and not (-1 < argument.lo <= argument.hi < 1):
        raise ValueError('Inverse trig derivative boundary is not excluded.')
    if operation in ('min', 'max'):
        selected = any(all(i == j or (references and references[i] == references[j]) or
                           (value.hi < other.lo if operation == 'min' else value.lo > other.hi)
                           for j, other in enumerate(arguments))
                       for i, value in enumerate(arguments))
        if not selected:
            raise ValueError('Cannot prove a fixed smooth min/max selection.')
    if operation in ('floor', 'ceil', 'trunc', '//', '%'):
        quotient = argument / arguments[1] if operation in ('//', '%') else argument
        if operation == 'trunc' and -1 < quotient.lo <= quotient.hi < 1:
            return  # Truncation has no jump at zero.
        integer = math.floor(quotient.lo)
        if not integer < quotient.lo <= quotient.hi < integer + 1:
            raise ValueError('An integer quotient boundary is not strictly excluded for C1 verification.')
    if operation in ('**', 'pow'):
        exponent = arguments[1]
        integer_power = (exponent.lo == exponent.hi and exponent.lo.denominator == 1
                         and (dependent_arguments is None or not dependent_arguments[1]))
        if not integer_power and argument.lo <= 0:
            raise ValueError('A noninteger or variable power requires a strictly positive base for C1 verification.')


def require_smooth_comparison(arguments, references, dependent):
    if dependent and references[0] != references[1] and (arguments[0] - arguments[1]).contains_zero():
        raise ValueError('A comparison switching boundary is not excluded.')
