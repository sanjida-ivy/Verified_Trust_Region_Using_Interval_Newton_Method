"""Natural logarithm and change-of-base formulas with real-domain guards."""
from ._operation import Operation


def internal_branches(argument, base=None):
    if base is None:
        return (
            (('domain', f'({argument}) <= 0', 'comparison'),
             ('positive', f'ln({argument})', 'operation'),
             ('error', 'Undefined over the reals: x <= 0', 'assertion')),
            (('domain', 'positive', 'False', 'positive'),
             ('domain', 'error', 'True', 'negative'),
             ('positive', 'result', '', 'positive')),
        )
    return (
        (('domain', f'({argument}) <= 0 or ({base}) <= 0 or ({base}) == 1', 'comparison'),
         ('ln_x', f'ln_x = ln({argument})', 'operation'),
         ('ln_b', f'ln_b = ln({base})', 'operation'),
         ('positive', 'f(x) = ln_x / ln_b', 'operation'),
         ('error', 'Undefined: require x > 0, b > 0, b != 1', 'assertion')),
        (('domain', 'ln_x', 'False', 'positive'),
         ('domain', 'ln_b', 'False', 'positive'),
         ('domain', 'error', 'True', 'negative'),
         ('ln_x', 'positive', 'numerator', 'positive'),
         ('ln_b', 'positive', 'denominator', 'positive'),
         ('positive', 'result', '', 'positive')),
    )


OPERATION = Operation('log', internal_branches=internal_branches)
