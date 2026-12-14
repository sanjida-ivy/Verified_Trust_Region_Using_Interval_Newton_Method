"""Interactive final-output curves through the nominal input vector."""
from bisect import bisect_right
from fractions import Fraction
import math

import altair as alt
import streamlit as st
import sympy as sp
from UI.final_region import final_region_intervals
from CriticalOperationDetection.symbolic_expression import _expression

from ExecutionTracing.nominal_executor import execute_with_nominal_inputs
from ExecutionTracing.runtime import runtime_budget, RuntimeLimits, BudgetExceeded

NEWTON_ROOT_PLOTS = True
SELECTABLE_ROOT_CURVES = True
COMBINED_DIFFERENTIABLE_PLOT = True
INPUT_INTERVAL_SEGMENTS = True
FINAL_SIMULATION_CURVES = True
GREEN_DIFFERENTIABLE_CURVES = True
VISIBLE_CRITICAL_POINTS = True


@st.cache_data(show_spinner=False, max_entries=12)
def sample_combined_root_curves(definitions):
    """Sample validated symbolic boundary functions for illustration only."""
    rows = []
    for curve_id, definition in enumerate(definitions):
        name = definition['input']
        symbols = {key: sp.Symbol(key, real=True) for key in [name, *definition['fixed_inputs']]}
        expression = _expression(definition['function'], symbols).subs(
            {symbols[key]: sp.Rational(value) for key, value in definition['fixed_inputs'].items()})
        lo, hi = map(lambda value: float(Fraction(value)), definition['bounds'])
        segment = 0
        for i in range(301):
            value = lo+(hi-lo)*i/300
            try:
                output = float(expression.subs(symbols[name], sp.Float(value)).evalf())
                if not math.isfinite(output):
                    raise ValueError('Non-finite plot sample')
            except (ValueError, ArithmeticError, TypeError):
                segment += 1
                continue
            rows.append({'Input': name, 'value': value, 'output': output,
                         'Boundary': definition['function'] + ' = 0', 'Curve': f'{curve_id}:{segment}'})
    return rows


