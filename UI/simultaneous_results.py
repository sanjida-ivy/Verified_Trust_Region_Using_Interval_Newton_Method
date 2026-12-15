"""Show simultaneous certificates separately from unresolved possible roots."""
import streamlit as st
import sympy as sp

ALGORITHM42_RESULT_VERSION = 3


def render_simultaneous_results(result, key='simultaneous'):
    from UI.newton_worked_solution import _box
    st.subheader('Simultaneous Interval Newton root search')
    st.caption('All extracted equations must equal zero at the same input. Common roots do not cover the union of separate unsafe boundaries; Verify independently checks candidate programs.')
    st.write('Search status: ' + result.get('status', 'INCOMPLETE'))
    names = result.get('variables', [])
    local = {name: sp.Symbol(name, real=True) for name in names}
    equations = result.get('equations', [])
    if equations:
        st.latex(r'F(X)=\begin{bmatrix}' + r'\\'.join(
            sp.latex(sp.sympify(eq, locals=local)) for eq in equations) + r'\end{bmatrix}=0')
    else:
        st.info('No critical/branch equations were extracted. No boundary-root task is defined.'
                if result.get('status') == 'COMPLETE' else result.get('reason', 'Equation extraction is unresolved.'))
    if result.get('initial_box'):
        st.latex('D=' + _box(result['initial_box']))
    m, n = result.get('jacobian_shape') or (len(equations), len(names))
    st.caption(f'{m} equations · {n} variables · {result.get("system_type", "unclassified")} system')
    records = result.get('R', result.get('certified_boxes', []))
    unknown = result.get('U', result.get('unresolved_boxes', []))
    algorithm_only = result.get('algorithm') == '4.2'
    record_label = 'Root enclosures R' if algorithm_only else 'Certified records R'
    st.write(f'{record_label}: {len(records)} · Unresolved boxes U: {len(unknown)} · Subdivisions: {result.get("subdivisions", 0)}')
    if algorithm_only:
        st.caption(f'Verified unique roots: {sum(bool(r.get("unique")) for r in records)} · '
                   f'Verified manifold enclosures: {sum(r.get("status") == "VERIFIED_MANIFOLD" for r in records)} · '
                   f'Candidate enclosures: {sum(not r.get("root_verified") for r in records)}')
    if result.get('status') == 'INVALID_INPUT':
        st.error(result.get('reason', 'Invalid equation or interval input.'))
    elif result.get('status') == 'INCOMPLETE':
        st.warning('Search limits left possible-root boxes unresolved. Candidate formation is deferred.')
    else:
        st.success('Search complete: all boxes were excluded or accepted as root enclosures.' if algorithm_only
                   else 'Search complete: all search coverage is excluded or certified.')
    if 'final_boundary_matrix' in result:
        hull = result['final_boundary_matrix']
        st.markdown('**Combined final matrix enclosing R and U**')
        st.latex(r'X_{\mathrm{final}}=' + (_box(hull) if hull is not None else r'\varnothing'))
        st.caption('This display is an enclosing summary, not an additional root certificate. Step 5 reuses it only after a complete search.')

    def show(items, label, prefix):
        if not items:
            return
        st.markdown('**' + label + '**')
        page = st.number_input(label + ' page', min_value=1, max_value=(len(items)+4)//5,
                               value=1, key=key+'_'+prefix) if len(items) > 5 else 1
        for i in range((page-1)*5, min(page*5, len(items))):
            item = items[i]
            st.latex(prefix+'_{'+str(i+1)+'}='+_box(item['box']))
            if prefix == 'R':
                if algorithm_only:
                    st.caption(item.get('reason', 'Candidate root enclosure.'))
                    if item.get('status') == 'VERIFIED_MANIFOLD':
                        st.caption('Unique dependent solution for every parameter value; the full box does not contain a unique isolated root.')
                        st.write('Dependent variables: ' + ', '.join(item.get('dependent_variables', [])))
                        st.write('Parameters: ' + ', '.join(item.get('parameter_variables', [])))
                        if item.get('certificate_domain'):
                            st.latex('W_{'+str(i+1)+'}='+_box(item['certificate_domain']))
                        with st.expander('Parametric inclusion certificate '+str(i+1)):
                            st.json(item.get('existence_certificate', {}))
                        continue
                    if item.get('root_verified'):
                        if item.get('uniqueness_box'):
                            st.latex('W_{'+str(i+1)+'}='+_box(item['uniqueness_box']))
                        with st.expander('Interval Newton certificate '+str(i+1)):
                            st.json(item.get('existence_certificate', {}))
                    else:
                        st.caption('Candidate enclosure; existence and uniqueness are not certified.')
                    continue
                scope = item.get('uniqueness_scope')
                st.caption('Uniqueness scope: ' + (scope or 'none — exact existence witness only'))
                if item.get('uniqueness_box'):
                    st.latex('W_{'+str(i+1)+'}='+_box(item['uniqueness_box']))
                with st.expander('Certificate '+str(i+1)):
                    st.json(item.get('existence_certificate', {}))
            else:
                st.caption(item.get('reason', 'No complete certificate was established.'))
    show(records, 'Root enclosures' if algorithm_only else 'Certified root records', 'R')
    show(unknown, 'Unresolved possible-root boxes', 'U')
    checks = result.get('newton_checks', [])
    if checks:
        with st.expander('Interval Newton and Gauss–Seidel calculations' if algorithm_only else 'Validated contraction and certificate calculations'):
            i = st.selectbox('Local search attempt', range(len(checks)), key=key+'_attempt')
            st.json(checks[i])
    if result.get('diagnostics'):
        st.json(result['diagnostics'])
