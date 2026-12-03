"""Graph operation for ReLU."""
from ._operation import Operation


def expand(operands, constant, compare, negate, select, apply=None):
    (value,) = operands
    zero = constant(0)
    return select(compare('<', value, zero), zero, value)


OPERATION = Operation('relu', expand)