def make_combined_root_chart(result, safe=None, nominal_graph=None, nominal=None, domains=None):
    definitions, roots, seen_curves, seen_roots = [], [], set(), set()
    for search in result.get('boundary_searches', []):
        for source in search['source_boundary_equations']:
            function = source.rsplit(' = 0', 1)[0]
            curve_key = (search['input'], function, tuple(search['domain_exact_bounds']))
            if curve_key not in seen_curves:
                seen_curves.add(curve_key)
                definitions.append({'input': search['input'], 'function': function,
                                    'bounds': search['domain_exact_bounds'], 'fixed_inputs': search['fixed_inputs']})
            for root in search['roots']:
                key = (search['input'], source, tuple(root['exact_bounds']))
                if key in seen_roots:
                    continue
                seen_roots.add(key)
                lo, hi = map(Fraction, root['exact_bounds'])
                left, right = float(lo), float(hi)
                if Fraction(left) > lo:
                    left = math.nextafter(left, -math.inf)
                if Fraction(right) < hi:
                    right = math.nextafter(right, math.inf)
                roots.append({'Input': search['input'], 'Boundary': source,
                              'value': float((lo+hi)/2), 'output': 0,
                              'lower': left, 'upper': right,
                              'Enclosure': root['interval']})
    if nominal_graph is None:
        rows = sample_combined_root_curves(definitions)
    else:
        rows = []
        nominal = nominal or nominal_graph['nominal_inputs']
        domains = domains or {search['input']: search['domain_exact_bounds'] for search in result.get('boundary_searches', [])}
        output_index = len(nominal_graph['outputs'])-1
        for name in result.get('analyzed_inputs', domains):
            excluded = [root for root in roots if root['Input'] == name]
            boundaries = sorted({edge for root in excluded for edge in (root['lower'], root['upper'])})
            retained = safe['verified_intervals'].get(name, {}).get('intervals', ()) if safe else ()
            samples, _, _ = sample_output(nominal_graph['source'], nominal_graph['entry_point'], nominal,
                                           name, domains[name], boundaries, output_index, retained_intervals=retained)
            for row in samples:
                if any(root['lower'] <= row['value'] <= root['upper'] for root in excluded):
                    continue
                rows.append({**row, 'Input': name, 'Curve': f"{name}:{row['segment']}",
                             'Boundary': 'Simulation final output'})
    inputs = result.get('analyzed_inputs', list(dict.fromkeys(row['Input'] for row in rows)))
    x = alt.X('value:Q', title='Input value (' + ', '.join(inputs) + ')', scale=alt.Scale(zero=False))
    y = alt.Y('output:Q', title='f(x)', scale=alt.Scale(zero=False))
    color = alt.Color('Input:N', scale=alt.Scale(domain=inputs), legend=alt.Legend(title='Input'))
    selection = alt.selection_point(fields=['Input'], bind='legend', name='visible_inputs')
    tooltip = [alt.Tooltip('Input:N'), alt.Tooltip('Boundary:N'),
               alt.Tooltip('value:Q', title='Input value', format='.12g'),
               alt.Tooltip('output:Q', title='f(x)', format='.12g')]
    curves = (alt.Chart(alt.Data(values=rows)).mark_line(clip=True, strokeWidth=2)
              .encode(x=x, y=y, color=color, detail='Curve:N', order='value:Q',
                      strokeDash=alt.StrokeDash('Boundary:N', legend=None), tooltip=tooltip)
              .add_params(selection).transform_filter(selection))
    root_tooltip = [*tooltip, alt.Tooltip('Enclosure:N', title='Verified root enclosure')]
    markers = (alt.Chart(alt.Data(values=roots)).mark_point(color='#dc2626', filled=True, size=75, shape='diamond', clip=True)
               .encode(x=x, y=alt.value(410), tooltip=[alt.Tooltip('Input:N'), alt.Tooltip('Boundary:N'),
                       alt.Tooltip('Enclosure:N', title='Excluded input root interval')]).transform_filter(selection))
    intervals = (alt.Chart(alt.Data(values=roots)).mark_rect(color='#dc2626', opacity=.18, clip=True)
                 .encode(x=alt.X('lower:Q', title='Input value (' + ', '.join(inputs) + ')'), x2='upper:Q', tooltip=root_tooltip)
                 .transform_filter(selection))
    edges = (alt.Chart(alt.Data(values=[{**root, 'value': endpoint} for root in roots
                                      for endpoint in (root['lower'], root['upper'])]))
             .mark_rule(color='#dc2626', strokeWidth=1, clip=True)
             .encode(x=x, tooltip=root_tooltip).transform_filter(selection))
    zero = alt.Chart(alt.Data(values=[{'zero': 0}])).mark_rule(color='#94a3b8', strokeDash=[4, 4]).encode(y='zero:Q')
    layers = [zero, curves, intervals, edges, markers]
    if safe is not None:
        regions = [{'Input': name, 'lower': item['lower'], 'upper': item['upper'],
                    'Interval': item['interval'], 'output': 0}
                   for name, group in safe['verified_intervals'].items() for item in group['intervals']]
        verified_rows = []
        for index, region in enumerate(regions):
            verified_rows.extend({**row, 'Curve': f"{index}:{row['Curve']}", 'Interval': region['Interval']}
                                 for row in rows if row['Input'] == region['Input']
                                 and region['lower'] <= row['value'] <= region['upper'])
        verified_curve = (alt.Chart(alt.Data(values=verified_rows))
                          .mark_line(color='#16a34a', strokeWidth=3, clip=True)
                          .encode(x=x, y=y, detail='Curve:N', order='value:Q',
                                  tooltip=[*tooltip, alt.Tooltip('Interval:N', title='Interval from root exclusions')])
                          .transform_filter(selection))
        layers.append(verified_curve)
        green = (alt.Chart(alt.Data(values=regions)).mark_rule(color='#16a34a', strokeWidth=6, clip=True)
                 .encode(x=alt.X('lower:Q', title='Input value (' + ', '.join(inputs) + ')'), x2='upper:Q',
                         y=alt.value(410),
                         tooltip=[alt.Tooltip('Input:N'), alt.Tooltip('Interval:N', title='Interval from root exclusions')])
                 .transform_filter(selection))
        endpoints = (alt.Chart(alt.Data(values=[{**item, 'value': endpoint} for item in regions
                                               for endpoint in (item['lower'], item['upper'])]))
                     .mark_point(color='#15803d', shape='square', filled=True, size=70, clip=True)
                     .encode(x=x, y=alt.value(410), tooltip=[alt.Tooltip('Input:N'),
                         alt.Tooltip('value:Q', title='Closed input endpoint', format='.17g'),
                         alt.Tooltip('Interval:N', title='Interval from root exclusions')])
                     .transform_filter(selection))
        layers.extend([green, endpoints])
        boundary_tooltip = [alt.Tooltip('Input:N'), alt.Tooltip('Boundary:N', title='Critical boundary'),
                            alt.Tooltip('value:Q', title='Boundary location (enclosure midpoint)', format='.12g'),
                            alt.Tooltip('Enclosure:N', title='Verified root enclosure')]
        critical_rules = (alt.Chart(alt.Data(values=roots))
                          .mark_rule(color='#dc2626', strokeWidth=2, strokeDash=[6, 4], clip=True)
                          .encode(x=x, tooltip=boundary_tooltip).transform_filter(selection))
        critical_points = (alt.Chart(alt.Data(values=roots))
                           .mark_point(color='#dc2626', shape='diamond', filled=True, size=130, clip=True)
                           .encode(x=x, y=alt.value(12), tooltip=boundary_tooltip).transform_filter(selection))
        layers.extend([critical_rules, critical_points])
    return alt.layer(*layers).properties(height=420).interactive()


