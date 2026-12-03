"""UI sidebar with inputs grouped by workflow action."""
import hashlib
import io
import tokenize

import streamlit as st

from PythonToComputationGraph import extract_input_parameters
from PythonToComputationGraph.input_parser import select_analysis_function, infer_function_call_inputs
from UI.workflow import VERIFICATION_AVAILABLE

NEWTON_BEFORE_INTERVALS = True
NEWTON_BOUNDARIES_ONLY = True
MINIMAL_UI_TEXT = True
VERIFY_COORDINATE_INTERVALS = True


def render_file_upload(on_change=None) -> str:
    """Load an uploaded file before the main-body source editor is rendered."""
    st.session_state.setdefault('input_source', '')
    st.session_state.setdefault('loaded_file', None)

    with st.sidebar:
        st.header('Input file', divider=True)
        upload = st.file_uploader('Python file', type=['py'], max_upload_size=1, key='python_file',
                                  on_change=on_change)
        if upload is not None:
            raw = upload.getvalue()
            file_digest = hashlib.sha256(raw).hexdigest()
            if st.session_state.loaded_file != file_digest:
                try:
                    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
                    st.session_state.input_source = raw.decode(encoding)
                    st.session_state.loaded_file = file_digest
                except (SyntaxError, UnicodeError, LookupError) as error:
                    st.error(f'Cannot read this Python file: {error}')
                    st.stop()

        filename = upload.name if upload else 'pasted_program.py'
    return filename


def render_left_side_panel(source: str, filename: str) -> tuple[dict, bool, bool, bool, bool, bool]:
    """Group each action with its inputs in workflow order."""
    with st.sidebar:
        if not source.strip():
            st.info('Upload a Python file or paste its source to generate nominal input fields.')
            st.stop()
        try:
            functions, script_inputs = extract_input_parameters(source)
            selected = select_analysis_function(source, functions)
        except (SyntaxError, ValueError, RecursionError) as error:
            st.error(f'Cannot discover inputs: {error}')
            st.stop()

        if not functions and not script_inputs:
            st.error('No functions or top-level numeric assignments found. Define a function with named inputs.')
            st.stop()
        is_script = selected is None
        if not is_script and functions[selected]['variadic']:
            st.error('Choose a function with explicit named parameters; *args and **kwargs cannot define a fixed input vector.')
            st.stop()
        parameters = dict(script_inputs if is_script else functions[selected]['inputs'])
        inferred={} if is_script else infer_function_call_inputs(source,selected)
        parameters.update(inferred)

        st.subheader('Computation graph')
        build_requested = st.button(
            'Build computation graph', type='primary',
            icon=':material/account_tree:', key='prepare', width='stretch',
        )

        st.divider()
        st.subheader('Nominal inputs m')
        if inferred:
            pass
        if is_script:
            selected_inputs = st.multiselect('Input variables', list(parameters), default=list(parameters), key='script_variables')
            parameters = {k:parameters[k] for k in selected_inputs}
        elif not parameters:
            st.info('This function has no parameters; its nominal input vector is empty.')

        # Scope widget identity to source and entry point, preventing values from an old
        # file with the same variable names from silently becoming new nominal inputs.
        scope = hashlib.sha256((source+'\0call-inputs-v1\0'+(selected or 'script')).encode()).hexdigest()[:20]
        nominal = {}
        for name, default in parameters.items():
            nominal[name] = st.number_input(f'm[{name}]', value=default, format='%.10g', key=f'm:{scope}:{name}',
                                             placeholder='Enter a nominal value')

        execute_requested = st.button('Execute Nominal Path', key='execute_nominal_path',
                                      icon=':material/play_arrow:', width='stretch')

        identify_requested = st.button('Identify Critical Operations', key='identify_critical',
                                       icon=':material/search:', width='stretch')

        st.divider()
        st.subheader('Input domain D')
        lower = st.text_input('D lower', value='-100', key=f'domain_lower:{scope}')
        upper = st.text_input('D upper', value='100', key=f'domain_upper:{scope}')
        input_domains = {name: (lower, upper) for name in nominal}

        st.divider()
        st.subheader('Interval trust region')
        differentiation_method = st.selectbox(
            'Derivative method', ['Forward Mode AD', 'Reverse Mode AD', 'Symbolic Differentiation'],
            key='differentiation_method')

        newton_tolerance = 1e-8
        newton_iterations = 1000
        with st.expander('Search settings'):
            newton_subdivisions = st.number_input('Maximum subdivisions per boundary',
                min_value=0, max_value=10000, value=10000, step=64, key='newton_subdivisions',
                help='Split unresolved search intervals to isolate multiple roots within D. Unfinished portions are reported explicitly.')
            newton_seconds = st.number_input('Time limit per boundary (seconds)',
                min_value=1, max_value=3600, value=3600, step=10, key='newton_seconds',
                help='Independent time limit for each input and boundary search. The first reached stopping condition applies.')
        newton_requested = st.button(
            'Apply Interval Newton Method', key='apply_interval_newton',
            icon=':material/functions:', width='stretch',
            disabled=not VERIFICATION_AVAILABLE,
            help='Use the selected derivative method to solve each critical boundary equation on X₀ = [D lower, D upper] using midpoint Interval Newton.')

        interval_epsilon = st.number_input(
            'Boundary exclusion ε (input units)', min_value=1e-15, value=1e-6,
            format='%.12g', key='interval_epsilon',
            help='Margin around verified root enclosures, used when forming candidate input intervals.')

        intervals_requested = st.button(
            'Find Cont. Differentiable Interval', key='find_differentiable_intervals',
            icon=':material/linear_scale:', width='stretch',
            disabled=not VERIFICATION_AVAILABLE,
            help='Use the Interval Newton roots to exclude boundary enclosures by ε, then display the remaining intervals within D.')

        verify_requested = st.button(
            'Verify', key='verify_intervals', icon=':material/check_circle:',
            width='stretch', disabled=not VERIFICATION_AVAILABLE,
            help='Check every candidate interval with rigorous bounds. Other inputs stay nominal; joint combinations are not certified.')

        request = {'python_file': filename,
                   'source':source, 'entry_point': None if is_script else selected,
                   'mode':'script' if is_script else 'function',
                   'm':nominal,
                   'input_domains':input_domains, 'interval_epsilon':interval_epsilon,
                   'intervals_requested':intervals_requested,
                   'verify_requested':verify_requested,
                   'differentiation_method':differentiation_method,
                   'newton_tolerance':newton_tolerance, 'newton_iterations':newton_iterations,
                   'newton_subdivisions':newton_subdivisions, 'newton_seconds':newton_seconds}

    return request, build_requested, execute_requested, identify_requested, False, newton_requested

