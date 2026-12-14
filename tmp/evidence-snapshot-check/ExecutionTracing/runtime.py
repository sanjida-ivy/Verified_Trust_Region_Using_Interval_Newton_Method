"""Nominal arithmetic and resource budgets used while interpreting Python source.

These helpers support graph construction and execution tracing; they do not
perform trust-region verification.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import math
import time
from decimal import Decimal, localcontext, ROUND_FLOOR, ROUND_CEILING
from fractions import Fraction
from math import factorial
from functools import lru_cache
from .analysis_limits import ANALYSIS_SECONDS


# Runtime limits

@dataclass(frozen=True)
class RuntimeLimits:
    seconds: float = ANALYSIS_SECONDS
    family_size: int = 4096
    rational_bits: int = 1048576
    depth: int = 256

    def __post_init__(self):
        if not math.isfinite(self.seconds) or self.seconds <= 0:
            raise ValueError('seconds must be finite and positive')
        for name in ('family_size', 'rational_bits', 'depth'):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(name + ' must be a positive integer')


class BudgetExceeded(ValueError):
    def __init__(self, diagnostic):
        self.diagnostic = diagnostic
        super().__init__(str(diagnostic))


class Budget:
    def __init__(self, limits, inputs):
        self.limits, self.inputs = limits, inputs
        self.started = time.monotonic()

    def checkpoint(self, operation, **details):
        elapsed = time.monotonic() - self.started
        if elapsed >= self.limits.seconds:
            raise BudgetExceeded({'operation': operation, 'input': self.inputs,
                                  'elapsed_seconds': elapsed,
                                  'suspected_cause': 'execution timeout', 'details': details})


_current = ContextVar('graph_budget', default=None)


@contextmanager
def runtime_budget(limits=None, inputs=None):
    existing = _current.get()
    if existing is not None:
        yield existing
        return
    budget = Budget(limits or RuntimeLimits(), inputs)
    token = _current.set(budget)
    try:
        yield budget
    finally:
        _current.reset(token)


def checkpoint(operation, **details):
    budget = _current.get()
    if budget is not None:
        budget.checkpoint(operation, **details)


def current_limits():
    budget = _current.get()
    return budget.limits if budget is not None else RuntimeLimits()


# Interval arithmetic

class VerificationFailure(ValueError):
    """A required nominal enclosure cannot be resolved."""


class ProvedViolation(VerificationFailure):
    """An interval proof of universal violation, distinct from an unresolved enclosure."""


@dataclass(frozen=True)
class Interval:
    lo: Fraction
    hi: Fraction

    def __post_init__(self):
        object.__setattr__(self, 'lo', Fraction(self.lo))
        object.__setattr__(self, 'hi', Fraction(self.hi))
        if self.lo > self.hi:
            raise ValueError('Reversed interval.')
        bits = current_limits().rational_bits
        if any(max(v.numerator.bit_length(), v.denominator.bit_length()) > bits
               for v in (self.lo, self.hi)):
            raise VerificationFailure('Rational size exceeds resource limit.')

    @classmethod
    def point(cls, value):
        return cls(value, value)

    @property
    def width(self):
        return self.hi - self.lo

    @property
    def mid(self):
        return (self.lo + self.hi) / 2

    def contains_zero(self):
        return self.lo <= 0 <= self.hi

    def __add__(self, other):
        return Interval(self.lo + other.lo, self.hi + other.hi)

    def __neg__(self):
        return Interval(-self.hi, -self.lo)

    def __sub__(self, other):
        return self + (-other)

    def __mul__(self, other):
        products = [a * b for a in (self.lo, self.hi) for b in (other.lo, other.hi)]
        return Interval(min(products), max(products))

    def __truediv__(self, other):
        if other.lo == other.hi == 0:
            raise ProvedViolation('Division denominator is identically zero.')
        if other.contains_zero():
            raise VerificationFailure('Division denominator contains zero.')
        return self * Interval(1 / other.hi, 1 / other.lo)

    def power(self, exponent):
        if type(exponent) is not int or abs(exponent) > 1024:
            raise VerificationFailure('Power exceeds nominal resource limit (1024).')
        if exponent < 0:
            return Interval.point(1) / self.power(-exponent)
        if exponent == 0:
            return Interval.point(1)
        values = [self.lo ** exponent, self.hi ** exponent]
        lower = 0 if exponent % 2 == 0 and self.contains_zero() else min(values)
        return Interval(lower, max(values))

    def intersect(self, other):
        lo, hi = max(self.lo, other.lo), min(self.hi, other.hi)
        return None if lo > hi else Interval(lo, hi)

    def bounds(self):
        return self.lo, self.hi


def monotone_function(name, interval):
    """Enclose monotone functions using directed conversion and Decimal neighbors."""
    if name == 'sqrt' and interval.lo == interval.hi == 0:
        return Interval.point(0)
    if name == 'sqrt' and interval.hi < 0:
        raise ProvedViolation('Square-root argument is strictly negative throughout the box.')
    if name in ('log', 'log10') and interval.hi <= 0:
        raise ProvedViolation('Log argument is nonpositive throughout the box.')
    if name == 'sqrt' and interval.lo < 0:
        raise VerificationFailure('Square-root argument may be negative.')
    if name in ('log', 'log10') and interval.lo <= 0:
        raise VerificationFailure('Log argument not strictly positive.')
    if name == 'exp' and interval.hi > 10000:
        raise VerificationFailure('Exponential exceeds nominal resource limit.')
    if name not in ('sqrt', 'log', 'log10', 'exp'):
        raise VerificationFailure(f'Unsupported monotone function: {name}')
    with localcontext() as context:
        context.prec = 70
        context.rounding = ROUND_FLOOR
        lower = Decimal(interval.lo.numerator) / Decimal(interval.lo.denominator)
        context.rounding = ROUND_CEILING
        upper = Decimal(interval.hi.numerator) / Decimal(interval.hi.denominator)
        method = {'sqrt': 'sqrt', 'log': 'ln', 'log10': 'log10', 'exp': 'exp'}[name]
        a, b = getattr(lower, method)(), getattr(upper, method)()
        low = a.next_minus() if a else -Decimal('1e-60')
        high = b.next_plus() if b else Decimal('1e-60')
        if name in ('sqrt', 'exp'):
            low = max(Decimal(0), low)
        return Interval(Fraction(low), Fraction(high))


# Elementary functions

def _atan_small_point(x):
    if abs(x) > Fraction(1, 2):
        raise VerificationFailure('Arctangent series argument too large.')
    terms = 80
    total = sum(((-1)**k * x**(2*k+1) / (2*k+1) for k in range(terms)), Fraction(0))
    error = abs(x)**(2*terms+1) / (2*terms+1)
    return Interval(total-error, total+error)


@lru_cache(maxsize=1)
def pi_interval():
    return (Interval.point(16) * _atan_small_point(Fraction(1, 5))
            - Interval.point(4) * _atan_small_point(Fraction(1, 239)))


def _outward_grid(interval, digits=70):
    scale = 10**digits
    lower, upper = interval.lo * scale, interval.hi * scale
    return Interval(Fraction(lower.numerator // lower.denominator, scale),
                    Fraction(-((-upper.numerator) // upper.denominator), scale))


def _trig_endpoint(name, point):
    terms = 40
    # Outward-rounded Horner evaluation bounds intermediate denominators.
    # Direct powers of high-precision rational arguments otherwise make
    # repeated AD evaluations spend minutes on integer arithmetic.
    squared = Interval.point(point*point)
    total = Interval.point(0)
    for k in reversed(range(terms)):
        exponent = 2*k+1 if name == 'sin' else 2*k
        coefficient = Interval.point(Fraction((-1)**k, factorial(exponent)))
        total = _outward_grid(total*squared + coefficient, digits=80)
    if name == 'sin':
        total = _outward_grid(total*Interval.point(point), digits=80)
    error = abs(point)**80 / factorial(80)
    return Interval(max(Fraction(-1), total.lo-error), min(Fraction(1), total.hi+error))


def trigonometric(name, x):
    if name == 'tan':
        return trigonometric('sin', x) / trigonometric('cos', x)
    pi = pi_interval()
    if x.width >= 2*pi.lo:
        return Interval(-1, 1)
    turns = round(x.mid / (2*pi.mid))
    reduced = _outward_grid(x - Interval.point(2*turns)*pi)
    if max(abs(reduced.lo), abs(reduced.hi)) > 8:
        return Interval(-1, 1)
    left, right = _trig_endpoint(name, reduced.lo), _trig_endpoint(name, reduced.hi)
    lower, upper = min(left.lo, right.lo), max(left.hi, right.hi)
    indices = reduced / pi
    if name == 'sin':
        indices = indices - Interval.point(Fraction(1, 2))
    first = -((-indices.lo.numerator) // indices.lo.denominator)
    last = indices.hi.numerator // indices.hi.denominator
    for index in range(first, last+1):
        if index % 2:
            lower = Fraction(-1)
        else:
            upper = Fraction(1)
    return Interval(lower, upper)


def _atan_positive(x):
    if x > 1:
        return pi_interval() / Interval.point(2) - _atan_positive(1/x)
    if x <= Fraction(1, 2):
        return _atan_small_point(x)
    argument = Interval.point(x) / (Interval.point(1) + monotone_function('sqrt', Interval.point(1+x*x)))
    result = _atan_small_point(argument.mid)
    error = argument.width / 2
    return Interval.point(2) * Interval(result.lo-error, result.hi+error)


def _atan_point(x):
    return -_atan_positive(-x) if x < 0 else _atan_positive(x)


def _asin_point(x):
    if x == 1:
        return pi_interval() / Interval.point(2)
    if x == -1:
        return -(pi_interval() / Interval.point(2))
    ratio = Interval.point(x) / monotone_function('sqrt', Interval.point(1-x*x))
    return Interval(_atan_point(ratio.lo).lo, _atan_point(ratio.hi).hi)


def _elementary(name, x):
    if name in ('sin', 'cos', 'tan'):
        return trigonometric(name, x)
    if name == 'atan':
        return Interval(_atan_point(x.lo).lo, _atan_point(x.hi).hi)
    if name in ('asin', 'acos'):
        if x.lo < -1 or x.hi > 1:
            raise VerificationFailure('Inverse-trigonometric argument outside [-1,1].')
        result = Interval(_asin_point(x.lo).lo, _asin_point(x.hi).hi)
        return pi_interval()/Interval.point(2)-result if name == 'acos' else result
    if name not in ('sinh', 'cosh', 'tanh'):
        raise VerificationFailure(f'Unsupported elementary function: {name}')
    positive, negative = monotone_function('exp', x), monotone_function('exp', -x)
    if name == 'sinh':
        return (positive-negative) / Interval.point(2)
    if name == 'cosh':
        def endpoint(value):
            point = Interval.point(value)
            return (monotone_function('exp', point) + monotone_function('exp', -point)) / Interval.point(2)
        a, b = endpoint(x.lo), endpoint(x.hi)
        return Interval(1 if x.contains_zero() else min(a.lo, b.lo), max(a.hi, b.hi))
    return (positive-negative) / (positive+negative)


def elementary(name, x):
    return _outward_grid(_elementary(name, x), digits=60)


# Interval operations

def truth(value):
    if value.lo == value.hi == 0:
        return False
    if not value.contains_zero():
        return True
    raise VerificationFailure('Truth value cannot be resolved from the nominal enclosure.')


def compare(operation, left, right):
    difference = left-right
    if operation == '<':
        yes, no = difference.hi < 0, difference.lo >= 0
    elif operation == '<=':
        yes, no = difference.hi <= 0, difference.lo > 0
    elif operation == '>':
        yes, no = difference.lo > 0, difference.hi <= 0
    elif operation == '>=':
        yes, no = difference.lo >= 0, difference.hi < 0
    elif operation == '==':
        yes, no = difference.lo == difference.hi == 0, not difference.contains_zero()
    elif operation == '!=':
        no, yes = difference.lo == difference.hi == 0, not difference.contains_zero()
    else:
        raise VerificationFailure(f'Unsupported comparison: {operation}')
    if not (yes or no):
        raise VerificationFailure('Comparison cannot be resolved from the nominal enclosure.')
    return Interval.point(int(yes))


def evaluate_operation(operation, values, nominal_value=None):
    a = values[0]
    if operation == '+':
        return a if len(values) == 1 else a+values[1]
    if operation == '-':
        return -a if len(values) == 1 else a-values[1]
    if operation == '*':
        return a*values[1]
    if operation == '/':
        return a/values[1]
    if operation in ('**', 'pow'):
        exponent = values[1]
        if exponent.lo == exponent.hi and exponent.lo.denominator == 1:
            return a.power(int(exponent.lo))
        if a.lo <= 0:
            raise VerificationFailure('Noninteger/variable powers require a strictly positive base.')
        return monotone_function('exp', exponent*monotone_function('log', a))
    if operation in ('abs', 'fabs', 'relu'):
        if operation == 'relu':
            return Interval(max(0, a.lo), max(0, a.hi))
        return Interval(0 if a.contains_zero() else min(abs(a.lo), abs(a.hi)),
                        max(abs(a.lo), abs(a.hi)))
    if operation in ('min', 'max'):
        for index, value in enumerate(values):
            if all(index == j or (
                    (value.hi < other.lo if j < index else value.hi <= other.lo)
                    if operation == 'min' else
                    (value.lo > other.hi if j < index else value.lo >= other.hi))
                   for j, other in enumerate(values)):
                return value
        raise VerificationFailure('Selector cannot be resolved from nominal enclosures.')
    if operation in ('sqrt', 'log', 'log10', 'exp'):
        result = monotone_function(operation, a)
        return result/monotone_function('log', values[1]) if operation == 'log' and len(values) == 2 else result
    if operation in ('sin', 'cos', 'tan', 'asin', 'acos', 'atan', 'sinh', 'cosh', 'tanh'):
        return elementary(operation, a)
    if operation in ('floor', 'ceil', 'trunc'):
        function = {'floor': math.floor, 'ceil': math.ceil, 'trunc': math.trunc}[operation]
        lower, upper = function(a.lo), function(a.hi)
        if lower != upper:
            raise VerificationFailure('Nominal enclosure crosses an integer boundary.')
        return Interval.point(lower)
    if operation in ('//', '%'):
        quotient = a/values[1]
        lower, upper = math.floor(quotient.lo), math.floor(quotient.hi)
        if lower != upper:
            raise VerificationFailure('Quotient crosses an integer boundary.')
        return Interval.point(lower) if operation == '//' else a-Interval.point(lower)*values[1]
    if operation == 'not':
        return Interval.point(int(not truth(a)))
    if operation in ('and', 'or'):
        for value in values:
            truth(value)
        return values[-1]
    raise VerificationFailure(f'Unsupported nominal operation: {operation}')


# Nominal arithmetic

class NominalValue:
    def __init__(self, value):
        self.interval = value.interval if isinstance(value, NominalValue) else (
            value if isinstance(value, Interval) else Interval.point(value))

    def __bool__(self):
        try:
            return truth(self.interval)
        except ValueError as error:
            raise ValueError(f'Unresolved nominal truth value: {error}') from error

    def __float__(self):
        return float(self.interval.mid)

    def __int__(self):
        if self.interval.width or self.interval.lo.denominator != 1:
            raise ValueError('Unresolved nominal integer value: enclosure is not a single integer.')
        return int(self.interval.lo)

    def _binary(self, other, operation):
        return NominalValue(getattr(self.interval, operation)(NominalValue(other).interval))

    def __add__(self, other): return self._binary(other, '__add__')
    def __sub__(self, other): return self._binary(other, '__sub__')
    def __mul__(self, other): return self._binary(other, '__mul__')
    def __truediv__(self, other): return self._binary(other, '__truediv__')
    def __radd__(self, other): return NominalValue(other) + self
    def __rsub__(self, other): return NominalValue(other) - self
    def __rmul__(self, other): return NominalValue(other) * self
    def __neg__(self): return NominalValue(-self.interval)
    def __pos__(self): return self

    def _compare(self, other, operation):
        try:
            return truth(compare(operation, self.interval, NominalValue(other).interval))
        except ValueError as error:
            raise ValueError(f'Unresolved nominal comparison: {error}') from error

    def __lt__(self, other): return self._compare(other, '<')
    def __le__(self, other): return self._compare(other, '<=')
    def __gt__(self, other): return self._compare(other, '>')
    def __ge__(self, other): return self._compare(other, '>=')
    def __eq__(self, other): return self._compare(other, '==')
    def __ne__(self, other): return self._compare(other, '!=')

    def __abs__(self):
        a = self.interval
        return NominalValue(Interval(0 if a.contains_zero() else min(abs(a.lo), abs(a.hi)),
                                     max(abs(a.lo), abs(a.hi))))

    def __pow__(self, other):
        exponent = NominalValue(other).interval
        if not exponent.width and exponent.lo.denominator == 1:
            power = int(exponent.lo)
            if abs(power)>1024:
                raise ValueError('Power exceeds nominal resource limit (1024).')
            if power < 0:
                return NominalValue(1) / (self ** -power)
            if power == 0:
                return NominalValue(1)
            a = self.interval
            endpoints = [a.lo ** power, a.hi ** power]
            return NominalValue(Interval(0 if power % 2 == 0 and a.contains_zero() else min(endpoints),
                                         max(endpoints)))
        return evaluate_call('pow', [self, NominalValue(other)])

    def __floordiv__(self, other): return evaluate_call('//', [self, NominalValue(other)])
    def __mod__(self, other): return evaluate_call('%', [self, NominalValue(other)])

    def bounds(self):
        return [str(self.interval.lo), str(self.interval.hi)]

    def display(self):
        a = self.interval
        return int(a.lo) if not a.width and a.lo.denominator == 1 else float(self)


def evaluate_call(operation, values):
    if operation == 'pow':
        exponent = NominalValue(values[1]).interval
        if not exponent.width and exponent.lo.denominator == 1:
            return NominalValue(values[0]) ** NominalValue(values[1])
    intervals = [NominalValue(value).interval for value in values]
    return NominalValue(evaluate_operation(operation, intervals, None))


def mathematical_constant(name):
    return NominalValue(monotone_function('exp', Interval.point(1)) if name == 'e' else
                        pi_interval() * Interval.point(2 if name == 'tau' else 1))