def make_nominal_interval_chart(safe, nominal_graph, nominal, input_name=None,
                                domains=None, root_result=None):
    """Grey context, green nominal interval, and labelled point and bracket."""
    regions = final_region_intervals(safe)
    if input_name is not None:
        regions = {input_name: regions[input_name]}
    rows, spans, markers, context, boundaries, critical_points = [], [], [], [], [], []
    output_index = len(nominal_graph['outputs']) - 1
    nodes = {node['id']: node for node in nominal_graph['nodes']}
    for name, group in regions.items():
        if not group['intervals']:
            continue
        root_records = [root for search in (root_result or {}).get('boundary_searches', [])
                        if search['input'] == name for root in search['roots']]
        if not root_records:
            root_records = safe.get('excluded_boundaries', {}).get(name, [])
        edges = []
        for root in root_records:
            if not root.get('exact_bounds'):
                continue
            lo, hi = map(lambda value: float(Fraction(value)), root['exact_bounds'])
            margin = float(safe.get('root_exclusion_epsilon', 0))
            boundaries.append({'Input': name, 'lower': lo-margin, 'upper': hi+margin,
                               'root_lower': lo, 'root_upper': hi})
            edges.extend((lo, hi))
            # An exact root can be marked on the curve only if f is defined there.
            if lo == hi:
                try:
                    with runtime_budget(RuntimeLimits(seconds=2), nominal):
                        local = execute_with_nominal_inputs(nominal_graph['source'],
                            dict(nominal, **{name: lo}), nominal_graph['entry_point'])
                        lookup = {node['id']: node for node in local['nodes']}
                        value = float(lookup[local['outputs'][output_index]]['value'])
                        if math.isfinite(value):
                            critical_points.append({'Input': name, 'value': lo, 'output': value})
                except (ValueError, ArithmeticError, TypeError, IndexError, RecursionError):
                    pass
        if domains and name in domains:
            samples, _, _ = sample_output(nominal_graph['source'], nominal_graph['entry_point'],
                nominal, name, domains[name], sorted(set(edges)), output_index,
                retained_intervals=group['intervals'])
            context.extend({**row, 'Input': name, 'Curve': f"{name}:context:{row['segment']}"}
                           for row in samples)
        for index, item in enumerate(group['intervals']):
            samples, _, _ = sample_output(
                nominal_graph['source'], nominal_graph['entry_point'], nominal,
                name, (item['lower'], item['upper']), (), output_index,
                retained_intervals=[item])
            rows.extend({**row, 'Input': name, 'Interval': item['interval'],
                         'Curve': f"{name}:{index}:{row['segment']}"}
                        for row in samples if item['lower'] <= row['value'] <= item['upper'])
            spans.append({'Input': name, 'lower': item['lower'], 'upper': item['upper'],
                          'Interval': item['interval'], 'value': (item['lower']+item['upper'])/2,
                          'label': f"I = [{item['lower']:.6g}, {item['upper']:.6g}]"})
        if group['intervals']:
            markers.append({'Input': name, 'value': float(nominal[name]),
                            'output': float(nodes[nominal_graph['outputs'][output_index]]['value']),
                            'label': f"m = {float(nominal[name]):.6g}"})
    if not rows:
        return None
    inputs = list(dict.fromkeys(span['Input'] for span in spans))
    x = alt.X('value:Q', title='Input value (' + ', '.join(inputs) + ')',
              scale=alt.Scale(zero=False))
    # Include endpoint-refined verified samples, not just the coarser context.
    # Invisible padding participates in legend filtering so each selected input
    # gets its own output range and readable annotation space.
    padding = []
    ranges = {}
    for name in inputs:
        outputs = [row['output'] for row in context+rows+markers+critical_points if row['Input'] == name]
        low, high = min(outputs), max(outputs)
        spread = max(high-low, abs(high)*0.05, 1e-6)
        ranges[name] = (low, spread)
        padding.extend({'Input': name, 'value': float(nominal[name]), 'output': output}
                       for output in (low-0.32*spread, high+0.08*spread))
    for span in spans:
        low, spread = ranges[span['Input']]
        span['output'] = low-0.13*spread
    # Text pixel offsets do not expand Vega's automatic data domain. Reserve
    # space below the bracket for its label and above the nominal-point label.
    y = alt.Y('output:Q', title='f(x)',
              scale=alt.Scale(zero=False, nice=False))
    tooltip = [alt.Tooltip('Input:N'), alt.Tooltip('Interval:N'),
               alt.Tooltip('value:Q', title='Input value', format='.12g'),
               alt.Tooltip('output:Q', title='f(x)', format='.12g')]
    curve = (alt.Chart(alt.Data(values=rows)).mark_line(color='#16a34a', strokeWidth=3, clip=True)
             .encode(x=x, y=y, detail='Curve:N', order='value:Q', tooltip=tooltip))
    background = (alt.Chart(alt.Data(values=context)).mark_line(color='#a3a3a3', strokeWidth=2, clip=True)
                  .encode(x=x, y=y, detail='Curve:N', order='value:Q',
                          tooltip=[alt.Tooltip('value:Q'), alt.Tooltip('output:Q')]))
    boundary_band = (alt.Chart(alt.Data(values=boundaries)).mark_rect(color='#dc2626', opacity=0.08)
                     .encode(x=alt.X('lower:Q'), x2='upper:Q'))
    red_points = (alt.Chart(alt.Data(values=critical_points))
                  .mark_point(color='#dc2626', filled=True, size=85).encode(x=x, y=y))
    nominal_points = (alt.Chart(alt.Data(values=markers))
                      .mark_point(color='#2563eb', filled=True, size=110)
                      .encode(x=x, y=y, tooltip=[alt.Tooltip('Input:N'),
                              alt.Tooltip('value:Q', title='Nominal input', format='.12g'),
                              alt.Tooltip('output:Q', title='Nominal output', format='.12g')]))
    nominal_labels = (alt.Chart(alt.Data(values=markers))
                      .mark_text(color='#1d4ed8', fontSize=15, fontStyle='italic',
                                 align='right', dx=-9, dy=-15)
                      .encode(x=x, y=y, text='label:N'))
    interval_bar = (alt.Chart(alt.Data(values=spans)).mark_rule(color='#15803d', strokeWidth=4)
                    .encode(x=alt.X('lower:Q', title='Input value (' + ', '.join(inputs) + ')'), x2='upper:Q', y=y,
                            tooltip=[alt.Tooltip('Input:N'), alt.Tooltip('Interval:N')]))
    endpoints = (alt.Chart(alt.Data(values=[{**span, 'value': endpoint} for span in spans
                                           for endpoint in (span['lower'], span['upper'])]))
                 .mark_tick(color='#15803d', orient='vertical', thickness=2, size=14)
                 .encode(x=x, y=y, tooltip=[alt.Tooltip('Input:N'),
                         alt.Tooltip('value:Q', title='Closed endpoint', format='.17g'),
                         alt.Tooltip('Interval:N')]))
    interval_labels = (alt.Chart(alt.Data(values=spans))
                       .mark_text(color='#15803d', fontSize=14, dy=20, clip=False)
                       .encode(x=x, y=y, text='label:N'))
    # Match the preceding graph's clickable Input legend, independently scoped.
    selection = alt.selection_point(fields=['Input'], bind='legend', name='nominal_visible_inputs')
    legend = (alt.Chart(alt.Data(values=markers+padding)).mark_point(opacity=0)
              .encode(x=x, y=y,
                      color=alt.Color('Input:N', scale=alt.Scale(domain=inputs),
                                      legend=alt.Legend(title='Input', symbolOpacity=1)))
              .add_params(selection))
    layers = [boundary_band, background, curve, red_points, nominal_points,
              nominal_labels, interval_bar, endpoints, interval_labels, legend]
    return alt.layer(*(layer.transform_filter(selection) for layer in layers)).properties(height=420).interactive()


