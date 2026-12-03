"""Graph operation for min."""

from ._operation import Operation
from ._selection import fold_selection


def expand(operands, constant, compare, negate, select, apply=None):
    return fold_selection(operands, compare, select, '<')

OPERATION = Operation("min", expand)
