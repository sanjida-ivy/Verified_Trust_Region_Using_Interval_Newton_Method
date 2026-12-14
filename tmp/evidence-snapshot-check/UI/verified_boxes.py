"""Verified interval vectors and a spatial plot with explicit status labels."""
from fractions import Fraction
import math

import streamlit as st

from . import vector_results

VERIFIED_BOX_VIEW_VERSION = 8
SAFETY_LABELS = {'CERTIFIED': 'Verified', 'UNSAFE': 'Unsafe', 'UNKNOWN': 'Unknown'}


def _region_status(item):
    if item['status'] == 'UNSAFE':
        return 'UNSAFE'
    if item['status'] == 'CERTIFIED' and item.get('smoothness') == 'YES' and item.get('nominal_path') == 'YES':
        return 'CERTIFIED'
    return 'UNKNOWN'


def box_plot_spec(checked, domains, axes):
    """Plot exact box bounds as numeric intervals; never sample function values."""
    x = axes[0]
    y = axes[1] if len(axes) > 1 else None
    rows = []
    for i, item in enumerate(checked['boxes'], 1):
        row = dict(box=f'Box {i}', status=SAFETY_LABELS[_region_status(item)],
                   nominal_path=item.get('nominal_path', 'UNKNOWN'),
                   lower=float(Fraction(item['box'][x][0])), upper=float(Fraction(item['box'][x][1])))
        if y:
            row.update(bottom=float(Fraction(item['box'][y][0])), top=float(Fraction(item['box'][y][1])))
        rows.append(row)
    domain = dict(lower=float(Fraction(str(domains[x][0]))), upper=float(Fraction(str(domains[x][1]))))
    if y:
        domain.update(bottom=float(Fraction(str(domains[y][0]))), top=float(Fraction(str(domains[y][1]))))
    if any(not math.isfinite(value) for row in [domain]+rows for value in row.values() if isinstance(value, float)):
        raise ValueError('These bounds exceed the numeric range supported by the graph.')
    exclusions = []
    hidden = [name for name in domains if name not in axes]
    for i, box in enumerate(checked.get('excluded_neighborhoods', []), 1):
        # A projected exclusion is valid for the whole view only when it
        # spans every hidden coordinate. Otherwise valid higher-dimensional
        # boxes could share the same visible coordinates.
        if any(Fraction(box[name][0]) > Fraction(str(domains[name][0])) or
               Fraction(box[name][1]) < Fraction(str(domains[name][1])) for name in hidden):
            continue
        row = dict(box=f'Exclusion {i}', status='Excluded (not verified)',
                   lower=max(domain['lower'], float(Fraction(box[x][0]))),
                   upper=min(domain['upper'], float(Fraction(box[x][1]))))
        if row['lower'] > row['upper']:
            continue
        if y:
            row.update(bottom=max(domain['bottom'], float(Fraction(box[y][0]))),
                       top=min(domain['top'], float(Fraction(box[y][1]))))
            if row['bottom'] > row['top']:
                continue
        exclusions.append(row)
    color = dict(field='status', type='nominal', title='Verification',
                 scale=dict(domain=['Verified', 'Unsafe', 'Unknown'] + (['Excluded (not verified)'] if exclusions else []),
                            range=['#16803c', '#dc2626', '#d97706'] + (['#475569'] if exclusions else [])))
    x_encoding = dict(field='lower', type='quantitative', title=x,
                      scale=dict(domain=[domain['lower'], domain['upper']], zero=False))
    encoding = dict(x=x_encoding, x2=dict(field='upper'), color=color,
                    tooltip=[dict(field='box', type='nominal'), dict(field='status', type='nominal'),
                             dict(field='nominal_path', type='nominal', title='Nominal path'),
                             dict(field='lower', type='quantitative', title=x+' lower'),
                             dict(field='upper', type='quantitative', title=x+' upper')])
    if y:
        y_encoding = dict(field='bottom', type='quantitative', title=y,
                          scale=dict(domain=[domain['bottom'], domain['top']], zero=False))
        encoding.update(y=y_encoding, y2=dict(field='top'))
        encoding['tooltip'].extend([dict(field='bottom', type='quantitative', title=y+' lower'),
                                    dict(field='top', type='quantitative', title=y+' upper')])
        layers = [dict(data=dict(values=[domain]), mark=dict(type='rect', fillOpacity=0, stroke='#94a3b8'),
                       encoding=dict(x=x_encoding, x2=dict(field='upper'), y=y_encoding, y2=dict(field='top'))),
                  dict(data=dict(values=rows), mark=dict(type='rect', opacity=0.35, strokeWidth=2), encoding=encoding)]
        if exclusions:
            layers.append(dict(data=dict(values=exclusions), mark=dict(type='rect', opacity=0.25),
                               encoding=encoding))
        for axis, lower, upper, other_lower, other_upper in [
                ('y', 'bottom', 'top', 'lower', 'upper'), ('x', 'lower', 'upper', 'bottom', 'top')]:
            bands = []
            for row in exclusions:
                if row[other_lower] != domain[other_lower] or row[other_upper] != domain[other_upper]:
                    continue
                if row[lower] == domain[lower] and row[upper] == domain[upper]:
                    continue
                center = (row[lower]+row[upper])/2
                name = y if axis == 'y' else x
                bands.append(dict(row, center=center,
                                  label=f'{name} = {center:g}: excluded, not verified'))
            if not bands:
                continue
            band_encoding = dict(encoding)
            if axis == 'y':
                band_encoding['y'] = dict(field='center', type='quantitative', title=y)
                band_encoding.pop('y2', None)
            else:
                band_encoding['x'] = dict(field='center', type='quantitative', title=x)
                band_encoding.pop('x2', None)
            # A dashed center marker makes a subpixel epsilon gap visible
            # without enlarging its numerical bounds or painting it green.
            layers.append(dict(data=dict(values=bands), mark=dict(type='rule', strokeDash=[6, 4], strokeWidth=2),
                               encoding=band_encoding))
            label_encoding = dict(band_encoding, text=dict(field='label', type='nominal'))
            label_encoding.pop('x2', None)
            label_encoding.pop('y2', None)
            layers.append(dict(data=dict(values=bands), mark=dict(type='text', align='left', dx=5, dy=-9),
                               encoding=label_encoding))
    else:
        encoding['y'] = dict(field='box', type='nominal', title='Interval box')
        layers = [dict(data=dict(values=rows), mark=dict(type='rule', strokeWidth=12), encoding=encoding)]
        if exclusions:
            layers.append(dict(data=dict(values=exclusions), mark=dict(type='rule', strokeWidth=12), encoding=encoding))
            ticks = [dict(row, center=(row['lower']+row['upper'])/2) for row in exclusions]
            tick_encoding = dict(encoding, x=dict(field='center', type='quantitative', title=x))
            tick_encoding.pop('x2', None)
            layers.append(dict(data=dict(values=ticks), mark=dict(type='tick', thickness=3, size=28), encoding=tick_encoding))
    return {'$schema': 'https://vega.github.io/schema/vega-lite/v5.json',
            'height': 380, 'layer': layers}