def render_combined_root_plot(result, safe=None, nominal_graph=None, nominal=None, domains=None):
    if safe is None or nominal_graph is None:
        st.altair_chart(make_combined_root_chart(result, safe, nominal_graph, nominal, domains), width='stretch', key='all_input_roots',
                        alt='Simulation final output against each input, with excluded root intervals and verified input intervals')
    if safe is not None and nominal_graph is not None:
        nominal = nominal or nominal_graph['nominal_inputs']
        st.subheader('Verified intervals containing nominal inputs')
        chart = make_nominal_interval_chart(safe, nominal_graph, nominal,
                                            domains=domains, root_result=result)
        if chart is None:
            st.info('No verified interval containing a nominal input is available to plot.')
        else:
            st.altair_chart(chart, width='stretch', key='nominal_input_intervals',
                            alt='Verified nominal intervals with labelled nominal points and a clickable Input legend')
            st.caption('Click an input in the legend to select it; Shift-click to select several. Green: verified nominal interval. Grey: surrounding output. Blue: nominal point.')


def newton_plot_data(result, domains):
    """Plot proved enclosures without replacing them with midpoint roots."""
    analyzed = result['newton_results'].get('analyzed_inputs', domains)
    details = {name: {'points': [], 'enclosures': [], 'unresolved': False}
               for name in domains if name in analyzed}
    newton = result['newton_results']
    if 'boundary_searches' in newton:
        checks = [root for search in newton['boundary_searches'] for root in search['roots']]
        for search in newton['boundary_searches']:
            group = details[search['input']]
            group['unresolved'] |= not search['search_complete']
            group.setdefault('unresolved_intervals', []).extend(search['unresolved_intervals'])
    else:
        checks = newton['newton_checks']
    for check in checks:
        group = details[check['input']]
        if check['root_verified']:
            lo, hi = map(Fraction, check['exact_bounds'])
            left, right = float(lo), float(hi)
            if Fraction(left) > lo:
                left = math.nextafter(left, -math.inf)
            if Fraction(right) < hi:
                right = math.nextafter(right, math.inf)
            group['enclosures'].append({'lower': left, 'upper': right,
                                        'interval': check['interval'],
                                        'function': '; '.join(check.get('source_boundary_equations', [check['function'] + ' = 0']))})
            if lo == hi:
                group['points'].append(left)
        elif check['status'] != 'NO_ROOT':
            group['unresolved'] = True
    return details


