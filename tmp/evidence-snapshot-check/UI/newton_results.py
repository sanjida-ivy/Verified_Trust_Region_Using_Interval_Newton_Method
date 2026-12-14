"""Final verified regions first, with optional proof and iteration evidence."""
from fractions import Fraction
import streamlit as st
from UI.final_region import final_region_intervals

SYSTEMATIC_ROOT_RESULTS = True
COMPACT_ROOT_VIEW = True
ALL_DIFFERENTIABLE_INTERVALS = True
ROOT_INTERVALS_ONLY = True
LOCAL_COVERAGE_RESULTS = True


def render_newton_results(result):
    if result.get('mode') == 'differentiable_intervals':
        st.subheader('Continuously differentiable intervals')
        rows = [{'Input': name, 'Interval': item['interval'], 'Contains nominal input': item['contains_nominal']}
                for name, group in result['verified_intervals'].items() for item in group['intervals']]
        if rows:
            st.dataframe(rows, hide_index=True, width='stretch',
                         alt='Coordinate intervals within D excluding root enclosures and the epsilon margin')
        else:
            if any(group.get('reason') and 'No closed intervals remain' not in group['reason']
                   for group in result['verified_intervals'].values()):
                st.info('No candidate intervals could be established within D. Boundary analysis is incomplete; this does not prove that no differentiable intervals exist.')
            else:
                st.info('No intervals remain within D.')
        for name, group in result['verified_intervals'].items():
            if group.get('reason'):
                st.warning(f"{name}: {group['reason']}")
        return
    if result.get('mode') == 'boundary_roots':
        _render_all_roots(result)
        return
    st.subheader('Final verified region')
    for name, group in final_region_intervals(result).items():
        nominal = group['intervals']
        if nominal:
            for item in nominal:
                st.success(f"{name}: {item['interval']}")
        else:
            st.warning(f'{name}: no verified interval containing the nominal input.')
    if result['status'] != 'VERIFIED':
        st.warning('Verification is incomplete. Displayed intervals are verified; remaining portions may be unresolved.')
    st.markdown('**How it was verified**')
    st.write('1. Interval Newton and interval evaluation isolate or exclude critical boundary roots within D.\n'
             '2. Boundary enclosures are excluded with the chosen ε margin.\n'
             '3. Every retained interval passes operation-domain, continuous-differentiability, '
             'and execution-path stability checks.')
    with st.expander(f"Step-by-step Interval Newton solution ({len(result['newton_checks'])} runs)"):
        _render_iterations(result)
    roots = [{'Input': name, 'Boundary equation': item['function'], 'Root enclosure': item['interval']}
             for name, items in result['excluded_boundaries'].items() for item in items]
    if roots:
        with st.expander('Excluded non-differentiable boundaries'):
            st.dataframe(roots, hide_index=True, width='stretch', alt='Verified critical boundary root enclosures')
    unresolved = [{'Input': name, 'Interval': item['interval'], 'Reason': item['reason']}
                  for name, items in result['unresolved'].items() for item in items]
    if unresolved:
        with st.expander('Unresolved portions'):
            st.dataframe(unresolved, hide_index=True, width='stretch', alt='Unverified portions and reasons')


def _render_all_roots(result):
    st.subheader('All roots')
    if not result.get('search_complete', True):
        reasons = '; '.join(dict.fromkeys(search.get('stopping_reason', 'Unresolved analysis')
                            for search in result.get('boundary_searches', []) if not search['search_complete']))
        st.warning('Partial results: ' + (reasons.rstrip('. ') + '. ' if reasons else '') + 'Some search intervals remain unresolved.')
    for name, coverage in result.get('local_coverage', {}).items():
        completed = len(coverage['completed_regions'])
        remaining = len(coverage['unresolved_intervals'])
        st.caption(f'{name}: boundary analysis completed on {completed} subregions; '
                   f'{remaining} subregions remain unresolved. Candidate intervals can use only completed subregions.')
    if result.get('local_coverage'):
        details = st.expander('Unresolved boundary coverage', on_change='rerun')
        if details.open:
            with details:
                unresolved = [{'Input': name, 'Interval': item['interval'], 'Reason': item['reason']}
                              for name, coverage in result['local_coverage'].items()
                              for item in coverage['unresolved_intervals']]
                if unresolved:
                    st.dataframe(unresolved, hide_index=True, width='stretch',
                                 alt='Unresolved boundary-search subregions, excluded from candidate construction')
    searches = result.get('boundary_searches')
    checks = ([root for search in searches for root in search['roots']]
              if searches is not None else [check for check in result['newton_checks'] if check['root_verified']])
    rows, seen = [], set()
    for root in checks:
        equation = '; '.join(root.get('source_boundary_equations', [root['function'] + ' = 0']))
        operation = root.get('operation_expression', 'Unavailable; calculate roots again')
        key = (root['input'], root.get('critical_operation_index', operation), equation, tuple(root['exact_bounds']))
        if key in seen:
            continue
        seen.add(key)
        rows.append({'Input': root['input'], 'Critical operation': operation,
                     'Boundary equation': equation, 'Root enclosure': root['interval']})
    if rows:
        st.dataframe(rows, hide_index=True, width='stretch', height=min(450, 38+35*len(rows)),
                     alt='All verified root enclosures by input, critical operation and original boundary equation')
    else:
        st.info('No root enclosures found.' if not result.get('search_complete', True) else 'No boundary roots in D.')


