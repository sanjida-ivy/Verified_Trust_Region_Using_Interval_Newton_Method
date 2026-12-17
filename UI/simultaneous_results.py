"""Show simultaneous certificates separately from unresolved possible roots."""
import streamlit as st
import sympy as sp
from fractions import Fraction
from decimal import Decimal, localcontext, ROUND_FLOOR, ROUND_CEILING

ALGORITHM42_RESULT_VERSION = 7


def readable_bound(value, upper=False, places=6):
    value = Fraction(str(value))
    scale = 10**places
    scaled = value*scale
    integer = -((-scaled.numerator)//scaled.denominator) if upper else scaled.numerator//scaled.denominator
    sign = '-' if integer < 0 else ''
    whole, fraction = divmod(abs(integer), scale)
    return f'{sign}{whole}.{fraction:0{places}d}'


def render_simultaneous_results(result, key='simultaneous'):
    """Display one bracketed interval per coordinate and root enclosure."""
    names = result.get('variables', [])
    records = sorted(result.get('R', result.get('certified_boxes', [])),
        key=lambda record: tuple(Fraction(str(record['box'][name][0])) for name in names))
    places = int(st.session_state.get('root_display_decimals', 6))
    rows = []
    for index, record in enumerate(records, 1):
        row = {'Root': index}
        for name in names:
            lower, upper = record['box'][name]
            row[name] = f'[{readable_bound(lower, places=places)}, {readable_bound(upper, upper=True, places=places)}]'
        rows.append(row)
    import pandas as pd
    st.dataframe(pd.DataFrame(rows, columns=['Root']+names), hide_index=True, width='stretch')