@st.cache_data(show_spinner=False)
def sample_output(source, entry_point, nominal, name, bounds, boundaries, output_index=0,
                  retained_intervals=()):
    """Sample interval endpoints and refine near them without joining across gaps."""
    lower, upper = (float(Fraction(value)) for value in bounds)
    samples = {lower + (upper-lower)*i/200 for i in range(201)}
    priority = {lower, upper}
    if lower <= nominal[name] <= upper:
        priority.add(float(nominal[name]))
    for item in retained_intervals:
        left, right = item['lower'], item['upper']
        priority.update((left, right))
        for power in range(1, 8):
            offset = (right-left)*10**(-power)
            samples.update((left+offset, right-offset))
    samples.update(priority)
    boundaries = sorted(boundaries)
    values, gaps, incomplete = {}, 0, False
    with runtime_budget(RuntimeLimits(seconds=8), nominal):
        for value in sorted(priority) + sorted(samples-priority):
            if value in boundaries:
                values[value] = None
                continue
            try:
                graph = execute_with_nominal_inputs(source, dict(nominal, **{name: value}), entry_point)
                nodes = {node['id']: node for node in graph['nodes']}
                output = float(nodes[graph['outputs'][output_index]]['value'])
                if not math.isfinite(output):
                    raise ValueError('Non-finite output')
                values[value] = output
            except BudgetExceeded:
                incomplete = True
                break
            except (ValueError, ArithmeticError, TypeError, IndexError, RecursionError):
                values[value] = None
                gaps += 1
    rows, segment = [], 0
    for value, output in sorted(values.items()):
        if output is None:
            segment += 1
        else:
            rows.append({'value': value, 'output': output,
                         'segment': f'{segment}:{bisect_right(boundaries, value)}'})
    return rows, gaps, incomplete