def _render_boundary_roots(result):
    if 'boundary_searches' in result:
        return _render_boundary_searches(result)
    st.subheader('Interval Newton boundary roots')
    checks = result['newton_checks']
    if not checks:
        st.info('No critical boundary equations were found on the nominal path.')
        return
    verified = sum(check['root_verified'] for check in checks)
    absent = sum(check['status'] == 'NO_ROOT' for check in checks)
    unresolved = len(checks)-verified-absent
    with st.container(horizontal=True):
        st.metric('Equations checked', len(checks))
        st.metric('Verified roots', verified)
        st.metric('No root in D', absent)
        st.metric('Unresolved', unresolved)
    if unresolved:
        st.warning('Some equations remain unresolved. Review their details and narrow D where needed before finding a safe region.')
    else:
        st.success('Boundary analysis complete. Continue with Find Cont. Differentiable Interval to verify the safe input region.')
    st.markdown('**1. Boundary results**')
    rows = []
    for index, check in enumerate(checks, 1):
        bounds = check.get('exact_bounds')
        width = float(Fraction(bounds[1])-Fraction(bounds[0])) if bounds else None
        status = ('Verified root' if check['root_verified'] else
                  'No root in D' if check['status'] == 'NO_ROOT' else
                  'Not applicable' if check['status'] == 'NOT_APPLICABLE' else 'Unresolved')
        original = '; '.join(check.get('source_boundary_equations', [f"{check['function']} = 0"]))
        rows.append({'#': index, 'Root variable': check['input'], 'Boundary equation': original,
                     'Domain D': check['initial_interval'], 'Result': status,
                     'Root enclosure': check['interval'] if check['root_verified'] else '—',
                     'Width': width if check['root_verified'] else None,
                     'Iterations': check['iterations'],
                     'Tolerance reached': check.get('tolerance_reached', False) if check['root_verified'] else None})
    st.dataframe(rows, hide_index=True, width='stretch',
                 column_config={'Width': st.column_config.NumberColumn(format='%.3e')},
                 alt='Boundary equations, input domains, root status, verified enclosures and convergence')
    st.markdown('**2. Inspect an equation**')
    selected = st.selectbox('Boundary equation', range(len(checks)),
        format_func=lambda i: f"{i+1}. " + '; '.join(checks[i].get('source_boundary_equations', [f"{checks[i]['function']} = 0"])),
        key='boundary_root_equation')
    check = checks[selected]
    _render_selected_check(check)


def _render_selected_check(check):
    with st.container(border=True):
        if check.get('source_boundary_equations'):
            st.caption('Original boundary: ' + '; '.join(check['source_boundary_equations']))
            if check.get('internal_arithmetic_equation') not in (None, *check['source_boundary_equations']):
                st.caption('Equivalent zero equation from internal arithmetic: ' + check['internal_arithmetic_equation'])
            if check.get('fixed_inputs'):
                st.caption('Fixed inputs: ' + ', '.join(f'{name} = {value}' for name, value in check['fixed_inputs'].items()))
        st.code(f"f({check['input']}) = {check['function']}\nf′({check['input']}) = {check['derivative']}\nX₀ = {check['initial_interval']}", language=None)
        st.write(check['reason'])
        if check['root_verified']:
            st.success(f"Verified root enclosure: {check['interval']}")
            if not check.get('tolerance_reached', False):
                pass
        elif check['status'] != 'NO_ROOT':
            st.caption(f"F′(X) = {check.get('derivative_interval') or 'unavailable'}")
    st.markdown('**Convergence history**')
    sequence = [{'s': 0, 'X_s': check['initial_interval'],
                 'Width': float(Fraction(check['initial_exact_bounds'][1])-Fraction(check['initial_exact_bounds'][0]))}]
    sequence.extend({'s': step['Iteration'], 'X_s': step['Intersection'],
                     'Width': float(Fraction(step['width_after'])) if step['width_after'] is not None else None}
                    for step in check['history'])
    st.dataframe(sequence, hide_index=True, width='stretch', height=min(330, 38+35*len(sequence)),
                 column_config={'Width': st.column_config.NumberColumn(format='%.6e')},
                 alt='Nested Newton intervals and widths for the selected boundary equation')
    details = st.expander('Formula and step-by-step calculations', on_change='rerun')
    if details.open:
        with details:
            _render_solution_steps(check)