def render_verified_boxes(checked, domains):
    names = list(domains)
    verified = [item for item in checked['boxes'] if _region_status(item) == 'CERTIFIED']
    st.subheader('Verified interval boxes')
    st.caption('Verified region means defined outputs, C1 smoothness and nominal-path agreement are all proved throughout the box. Each guarantee is reported separately.')
    for vector in vector_results.interval_vector_latex(verified, names):
        st.latex(vector)
    if not verified:
        st.info('No interval box was verified.')
    unknown = sum(_region_status(item) == 'UNKNOWN' for item in checked['boxes'])
    if unknown:
        st.caption(f'{unknown} candidate box(es) remain unknown.')
    if checked['boxes']:
        rows = [{**{name: vector_results._interval(item['box'][name]) for name in names},
                 'Safety': SAFETY_LABELS.get(item['status'], 'Unknown'),
                 'C1 smoothness': item.get('smoothness', 'UNKNOWN'),
                 'Verified region': _region_status(item),
                 'Nominal path': item.get('nominal_path', 'UNKNOWN').title(),
                 'Contains nominal?': ('Yes' if item.get('contains_nominal') else 'No')
                                      if 'contains_nominal' in item else 'Unknown',
                 'Reason': item.get('reason', ''),
                 'Smoothness reason': item.get('smoothness_reason', ''),
                 'Path reason': item.get('nominal_path_reason', '')} for item in checked['boxes']]
        st.dataframe(rows, hide_index=True, width='stretch',
                     alt='Definedness, C1 smoothness and nominal-path agreement for each complete candidate box')
    st.subheader('Interval box graph')
    if checked.get('excluded_neighborhoods'):
        st.caption('Dashed gray markers show excluded ε regions; these regions are not verified. '
                   'Their numerical widths are unchanged, even when too narrow to see at this scale.')
    axes = names[:2]
    if len(names) > 2:
        x = st.selectbox('Horizontal input', names, key='verified_box_plot_x')
        y = st.selectbox('Vertical input', [name for name in names if name != x], key='verified_box_plot_y')
        axes = [x, y]
        st.caption(f'Projection onto {x}, {y}. Verification covers all {len(names)} inputs together.')
    if not axes:
        st.info('No input axes are available.')
        return
    try:
        spec = box_plot_spec(checked, domains, axes)
        st.vega_lite_chart(spec=spec, width='stretch',
                          alt='Joint interval boxes: green verified, red unsafe, orange unknown; gray marks excluded regions that are not verified')
    except (ValueError, OverflowError) as error:
        st.info(str(error))