def make_boundary_chart(name, nominal, bounds, points, curve=(), nominal_output=None,
                        interval=None, root_enclosures=(), unresolved_enclosures=()):
    lower, upper = (float(Fraction(value)) for value in bounds)
    x = alt.X('value:Q', title=name,
              scale=alt.Scale(domain=[lower, upper], zero=False))
    y = alt.Y('output:Q', title='Final output y',
              scale=alt.Scale(zero=False, type='linear'))
    line = (alt.Chart(alt.Data(values=list(curve))).mark_line(color='#475569', clip=True)
            .encode(x=x, y=y, detail='segment:N', order='value:Q',
                    tooltip=[alt.Tooltip('value:Q', title=name, format='.12g'),
                             alt.Tooltip('output:Q', title='y', format='.12g')]))
    boundaries = (alt.Chart(alt.Data(values=[{'value': point} for point in points]))
                  .mark_rule(color='#dc2626', strokeWidth=2.5, strokeDash=[7, 4], clip=True)
                  .encode(x=x, tooltip=[alt.Tooltip('value:Q', title='Non-differentiable point', format='.12g')]))
    nominal_data = [] if nominal_output is None else [
        {'value': float(nominal), 'output': float(nominal_output)}]
    marker = (alt.Chart(alt.Data(values=nominal_data))
              .mark_point(color='#2563eb', filled=True, size=100, clip=True)
              .encode(x=x, y=y,
                      tooltip=[alt.Tooltip('value:Q', title=name, format='.12g'),
                               alt.Tooltip('output:Q', title='Nominal y', format='.12g')]))
    layers = [line, boundaries, marker]
    if unresolved_enclosures:
        unknown = (alt.Chart(alt.Data(values=list(unresolved_enclosures)))
                   .mark_rect(color='#f59e0b', opacity=.22, clip=True)
                   .encode(x=alt.X('lower:Q', scale=alt.Scale(domain=[lower, upper], zero=False)),
                           x2='upper:Q', tooltip=[alt.Tooltip('interval:N', title='Unresolved interval'),
                                                  alt.Tooltip('reason:N', title='Reason')]))
        layers.insert(0, unknown)
    if root_enclosures:
        bands = (alt.Chart(alt.Data(values=list(root_enclosures)))
                 .mark_rect(color='#dc2626', opacity=.18, clip=True)
                 .encode(x=alt.X('lower:Q', scale=alt.Scale(domain=[lower, upper], zero=False)),
                         x2='upper:Q',
                         tooltip=[alt.Tooltip('function:N', title='Boundary equation'),
                                  alt.Tooltip('interval:N', title='Verified root enclosure')]))
        edges = (alt.Chart(alt.Data(values=[{'value': endpoint, 'interval': item['interval']}
                  for item in root_enclosures for endpoint in (item['lower'], item['upper'])]))
                 .mark_rule(color='#dc2626', strokeDash=[7, 4], clip=True)
                 .encode(x=x, tooltip=[alt.Tooltip('interval:N', title='Verified root enclosure')]))
        layers = [bands, *layers, edges]
    if interval and interval['intervals']:
        highlighted = []
        for index, item in enumerate(interval['intervals']):
            for row in curve:
                if item['lower'] <= row['value'] <= item['upper']:
                    highlighted.append({**row, 'interval': item['interval'],
                                        'segment': f"{index}:{row['segment']}"})
        highlight = (alt.Chart(alt.Data(values=highlighted))
                     .mark_line(color='#16a34a', strokeWidth=3, clip=True,
                                point=alt.OverlayMarkDef(size=12, color='#16a34a', filled=True))
                     .encode(x=x, y=y, detail='segment:N', order='value:Q',
                             tooltip=[alt.Tooltip('value:Q', title=name, format='.12g'),
                                      alt.Tooltip('output:Q', title='y', format='.12g'),
                                      alt.Tooltip('interval:N', title='Verified safe interval')]))
        layers.insert(1, highlight)
        endpoints = {value for item in interval['intervals'] for value in (item['lower'], item['upper'])}
        endpoint_rows = [row for row in highlighted if row['value'] in endpoints]
        endpoint_marks = (alt.Chart(alt.Data(values=endpoint_rows))
                          .mark_point(shape='square', color='#15803d', filled=True,
                                      size=100, stroke='white', strokeWidth=1, clip=True)
                          .encode(x=x, y=y,
                                  tooltip=[alt.Tooltip('value:Q', title='Closed interval endpoint', format='.17g'),
                                           alt.Tooltip('output:Q', title='y', format='.12g'),
                                           alt.Tooltip('interval:N', title='Interval')]))
        layers.append(endpoint_marks)
    if points:
        boundary_data = alt.Data(values=[{'value': point, 'label': f'{point:.12g}'} for point in points])
        ticks = (alt.Chart(boundary_data)
                 .mark_point(shape='diamond', color='#dc2626', filled=True,
                             size=150, stroke='white', strokeWidth=1, clip=True)
                 .encode(x=x, y=alt.value(332),
                         tooltip=[alt.Tooltip('value:Q', title='Non-differentiable point', format='.12g')]))
        layers.append(ticks)
        if len(points) <= 12:
            labels = (alt.Chart(boundary_data)
                      .mark_text(color='#dc2626', fontSize=12, fontWeight='bold',
                                 angle=270, align='right', dx=-5, clip=True)
                      .encode(x=x, y=alt.value(10), text='label:N'))
            layers.append(labels)
    return alt.layer(*layers).properties(height=350).interactive()