def _render_boundary_searches(result):
    st.subheader('Interval Newton boundary roots')
    searches = result['boundary_searches']
    if not searches:
        st.info('No critical boundary equations were found on the nominal path.')
        return
    root_count = sum(len(search['roots']) for search in searches)
    unresolved_count = sum(len(search['unresolved_intervals']) for search in searches)
    absent = sum(search['search_complete'] and not search['roots'] for search in searches)
    with st.container(horizontal=True):
        st.metric('Boundary searches', len(searches))
        st.metric('Verified root enclosures', root_count)
        st.metric('Root-free searches', absent)
        st.metric('Unresolved intervals', unresolved_count)
    if unresolved_count:
        st.warning('The search is incomplete. Verified root enclosures are retained; amber plot regions remain unresolved. '
                   'Check the stopping reason below and adjust the relevant limit or domain before finding a safe region.')
    else:
        st.success('All search intervals have been classified. Continue with Find Cont. Differentiable Interval to verify the safe input region.')
    st.markdown('**1. Boundary search results**')
    rows = [{'#': i+1, 'Root variable': search['input'],
             'Boundary equation': '; '.join(search['source_boundary_equations']),
             'Domain D': search['domain'], 'Roots found': len(search['roots']),
             'Search': 'Complete' if search['search_complete'] else 'Incomplete',
             'Unresolved intervals': len(search['unresolved_intervals']),
             'Subdivisions used / limit': f"{search['subdivisions']} / {search.get('subdivision_limit', '—')}",
             'Time used / limit (s)': f"{search.get('elapsed_seconds', 0):.1f} / {search.get('time_limit_seconds', '—')}",
             'Stopping reason': search.get('stopping_reason', 'All intervals classified' if search['search_complete'] else 'Unresolved')}
            for i, search in enumerate(searches)]
    st.dataframe(rows, hide_index=True, width='stretch',
                 alt='Original boundary equations with root counts, domain coverage and search completeness')
    st.markdown('**2. All root enclosures within D**')
    roots = []
    for search in searches:
        for i, root in enumerate(search['roots'], 1):
            lo, hi = map(Fraction, root['exact_bounds'])
            roots.append({'Input': search['input'],
                          'Boundary equation': '; '.join(search['source_boundary_equations']),
                          'Other inputs fixed': ', '.join(f'{name} = {value}' for name, value in search['fixed_inputs'].items()) or 'None',
                          'Root': i, 'Enclosure': root['interval'], 'Width': float(hi-lo),
                          'Tolerance reached': root['tolerance_reached']})
    if roots:
        st.dataframe(roots, hide_index=True, width='stretch',
                     height=min(450, 38+35*len(roots)),
                     column_config={'Width': st.column_config.NumberColumn(format='%.6e')},
                     alt='All verified roots grouped by input and original boundary equation, with fixed nominal inputs')
    elif result['search_complete']:
        st.info('No boundary root exists in D for any input coordinate search.')
    else:
        st.info('No isolated root has been certified yet; unresolved intervals are listed below.')
    selected = st.selectbox('Inspect a boundary calculation', range(len(searches)),
        format_func=lambda i: f"{i+1}. {searches[i]['input']} | " + '; '.join(searches[i]['source_boundary_equations']),
        key='boundary_root_search')
    search = searches[selected]
    if 'TIME_LIMIT' in search.get('stop_reasons', []):
        st.info('This search reached its time limit. Increase Time limit per boundary (seconds); increasing subdivisions alone will not remove that limit.')
    elif 'SUBDIVISION_LIMIT' in search.get('stop_reasons', []):
        st.info('This search used its subdivision allowance. Increase Maximum subdivisions per boundary or narrow D.')
    if search['search_complete'] and not search['roots']:
        st.info(f"{search['input']}: no root in D for this boundary equation.")
    if search['unresolved_intervals']:
        st.dataframe([{'Interval': item['interval'], 'Reason': item['reason']}
                      for item in search['unresolved_intervals']], hide_index=True, width='stretch',
                     alt='Terminal unresolved intervals requiring further root search')
    checks = search['newton_checks']
    if not checks:
        st.caption('This boundary was classified without a Newton contraction: ' +
                   ('interval evaluation excluded zero throughout D.' if search['search_complete'] else
                    'see the unresolved interval reasons.'))
        return
    st.markdown('**3. Inspect a Newton calculation**')
    initial = next((i for i, check in enumerate(checks) if check['root_verified']), 0)
    run = st.selectbox('Search interval', range(len(checks)), index=initial,
        format_func=lambda i: f"{i+1}. {checks[i]['initial_interval']} | {checks[i]['disposition']}",
        key=f'boundary_search_run:{selected}')
    _render_selected_check(checks[run])


