"""Python remainder formula with its nonzero-denominator domain guard.

Registered under the infix operation ``%``. A user function named ``mod``
remains an ordinary entry point, rather than a new Python/math builtin.
Boundary detection separately handles b=0 and a-k*b=0 for integer k.
"""
from ._operation import Operation


def internal_branches(dividend, divisor):
    """Describe real remainder using floor, including negative divisors."""
    return (
        (('domain', f'({divisor}) == 0', 'comparison'),
         ('quotient', f'q = ({dividend}) / ({divisor})', 'operation'),
         ('integer', 'k = floor(q)', 'operation'),
         ('product', f'p = ({divisor}) * k', 'operation'),
         ('positive', f'f(x) = ({dividend}) - p', 'operation'),
         ('error', 'Undefined: modulo by zero (require b != 0)', 'assertion')),
        (('domain', 'quotient', 'False', 'positive'),
         ('domain', 'error', 'True', 'negative'),
         ('quotient', 'integer', '', 'positive'),
         ('integer', 'product', '', 'positive'),
         ('product', 'positive', '', 'positive'),
         ('positive', 'result', '', 'positive')),
    )


OPERATION = Operation('%', internal_branches=internal_branches)
