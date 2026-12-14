"""Shared left fold for ordered scalar selections."""


def fold_selection(operands, compare, select, relation):
    left, *remaining = operands
    for right in remaining:
        unequal = compare('!=', left, right)
        ordered = select(compare(relation, left, right), left, right)
        left = select(unequal, ordered, left)
    return left
