"""Format certified boxes as readable decimal interval equations."""
from decimal import Decimal, localcontext, ROUND_CEILING, ROUND_FLOOR
from fractions import Fraction


def _decimal(value, precision, rounding):
    value = Fraction(value)
    with localcontext() as context:
        context.prec = precision
        context.rounding = rounding
        return Decimal(value.numerator) / Decimal(value.denominator)


def _text(value):
    text = format(value, 'f')
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def format_region(region, endpoint_open=None):
    """Return LaTeX and a rounding flag; decimal boxes never exceed certificates.

    Lower bounds round upward and upper bounds downward. For very narrow
    boxes increase precision; exact fractions are the final fallback.
    """
    terms = []
    rounded = False
    for name, bounds in region.items():
        lo, hi = map(Fraction, bounds)
        for precision in (12, 24, 48, 96):
            lower = _decimal(lo, precision, ROUND_CEILING)
            upper = _decimal(hi, precision, ROUND_FLOOR)
            if lower <= upper:
                lower_text, upper_text = _text(lower), _text(upper)
                rounded |= Fraction(lower) != lo or Fraction(upper) != hi
                break
        else:
            lower_text = rf'\frac{{{lo.numerator}}}{{{lo.denominator}}}'
            upper_text = rf'\frac{{{hi.numerator}}}{{{hi.denominator}}}'
        variable = name if len(name) == 1 and name.isalpha() else (
            r'\mathrm{' + name.replace('_', r'\_') + '}')
        open_lo, open_hi = (endpoint_open or {}).get(name, (False, False))
        left, right = ('(' if open_lo else '['), (')' if open_hi else ']')
        terms.append(rf'{variable}\in{left}{lower_text},{upper_text}{right}')
    return r',\qquad '.join(terms) if terms else r'X=\{\varnothing\}', rounded
