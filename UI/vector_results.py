"""Display joint boxes separately from coordinate interval results."""
import streamlit as st
import sympy as sp
from fractions import Fraction
from ExecutionTracing.runtime import Interval
from Apply_Interval_Newton_Method.interval_newton import interval_text

EPSILON_EXCLUSION_VIEW = True
BOUNDARY_ROOT_VIEW_VERSION = 17


def render_path_region(result):
    st.subheader('Verified trust region')
    if result.get('newton_coverage_used'):
        st.caption(f"Step 5 reused {result.get('newton_boundary_enclosures', 0)} critical/branch boundary enclosure(s); {result.get('boundary_guided_subdivisions', 0)} splits followed stored Newton bounds.")
    st.caption('The region is the union of the green boxes across the full input domain. '
               'Every input in these boxes has defined outputs, continuous differentiability and the recorded nominal path.')
    keys=[('Certified same path','candidate_boxes'),('Proved different path','different_path_boxes'),
          ('Proved unsafe','unsafe_boxes'),('Unresolved','unresolved_boxes')]
    st.write(' · '.join(f'{label}: {len(result.get(key,[]))}' for label,key in keys))
    if result.get('nominal_point_certified'):
        st.caption('The nominal input is contained in the certified same-path union.')
    else:
        st.warning('A verified trust region containing the nominal input has not yet been established. Any retained boxes are individually certified; unresolved inputs remain unknown.')
    if result.get('unresolved_boxes'):
        st.warning('The exact boundary remains partially unresolved. Points outside the green union '
                   'are not automatically on another path; only red boxes prove a different path.')
    else:
        st.success('Every box in the input domain was classified; no unresolved boxes remain.')
    st.caption('Resolution: '+result['resolution']+' input units. Smaller values can sharpen the boundary '
               'when subdivision and time budgets allow it. Disconnected same-path components are included.')
    names=result['variables']
    axes=names[:2]
    if len(names)>2:
        horizontal=st.selectbox('Path-region horizontal input',names,key='path_region_x')
        vertical=st.selectbox('Path-region vertical input',[n for n in names if n!=horizontal],key='path_region_y')
        axes=[horizontal,vertical]
        st.caption('Projection only: certification applies to all input coordinates jointly.')
    rows=[]
    for label,key in keys:
        for i,item in enumerate(result.get(key,[]),1):
            row={'Classification':label,'Box':i,'lo':float(Fraction(item['box'][axes[0]][0])),
                 'hi':float(Fraction(item['box'][axes[0]][1]))}
            if len(axes)>1:
                row.update(bottom=float(Fraction(item['box'][axes[1]][0])),top=float(Fraction(item['box'][axes[1]][1])))
            rows.append(row)
    encoding={'x':{'field':'lo','type':'quantitative','title':axes[0],
                    'scale':{'domain':[float(Fraction(v)) for v in result['initial_box'][axes[0]]]}},
              'x2':{'field':'hi'},'color':{'field':'Classification','type':'nominal',
                 'scale':{'domain':[label for label,_ in keys], 'range':['#16803c','#dc2626','#6b7280','#d97706']}},
              'tooltip':[{'field':'Classification'},{'field':'Box'},{'field':'lo'},{'field':'hi'}]}
    if len(axes)>1:
        encoding.update(y={'field':'bottom','type':'quantitative','title':axes[1],
                          'scale':{'domain':[float(Fraction(v)) for v in result['initial_box'][axes[1]]]}},y2={'field':'top'})
    else:
        encoding['y']={'value':20}
    st.vega_lite_chart(spec={'data':{'values':rows},'mark':{'type':'rect' if len(axes)>1 else 'rule','opacity':0.55},
                             'encoding':encoding,'height':420},width='stretch',
                       alt='Full-domain path paving: green certified same path, red different path, gray unsafe, orange unresolved')
    for label,key in keys:
        with st.expander(label+' boxes',expanded=key=='unresolved_boxes' and bool(result.get(key))):
            _box_table(result.get(key,[]),names,alt=label+' interval boxes')
    st.download_button('Download exact path-region boxes',data=__import__('json').dumps(result,indent=2),
                       file_name='nominal_path_region.json',mime='application/json',key='download_path_region')


