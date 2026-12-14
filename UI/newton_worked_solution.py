"""Pen-and-paper presentation of actual solver histories (no second search)."""
from fractions import Fraction

import streamlit as st
import sympy as sp

from UI.vector_results import _interval


def _number(value):
    value = Fraction(value)
    return sp.latex(sp.Rational(value.numerator, value.denominator))


def _bounds(value):
    if value is None:
        return r'\varnothing'
    return _interval(value)


def _box(box):
    return r'\begin{bmatrix}' + r'\\'.join(
        sp.latex(sp.Symbol(name)) + r'\in ' + _bounds(bounds)
        for name, bounds in box.items()) + r'\end{bmatrix}'


def _matrix(rows):
    return r'\begin{bmatrix}' + r'\\'.join(
        ' & '.join(_bounds(value) for value in row) for row in rows) + r'\end{bmatrix}'


def _text_box(box):
    return '; '.join(f'{name}: {_bounds(bounds)}' for name, bounds in box.items())


def _equation(value, names):
    # Only the already extracted equation strings enter this renderer.
    return sp.sympify(value, locals={name: sp.Symbol(name, real=True) for name in names})


def _final_matrix(item, status):
    """Never display the pre-exclusion box as a surviving root enclosure."""
    if status in ('NO_ROOT', 'NO_BOUNDARY'):
        st.latex(r'X_{\mathrm{final}}=\varnothing')
    elif item.get('box'):
        st.latex(r'X_{\mathrm{final}}=' + _box(item['box']))


def _search_outcome(result, key):
    boundary = result.get('mode') == 'vector_boundary_roots'
    searches = result.get('boundary_searches', [])
    retained = ([item for search in searches for item in search.get('roots', [])]
                if boundary else result.get('certified_boxes', []))
    unresolved = ([item for search in searches for item in search.get('unresolved_boxes', [])]
                  if boundary else result.get('unresolved_boxes', []))
    excluded = ([item for search in searches for item in search.get('excluded_boxes', [])]
                if boundary else result.get('excluded_boxes', []))
    if boundary and not searches:
        retained = [item for item in result.get('root_vectors', []) if item.get('status') != 'UNRESOLVED']
        unresolved = [item for item in result.get('root_vectors', []) if item.get('status') == 'UNRESOLVED']
    st.markdown('**Search outcome — final interval matrices**')
    st.write(f'Retained: {len(retained)} · Unresolved: {len(unresolved)} · Excluded: {len(excluded)}')
    if boundary:
        st.caption('Retained boundary boxes are conservative enclosures, not root-existence certificates.')
        if 'root_vectors' in result:
            from Find_Cont_Diff_Interval.box_exclusion import final_boundary_hull
            hull = (result['final_boundary_matrix'] if 'final_boundary_matrix' in result
                    else final_boundary_hull(result))
            st.markdown('**Final boundary matrix — coverage incomplete**' if result.get('incomplete')
                        else '**Final boundary matrix used by Form Candidate Input Intervals**')
            st.latex(r'X_{\mathrm{final}}=' + (_box(hull) if hull is not None else r'\varnothing'))
            if result.get('incomplete'):
                st.warning('This matrix includes retained and unresolved boundary boxes. It is conservative unresolved coverage, not a completed search. Form Candidate Input Intervals is deferred until coverage is complete.')
            else:
                st.caption('This is the interval hull of all retained boundary boxes. Step 5 expands this single matrix by epsilon; it can also exclude points between the original boxes.')
        st.markdown('**Individual boundary boxes**')
    items = [(item, 'Boundary enclosure' if boundary else 'Verified root enclosure') for item in retained]
    items += [(item, 'Unresolved — root existence is not proved') for item in unresolved]
    def show(rows):
        for i, (item, label) in rows:
            st.markdown(f'**{i}. {label}**')
            if boundary and item.get('box'):
                st.latex('B_{' + str(i) + '}=' + _box(item['box']))
            else:
                _final_matrix(item, item.get('status', 'UNRESOLVED'))
            if item.get('reason'):
                st.caption('Stopped because: ' + item['reason'])
    page = 1
    if len(items) > 3:
        # Collapsed expanders execute too; paginate instead of rendering all boxes.
        page = st.number_input('Final matrix page', min_value=1,
                               max_value=(len(items) + 2) // 3, value=1,
                               key=key + '_final_page')
    start = (page - 1) * 3
    show(list(enumerate(items[start:start + 3], start + 1)))
    if not items and excluded:
        st.latex(r'X_{\mathrm{final}}=\varnothing')
        st.caption('All searched boxes were excluded; no surviving root enclosure remains.')
    elif not items:
        st.caption(result.get('reason', 'No final enclosures were returned.'))
    if result.get('incomplete') or result.get('search_complete') is False:
        st.warning('Search incomplete. Unresolved inputs are not proved root-free.')
    st.caption('The calculations below show one box attempt at a time. Subdivided parent boxes are intermediate steps.')