def _render_iterations(result):
    if not result['newton_checks']:
        st.info('No Newton contraction steps were needed.')
        return
    checks = result['newton_checks']
    selected = st.selectbox(
        'Select iteration run', range(len(checks)),
        format_func=lambda i: f"{i+1}. {checks[i]['input']} | {checks[i]['function']} = 0 | {checks[i]['initial_interval']} | {checks[i]['status']}",
        key='newton_iteration_run')
    for index, check in [(selected+1, checks[selected])]:
        _render_solution_steps(check)
        initial_bounds = check.get('initial_exact_bounds')
        sequence = [{'s': 0, 'X_s': check['initial_interval'],
                     'w(X_s)': float(Fraction(initial_bounds[1])-Fraction(initial_bounds[0]))
                     if initial_bounds else None}]
        for step in check['history']:
            sequence.append({'s': step['Iteration'], 'X_s': step['Intersection'],
                             'w(X_s)': float(Fraction(step['width_after']))
                             if step.get('width_after') is not None else None})
        with st.expander('Iteration summary table'):
            st.dataframe(sequence, hide_index=True, width='stretch', height=min(330, 38+35*len(sequence)),
                         column_config={'w(X_s)': st.column_config.NumberColumn(format='%.10e')},
                         alt=f'Book-style Newton iterations s, X_s and width for equation {index}')
        if not check['history']:
            st.info(f"No contraction step: {check['reason']}")
        if check['root_verified']:
            st.success(f"Final verified boundary-root enclosure X_s = {check['interval']}")
            if not check.get('tolerance_reached', False):
                pass
        elif check['status'] == 'NO_ROOT':
            st.info('X_s is empty: no boundary root exists in this search interval.')
        else:
            st.warning(f"Unresolved boundary-root interval X_s = {check['interval']}")
        st.caption(check['reason'])



def _render_solution_steps(check):
    """Display recorded Interval Newton calculations; do not rerun the method."""
    with st.container(border=True):
        st.markdown('**Step 1: Boundary equation and symbolic derivative**')
        st.code(f"g({check['input']}) = {check['function']}\ng′({check['input']}) = {check['derivative']}", language=None)
    with st.container(border=True):
        st.markdown('**Step 2: Initial interval and Newton formula**')
        st.code(f"X₀ = {check['initial_interval']}", language=None)
        st.latex(r"m_s=\operatorname{mid}(X_s),\qquad N_s=m_s-\frac{g(m_s)}{G'(X_s)},\qquad X_{s+1}=X_s\cap N_s")
    if not check['history']:
        with st.container(border=True):
            st.markdown('**Step 3: Applicability check**')
            st.code(f"G′(X₀) = {check.get('derivative_interval') or 'unavailable'}", language=None)
            st.write(check['reason'])
        return
    for step in check['history']:
        iteration = step['Iteration']
        slope = step["F′(X)"]
        with st.container(border=True):
            st.markdown(f'**Iteration {iteration}**')
            midpoint = format(float(Fraction(step['Midpoint'])), '.16g')
            st.code(f"X{iteration-1} = {step['X']}\nm = {midpoint}\n"
                    f"g(m) = {step['f(midpoint)']}\nG′(X{iteration-1}) = {slope}", language=None)
            st.markdown('**Newton update**')
            st.code(f"N = {midpoint} − {step['f(midpoint)']} / {slope}\n"
                    f"  = {step['N']}\n"
                    f"X{iteration} = {step['X']} ∩ {step['N']}\n"
                    f"   = {step['Intersection']}", language=None)
            before = float(Fraction(step['width_before']))
            if step['width_after'] is None:
                st.write(f'Width before: {before:.10e}. Intersection empty: no boundary root in this search interval.')
            else:
                after = float(Fraction(step['width_after']))
                shrink = step.get('shrink_percent')
                change = f"; shrinkage: {shrink:.6f}%" if shrink is not None else ''
                st.write(f'Width: {before:.10e} → {after:.10e}{change}.')
