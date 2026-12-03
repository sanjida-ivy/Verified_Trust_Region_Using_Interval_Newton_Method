"""Graph operation for abs."""

from ._operation import Operation


def expand(operands, constant, compare, negate, select, apply=None):
    (value,) = operands
    return select(compare('<', value, constant(0)), negate(value), value)

OPERATION = Operation("abs", expand)