def render_boundary_plots(result, nominal, domains, nominal_graph):
    if result.get('newton_results', {}).get('mode') == 'boundary_roots':
        return render_combined_root_plot(result['newton_results'], result.get('safe_region_results'), nominal_graph, nominal, domains)
    st.subheader('Verified region plot' if 'newton_results' in result else 'Input interval and non-differentiable points')
    green_description = ('final verified region containing the nominal input and its closed endpoints'
                         if 'newton_results' in result else 'candidate intervals excluding known boundaries')
    st.caption('Vary one input within D while keeping other inputs nominal. '
               f'Red: non-differentiable points. Green: {green_description}. '
               'Blue: nominal output. Scroll to zoom, drag to pan, hover for values.')
    for name, value in nominal.items():
        lower, upper = (float(Fraction(bound)) for bound in domains[name])
        if not lower <= value <= upper:
            st.error(f'Nominal {name} = {value} is outside D = [{lower}, {upper}]. Update D or the nominal value.')
            return
    intervals = (final_region_intervals(result['newton_results'])
                 if 'newton_results' in result else result.get('differentiable_intervals', {}))
    nodes = {node['id']: node for node in nominal_graph['nodes']}
    outputs = nominal_graph['outputs']
    if not outputs:
        st.info('No final output is available to plot.')
        return
    output_index = 0
    if len(outputs) > 1:
        output_index = st.selectbox('Final output', range(len(outputs)),
                                    format_func=lambda index: nodes[outputs[index]]['label'])
    for name, details in result['boundary_plot'].items():
        with st.spinner(f'Plotting output against {name}…'):
            curve, gaps, incomplete = sample_output(
                nominal_graph['source'], nominal_graph['entry_point'], nominal,
                name, domains[name], details['points'], output_index,
                retained_intervals=intervals.get(name, {}).get('intervals', ()))
        st.markdown(f'**Input: {name}**')
        st.altair_chart(
            make_boundary_chart(name, nominal[name], domains[name], details['points'],
                                curve, nodes[outputs[output_index]]['value'],
                                interval=intervals.get(name)),
            width='stretch', key=f'boundary_plot:{name}',
            alt=f'Final output versus {name}, with red non-differentiable points and green interval segments')
        if 'newton_results' not in result:
            if details['points']:
                st.dataframe([{'Non-differentiable point': value} for value in details['points']],
                             hide_index=True, width='stretch',
                             column_config={'Non-differentiable point': st.column_config.NumberColumn(format='%.12f')},
                             alt=f'Decimal non-differentiable input values for {name}')
            else:
                st.caption(f'{name}: no isolated non-differentiable points found in D.')
        if name in intervals and 'newton_results' not in result:
            st.markdown('**Closed intervals**')
            if intervals[name]['intervals']:
                st.code('\n'.join(item['interval'] for item in intervals[name]['intervals']), language=None)
            if intervals[name]['reason']:
                st.info(intervals[name]['reason'])
        if not curve:
            st.caption(f'{name}: no valid output samples in D.')
        if gaps or incomplete:
            st.caption(f'{name}: {gaps} invalid samples omitted.' +
                       (' Sampling time limit reached; plot is partial.' if incomplete else ''))
        if details['unresolved']:
            st.caption(f'{name}: some non-differentiable point candidates remain unresolved.')


