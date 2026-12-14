"""Real arccos with its closed unit-interval domain."""
from ._operation import Operation


def internal_branches(argument):
    return (
        (('domain', f'({argument}) < -1 or ({argument}) > 1', 'comparison'),
         ('positive', f'arccos({argument})', 'operation'),
         ('error', 'Undefined over the reals: require -1 <= x <= 1', 'assertion')),
        (('domain', 'positive', 'False', 'positive'),
         ('domain', 'error', 'True', 'negative'),
         ('positive', 'result', '', 'positive')),
    )


OPERATION = Operation('acos', internal_branches=internal_branches)