def _box_table(items, names, *, alt):
    if items:
        st.dataframe([{'Box': i, **{name: _interval(item['box'][name]) for name in names},
                       'Status': item.get('status', 'UNRESOLVED'), 'Reason': item.get('reason', '')}
                      for i, item in enumerate(items, 1)], hide_index=True, width='stretch', alt=alt)


def _interval(bounds):
    if bounds is None:
        return 'Unresolved'
    try:
        # Preserve simple exact decimals such as epsilon=0.000001 instead
        # of exposing the adjacent binary float as 9.9999999999999995e-07.
        exact = []
        for endpoint in bounds:
            value = Fraction(endpoint)
            for digits in range(19):
                scale = 10**digits
                if scale % value.denominator == 0:
                    integer = abs(value.numerator)*(scale//value.denominator)
                    text = str(integer).rjust(digits+1, '0')
                    if digits:
                        text = (text[:-digits]+'.'+text[-digits:]).rstrip('0').rstrip('.')
                    exact.append(('-' if value < 0 else '')+text)
                    break
            else:
                break
        if len(exact) == 2:
            return '[' + ', '.join(exact) + ']'
        return interval_text(Interval(*(Fraction(value) for value in bounds)))
    except (ValueError, OverflowError):
        return f'[{bounds[0]}, {bounds[1]}]'


def interval_vector_latex(items, names):
    """Group boxes differing in one coordinate, without inventing combinations."""
    remaining = list(range(len(items)))
    vectors = []
    boxes = [{name: tuple(Fraction(value) for value in item['box'][name]) for name in names}
             for item in items]
    while remaining:
        best = [remaining[0]]
        for name in names:
            groups = {}
            for index in remaining:
                key = tuple(boxes[index][other] for other in names if other != name)
                groups.setdefault(key, []).append(index)
            for group in groups.values():
                if len(group) > len(best):
                    best = group
        rows = []
        for name in names:
            intervals = sorted({boxes[index][name] for index in best})
            rows.append(sp.latex(sp.Symbol(name)) + r' \in ' +
                        r',\quad '.join(_interval(bounds) for bounds in intervals))
        vectors.append(r'\begin{bmatrix}' + r' \\ '.join(rows) + r'\end{bmatrix}')
        selected = set(best)
        remaining = [index for index in remaining if index not in selected]
    return [('X' if len(vectors) == 1 else 'X_{'+str(i)+'}') + ' = ' + vector
            for i, vector in enumerate(vectors, 1)]


def render_vector_results(result):
    if result.get('equation_semantics') == 'simultaneous':
        from UI.simultaneous_results import render_simultaneous_results
        render_simultaneous_results(result, key='simultaneous_details')
        return
    if result.get('region_kind')=='nominal_path':
        render_path_region(result)
        return
    if result['mode'] == 'coupled_boundary_roots':
        st.subheader('Verified root enclosures')
        st.caption('Initial input domain D from the UI (before contraction or subdivision):')
        for vector in interval_vector_latex([{'box': result['initial_box']}], result['variables']):
            st.latex(vector.replace('X =', 'D =', 1))
        st.caption('All displayed equations must equal zero simultaneously.')
        if result.get('jacobian_shape'):
            m, n = result['jacobian_shape']
            st.caption(f'm = {m} equations · n = {n} unknowns · Jacobian {m} × {n} · {result["system_type"]} system')
        if result.get('system_type') == 'underdetermined':
            st.caption('Roots may form curves or surfaces. A verified patch gives one dependent-variable root '
                       'for each parameter value; the entire displayed rectangle is not a set of zeros.')
            st.caption('Patch bounds below are contracted root enclosures, not replacement input domains. '
                       'For sin(x) − p = 0, roots require p ∈ [−1, 1], even when the input domain for p is larger.')
        elif result.get('system_type') == 'overdetermined':
            st.caption('All equations are retained. A square subsystem contracts the search; '
                       'a common root requires an exact compatibility certificate.')
        if result['equations']:
            st.latex(r'F(X) = \begin{bmatrix}' + r' \\ '.join(
                sp.latex(sp.sympify(eq)) for eq in result['equations']) + r'\end{bmatrix} = 0')
        else:
            st.caption('No equations were resolved before the search stopped.')
            if result.get('reason'):
                st.caption(result['reason'])
        proved = [item for item in result['certified_boxes']
                  if item.get('root_verified') is True and item.get('existence_certificate')]
        if result['status'] == 'NO_ROOT':
            st.info(result['reason'])
        elif not proved:
            st.info('No root enclosure was verified within the current domain and search limits.')
        elif result.get('search_complete'):
            st.success(f'{len(proved)} verified root enclosure(s).')
        if not result.get('search_complete'):
            st.warning('The search is incomplete; additional roots may exist. Only verified enclosures are shown.')
        if any(item.get('status') == 'VERIFIED_PATCH' for item in proved):
            for index, item in enumerate(proved, 1):
                st.write(f'Solution patch {index}')
                st.caption('Dependent variables: ' + ', '.join(item.get('dependent_variables', [])) +
                           ' · Parameters: ' + ', '.join(item.get('parameter_variables', [])))
                for vector in interval_vector_latex([item], result['variables']):
                    st.latex(vector)
        else:
            for vector in interval_vector_latex(proved, result['variables']):
                st.latex(vector)
        return
    if result['mode'] == 'vector_interval_candidates':
        if result.get('root_semantics') == 'simultaneous_common_zeros':
            st.caption('These candidates exclude simultaneous common roots only. Other individual critical boundaries can remain; only Verify determines definedness, smoothness and nominal-path agreement.')
        if result.get('candidate_source') == 'final_boundary_hull':
            st.caption('Candidates are formed from the single final boundary matrix in Step 4.')
            hull = result.get('final_boundary_matrix')
            if hull is not None:
                for vector in interval_vector_latex([{'box': hull}], result['variables']):
                    st.latex(vector.replace('X =', r'X_{\mathrm{final}} =', 1))
            if hull is not None and not result.get('nominal_point_in_candidates') and result.get('complete'):
                st.info('The nominal input is inside the expanded final boundary matrix and is absent from the candidates. Verify checks the remaining boxes.')
        st.subheader('Continuously differentiable region' if result.get('c1_certified')
                     else 'Candidate input intervals after ε exclusion')
        st.caption('A union of joint boxes within the initial domain. ' +
                   ('The search starts from a conservative box around the nominal inputs.'
                    if result.get('selection') == 'nominal_box' else 'All retained boxes are shown.'))
        st.caption('ε = ' + result['epsilon'] + ' input units. ' +
                   ('Displayed boxes are certified C1 on the recorded path; Verify supplies an independent check.'
                    if result.get('c1_certified') else 'Verify reports definedness, smoothness and nominal-path agreement separately.'))
        if result.get('unresolved_boxes'):
            if result.get('region_kind') == 'epsilon_candidates':
                st.warning('Boundary-root coverage is incomplete. Complete Step 4 before forming candidates.'
                           if not result.get('newton_coverage_complete') else
                           'Candidate formation is incomplete. Increase the time allowance and retry Step 5; no candidates were retained.')
            else:
                st.warning('Some boxes could not be proved continuously differentiable and are retained as unresolved.')
        if result.get('candidate_source') == 'final_boundary_hull':
            for i, item in enumerate(result['candidate_boxes'], 1):
                for vector in interval_vector_latex([item], result['variables']):
                    st.latex(vector.replace('X =', 'C_{' + str(i) + '} =', 1))
        else:
            for vector in interval_vector_latex(result['candidate_boxes'], result['variables']):
                st.latex(vector)
        _box_table(result['candidate_boxes'], result['variables'], alt='Candidate input interval boxes')
        if result.get('unresolved_boxes'):
            with st.expander('Unresolved region boxes'):
                _box_table(result['unresolved_boxes'], result['variables'], alt='Region boxes without a C1 certificate')
        with st.expander('Excluded ε neighborhoods'):
            _box_table([dict(box=box, status='EXCLUDED') for box in result.get('excluded_neighborhoods', [])],
                       result['variables'], alt='Excluded boundary neighborhoods')
        if not result['candidate_boxes']:
            st.info(result.get('reason') or ('No candidate input box was formed. '
                    'Inspect unresolved boxes or refine the domain/search settings.' if result.get('unresolved_boxes')
                    else 'No interval box remains after ε exclusion.'))
        return
    if result['mode'] == 'vector_boundary_roots':
        st.subheader('Critical boundary enclosures')
        st.caption('Each equation defines a separate boundary. Interval boxes cover their union; '
                   'they do not certify isolated roots or differentiability.')
        for i, vector in enumerate(result['root_vectors'], 1):
            st.caption('Coverage status: ' + vector.get('status', 'UNRESOLVED') + '. This is a conservative boundary enclosure, not an existence certificate.')
            st.caption('Boundary equation: ' + vector['equation'] + ' = 0')
            root_variables = vector.get('root_variables', result['variables'])
            rows, has_interval = [], False
            for name in root_variables:
                bounds = vector['box'][name]
                if Fraction(bounds[0]) == Fraction(bounds[1]):
                    rows.append(sp.latex(sp.Symbol(name)) + ' = ' + sp.latex(sp.Rational(bounds[0])))
                else:
                    rows.append(sp.latex(sp.Symbol(name)) + r' \in ' + _interval(bounds))
                    has_interval = True
            if rows:
                st.latex(r'B_{' + str(i) + r'} = \begin{bmatrix}' + r' \\ '.join(rows) + r'\end{bmatrix}')
            else:
                st.caption('This boundary does not isolate a root in any input.')
            if has_interval:
                st.caption('This box encloses a possible boundary surface; not every point in the box is a zero.')
            if vector.get('free_variables'):
                st.caption('Unrestricted inputs: ' + ', '.join(vector['free_variables']) +
                           '. These are not root coordinates; their domains are unchanged.')
        if result.get('incomplete'):
            st.warning('Boundary coverage is incomplete. Possible boundaries remain unresolved; the region search independently proves every retained box.')
        elif not result['root_vectors']:
            st.info('No critical boundaries were found in the completed searches.' if not result.get('incomplete') else 'No boundary enclosures were resolved before the search stopped.')
        return
    st.subheader('N-dimensional interval box')
    st.caption(result['scope'])
    if 'interval_box_matrix' in result:
        dimension = result['dimension']
        st.write(f'{dimension} inputs · Box status: {result["interval_box_status"]}')
        st.latex(r'X = \begin{bmatrix}' + r' \\ '.join(
            _interval(bounds) for bounds in result['interval_box_matrix']) + r'\end{bmatrix}')
        st.dataframe([{'Input': name, 'Interval': _interval(result['interval_box'][name])}
                      for name in result['variables']], hide_index=True, width='stretch',
                     alt='N-dimensional interval box in input order')
        st.subheader('Interval Jacobian matrix')
        st.caption('Rows are critical boundary functions; columns are input variables. '
                   'Unresolved entries do not carry a derivative bound.')
        rows = [{'Boundary': f'g[{i+1}]', **{name: _interval(row[j])
                 for j, name in enumerate(result['variables'])}}
                for i, row in enumerate(result['jacobian_matrix'])]
        if rows:
            st.dataframe(rows, hide_index=True, width='stretch', alt='Interval Jacobian over the complete input domain')
        else:
            st.info('No critical boundary equations were recorded; the interval Jacobian has zero rows.')
    if result.get('equations'):
        with st.expander('Critical boundary function vector'):
            st.write({f'g[{i+1}] = 0': value for i, value in enumerate(result['equations'])})
    if result['search_complete']:
        st.success('The search completed within the requested domain.')
    else:
        st.warning('Partial results: unresolved boxes remain. These boxes are not certified.')
    for label, key in [('Certified boxes', 'certified_boxes'),
                       ('Excluded boundary boxes', 'excluded_boxes'),
                       ('Unresolved boxes', 'unresolved_boxes')]:
        entries = result.get(key, [])
        st.write(f'{label}: {len(entries)}')
        if entries:
            rows = [{**{name: _interval(bounds) for name, bounds in item['box'].items()},
                     'Reason': item.get('reason', '')} for item in entries]
            st.dataframe(rows, hide_index=True, width='stretch', alt=label)
    with st.expander('Vector Newton calculation details'):
        st.json({key: value for key, value in result.items() if key != 'certified_boxes'})