def render_worked_solution(result, *, records=(), key='boundary_worked'):
    """Render a selected box attempt and iteration, including exclusions."""
    if result.get('equation_semantics') == 'simultaneous':
        from UI.simultaneous_results import render_simultaneous_results
        render_simultaneous_results(result, key=key)
        return
    st.subheader('Critical boundary enclosures')
    st.markdown('### Worked solution - critical and branch boundaries')
    names = result.get('variables', list(result.get('initial_box', {})))
    checks = result.get('newton_checks', [])
    equations = result.get('equations') or list(dict.fromkeys(
        check['equation'] for check in checks if 'equation' in check))
    st.markdown('**① Fetch equations from the selected code**')
    sources = []
    for record in records:
        boundaries = record.get('b_i', [])
        if isinstance(boundaries, str):
            boundaries = [boundaries]
        sources.append({'Operation': record.get('operation_expression', ''),
                        'Boundary equations': '; '.join(map(str, boundaries))})
    if sources:
        st.dataframe(sources, hide_index=True, width='stretch', alt='Operations and extracted boundary equations')
    for eq in equations:
        st.latex(sp.latex(_equation(eq, names)) + '=0')
    if result.get('initial_box'):
        st.latex('D=' + _box(result['initial_box']))
    if any(field in result for field in ('root_vectors', 'certified_boxes', 'unresolved_boxes', 'excluded_boxes')):
        _search_outcome(result, key)
    if not checks:
        st.write(result.get('reason', 'No Newton iterations were returned.'))
        for error in result.get('boundary_errors', []):
            st.warning(error.get('reason', str(error)))
        return
    attempt = st.selectbox('Choose a box to see its calculation', range(len(checks)),
        format_func=lambda i: f"{i + 1}. {checks[i].get('equation', 'Output system')} · "
                              f"{checks[i].get('disposition', checks[i].get('status', ''))}", key=key + '_box')
    check = checks[attempt]
    history = check.get('history', [])
    selected_equations = [check.get('search_equation', check['equation'])] if 'equation' in check else equations
    if check.get('denominator_condition'):
        st.latex(sp.latex(_equation(check['denominator_condition'], names)) + r'\ne 0')
    st.markdown('**② Derivatives and Newton operator**')
    for eq in selected_equations:
        expression = _equation(eq, names)
        st.latex('g=' + sp.latex(expression))
        for name in names:
            symbol = sp.Symbol(name, real=True)
            st.latex(r'\frac{\partial g}{\partial ' + sp.latex(symbol) + '}='
                     + sp.latex(sp.diff(expression, symbol)))
    st.caption('Interval bounds are displayed with outward rounding. Exact stored calculations are available below.')
    if history:
        st.markdown('**③ Iteration table**')
        st.dataframe([{'k': i, 'X_k': _text_box(h['box']),
            'm_k': '; '.join(f'{name}: {_bounds([value, value])}' for name, value in h.get('midpoint', {}).items()),
            'g(m_k) / F(m_k)': '; '.join(_bounds(value) for value in h.get('f_midpoint', [])),
            'J(X_k)': '; '.join(', '.join(_bounds(value) for value in row)
                for row in h.get('jacobian', [h['gradient']] if h.get('gradient') else [])),
            'N_k / K_k': _text_box(h.get('newton_box', {})),
            'X_(k+1)': _text_box(h.get('intersection', {}))}
            for i, h in enumerate(history)], hide_index=True, width='stretch',
            alt='Actual Newton iterations for the selected box')
        iteration = st.selectbox('Show calculation for iteration k', range(len(history)),
                                 key=key + '_iteration')
        h = history[iteration]
        st.markdown('**④ Step-by-step substitution**')
        st.latex('X_k=' + _box(h['box']))
        if h.get('dependent_variables'):
            st.write('Dependent variables: ' + ', '.join(h['dependent_variables'])
                     + ' · Interval parameters: ' + ', '.join(h.get('parameter_variables', [])))
            st.write('Selected equation rows (1-based): ' + ', '.join(str(i + 1) for i in h['selected_rows']))
            st.latex(r'N_Y=m_Y-V_YF_{\mathrm{selected}}(m_Y,P)')
        for name, value in h.get('midpoint', {}).items():
            lo, hi = h['box'][name]
            st.latex('m_{' + sp.latex(sp.Symbol(name)) + r'}=\frac{' + _number(lo)
                     + '+' + _number(hi) + '}{2}=' + _number(value))
        for i, value in enumerate(h.get('f_midpoint', [])):
            label = r'F_{\mathrm{selected},' + str(i + 1) + '}(m_Y,P)' if h.get('dependent_variables') else 'F_{' + str(i + 1) + '}(m_k)'
            equation_index = h.get('selected_rows', list(range(len(selected_equations))))[i]
            substitutions = ','.join(sp.latex(sp.Symbol(name)) + '=' + _number(point)
                                      for name, point in h.get('midpoint', {}).items())
            expression = sp.latex(_equation(selected_equations[equation_index], names))
            st.latex(label + r'=\left.' + expression + r'\right|_{' + substitutions + '}=' + _bounds(value))
        jacobian = h.get('jacobian')
        if jacobian:
            st.latex('J(X_k)=' + _matrix(jacobian))
        elif h.get('gradient'):
            st.latex('J_g(X_k)=' + _matrix([h['gradient']]))
        for step in h.get('coordinate_steps', []):
            name = sp.latex(sp.Symbol(step['variable']))
            if 'residual' in step:
                st.latex(r'R_{' + name + r'}=\left(g(m)+\sum_{i\ne j}J_i(X)(X_i-m_i)\right)'
                         r'\cap g(X_1,\ldots,m_j,\ldots,X_n)=' + _bounds(step['residual']))
                st.latex('N_{' + name + '}=' + _number(h['midpoint'][step['variable']])
                         + r'-\frac{' + _bounds(step['residual']) + '}{' + _bounds(step['derivative'])
                         + '}=' + _bounds(step['image']))
            else:
                st.latex(r'0\in ' + _bounds(step['derivative']) + r'\quad\Rightarrow\quad X_{' + name + r'}\text{ retained}')
        if h.get('inverse_enclosure'):
            st.latex('V(X_k)=' + _matrix(h['inverse_enclosure']))
            st.latex((r'N_Y=m_Y-V_YF_{\mathrm{selected}}(m_Y,P)=' if h.get('dependent_variables')
                      else r'N_k=m_k-V(X_k)F(m_k)=') + _box(h['newton_box']))
            midpoint_vector = r'\begin{bmatrix}' + r'\\'.join(_number(v) for v in h['midpoint'].values()) + r'\end{bmatrix}'
            st.latex('N=' + midpoint_vector + '-' + _matrix(h['inverse_enclosure'])
                     + _matrix([[v] for v in h['f_midpoint']]) + '=' + _box(h['newton_box']))
        if h.get('operator') == 'KRAWCZYK':
            if h.get('preconditioner'):
                st.latex('C=' + _matrix(h['preconditioner']))
            st.latex(r'K_k=m_k-CF(m_k)+(I-CJ(X_k))(X_k-m_k)=' + _box(h['newton_box']))
            st.latex(r'\|I-CJ(X_k)\|_\infty=' + _number(h['contraction_norm']))
        if h.get('intersection'):
            operator = 'K_k' if h.get('operator') == 'KRAWCZYK' else 'N_k'
            st.latex(r'X_{k+1}=X_k\cap ' + operator + '=' + _box(h['intersection']))
        with st.expander('Exact stored iteration calculations'):
            st.json(h)
    st.markdown('**⑤ Stop and read the resulting interval matrix**')
    status = check.get('disposition', check.get('status', 'UNRESOLVED'))
    if status == 'SUBDIVIDED':
        st.write('This box was split; continue with its child boxes. It is not a final enclosure.')
        if check.get('box'):
            st.latex(r'X_{\mathrm{after\ contraction}}=' + _box(check['box']))
    elif result.get('mode') == 'vector_boundary_roots' and check.get('box') and status not in ('NO_ROOT', 'NO_BOUNDARY'):
        st.latex(r'X_{\mathrm{local}}=' + _box(check['box']))
        st.caption('This is the result of the selected local attempt. Form Candidate Input Intervals uses the combined final matrix shown above.')
    else:
        _final_matrix(check, status)
    st.write(status)
    st.write('Stopped because: ' + check.get('reason', 'No stopping reason was returned.'))
    if history:
        st.caption(f'Newton iterations recorded for this box: {len(history)}.')
    if check.get('box') and status not in ('NO_ROOT', 'NO_BOUNDARY'):
        width = max(Fraction(v[1]) - Fraction(v[0]) for v in check['box'].values())
        st.latex(r'w(X)=\max_i(\overline X_i-\underline X_i)=' + _bounds([width, width]))
    if check.get('existence_certificate'):
        with st.expander('Root certificate details'):
            st.json(check['existence_certificate'])
    if result.get('mode') == 'vector_boundary_roots':
        st.caption('Conservative boundary coverage; this calculation does not certify isolated-root existence.')
