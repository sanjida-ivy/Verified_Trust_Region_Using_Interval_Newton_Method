"""Critical primitives, symbolic boundary functions, and validity conditions.

The formulas are templates: a and b denote operands, X an input box, and m
its nominal point. They describe conditions, not evaluated certificates.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class CriticalRule:
    operation_type: str
    boundary_rule: str
    boundary_function: str
    valid_condition: str

    def as_tuple(self, operation):
        """Return C_i = (operation, type, b_i, V_i)."""
        return (operation, self.operation_type,
                self.boundary_function, self.valid_condition)


_SAME_SIGN = 'sgn(a(X) - b(X)) = sgn(a(m) - b(m))'
_NONZERO_ARGUMENT = '0 not in a(X)'
CRITICAL_OPERATIONS = {
    '/': CriticalRule('Domain', 'denominator_zero', 'b', '0 not in b(X)'),
    '//': CriticalRule('Domain / Discontinuous', 'floor_division',
                       'b; a - k*b (k integer)',
                       '0 not in b(X) and floor(a(X)/b(X)) is constant'),
    '%': CriticalRule('Domain / Discontinuous', 'remainder',
                      'b; a - k*b (k integer)',
                      '0 not in b(X) and floor(a(X)/b(X)) is constant'),
    'sqrt': CriticalRule('Domain', 'argument_zero', 'a', 'inf(a(X)) >= 0'),
    'log': CriticalRule('Domain', 'logarithm', 'a', 'inf(a(X)) > 0'),
    'log10': CriticalRule('Domain', 'argument_zero', 'a', 'inf(a(X)) > 0'),
    'abs': CriticalRule('Nonsmooth', 'argument_zero', 'a', _NONZERO_ARGUMENT),
    'fabs': CriticalRule('Nonsmooth', 'argument_zero', 'a', _NONZERO_ARGUMENT),
    'relu': CriticalRule('Nonsmooth', 'argument_zero', 'a', _NONZERO_ARGUMENT),
    'min': CriticalRule('Nonsmooth', 'operand_ties', 'a - b',
                        '0 not in (a(X) - b(X))'),
    'max': CriticalRule('Nonsmooth', 'operand_ties', 'a - b',
                        '0 not in (a(X) - b(X))'),
    '**': CriticalRule('Domain', 'power', 'a',
                       'inf(a(X)) > 0 (sufficient real-domain condition)'),
    'pow': CriticalRule('Domain', 'power', 'a',
                        'inf(a(X)) > 0 (sufficient real-domain condition)'),
    'asin': CriticalRule('Domain', 'unit_interval', 'a - 1; a + 1',
                         'a(X) subset of [-1, 1]'),
    'acos': CriticalRule('Domain', 'unit_interval', 'a - 1; a + 1',
                         'a(X) subset of [-1, 1]'),
    'tan': CriticalRule('Domain', 'tangent_poles', 'a - (pi/2 + k*pi) (k integer)',
                        'a(X) contains no pi/2 + k*pi (k integer)'),
    'floor': CriticalRule('Discontinuous', 'integer_crossing', 'a - k (k integer)',
                          'floor(a(X)) is constant'),
    'trunc': CriticalRule('Discontinuous', 'trunc_integer_crossing', 'a - k (k nonzero integer)',
                          'trunc(a(X)) is constant'),
    'ceil': CriticalRule('Discontinuous', 'integer_crossing', 'a - k (k integer)',
                         'ceil(a(X)) is constant'),
    '<': CriticalRule('Branch', 'operand_ties', 'a - b', _SAME_SIGN),
    '<=': CriticalRule('Branch', 'operand_ties', 'a - b', _SAME_SIGN),
    '>': CriticalRule('Branch', 'operand_ties', 'a - b', _SAME_SIGN),
    '>=': CriticalRule('Branch', 'operand_ties', 'a - b', _SAME_SIGN),
    '==': CriticalRule('Branch', 'operand_ties', 'a - b', _SAME_SIGN),
    '!=': CriticalRule('Branch', 'operand_ties', 'a - b', _SAME_SIGN),
}


def get_critical_operation(operation):
    """Return the four-part symbolic C_i tuple; unknown operations raise KeyError.

    min/max templates apply pairwise to all operands. For two-argument log,
    the base additionally requires inf(b(X)) > 0 and 0 not in (b(X) - 1).
    Interval sign equality means every point has the nominal scalar sign;
    an interval containing both signs never satisfies that condition.
    """
    return CRITICAL_OPERATIONS[operation].as_tuple(operation)