def render_newton_plots(result, nominal, domains, nominal_graph):
    safe = result.get('safe_region_results')
    st.subheader('Intervals from root exclusions' if safe is not None else 'Interval Newton root plots')
    details = newton_plot_data(result, domains)
    intervals = safe['verified_intervals'] if safe is not None else {}
    nodes = {node['id']: node for node in nominal_graph['nodes']}
    outputs = nominal_graph['outputs']
    if not outputs:
        st.info('No final output is available to plot.')
        return
    index = 0
    if len(outputs) > 1:
        index = st.selectbox('Final output', range(len(outputs)),
                             format_func=lambda i: nodes[outputs[i]]['label'])
    for name, group in details.items():
        enclosures = group['enclosures']
        unknown = []
        for item in group.get('unresolved_intervals', []):
            lo, hi = map(Fraction, item['exact_bounds'])
            left, right = float(lo), float(hi)
            if Fraction(left) > lo:
                left = math.nextafter(left, -math.inf)
            if Fraction(right) < hi:
                right = math.nextafter(right, math.inf)
            unknown.append(dict(item, lower=left, upper=right))
        gaps_to_exclude = enclosures + unknown
        edges = sorted({edge for item in gaps_to_exclude for edge in (item['lower'], item['upper'])})
        with st.spinner(f'Plotting output against {name}…'):
            curve, gaps, incomplete = sample_output(
                nominal_graph['source'], nominal_graph['entry_point'], nominal,
                name, domains[name], edges, index,
                retained_intervals=intervals.get(name, {}).get('intervals', ()))
        curve = [row for row in curve if not any(item['lower'] <= row['value'] <= item['upper']
                                                for item in gaps_to_exclude)]
        st.markdown(f'**Input: {name}**')
        st.altair_chart(make_boundary_chart(name, nominal[name], domains[name], group['points'],
            curve, nodes[outputs[index]]['value'], interval=intervals.get(name), root_enclosures=enclosures,
            unresolved_enclosures=unknown),
            width='stretch', key=f'newton_plot:{name}',
            alt=f'Output against {name} within D, with Newton root enclosures and intervals from root exclusions')
        if group['unresolved']:
            st.warning(f'{name}: boundary analysis is unresolved; the plot does not establish a safe region.')
        elif not enclosures:
            st.caption(f'{name}: no boundary roots in D.')
        if safe is not None:
            pieces = intervals.get(name, {}).get('intervals', [])
            if pieces:
                st.code('\n'.join(item['interval'] + (' (contains nominal input)' if item['contains_nominal'] else '')
                                  for item in pieces), language=None)
            else:
                st.warning(f'{name}: no intervals remain within D.')
        if gaps or incomplete:
            st.caption(f'{gaps} invalid samples omitted.' + (' Sampling time limit reached; plot is partial.' if incomplete else ''))

