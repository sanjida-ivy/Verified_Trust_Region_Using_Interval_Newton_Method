"""Operator expansion of floor; % follows Python remainder semantics."""
from ._operation import Operation


def expand(operands, constant, compare, negate, select, apply):
    (value,) = operands
    one = constant(1)
    condition = compare('>=', value, constant(0))
    nonnegative = apply('-', [value, apply('%', [value, one])])
    negative = apply('-', [value, apply('%', [value, one])])
    return select(condition, nonnegative, negative)


OPERATION = Operation('floor', expand)
