"""UI sidebar with inputs grouped by workflow action."""
import hashlib
import io
import tokenize

import streamlit as st

from PythonToComputationGraph import extract_input_parameters
from PythonToComputationGraph.input_parser import select_analysis_function, infer_function_call_inputs
from UI.workflow import VERIFICATION_AVAILABLE
from ExecutionTracing.analysis_limits import (
    NEWTON_SEARCH_SECONDS, NEWTON_SEARCH_SUBDIVISIONS,
    NEWTON_SEARCH_ITERATIONS, NEWTON_SEARCH_SWEEPS,
)

NEWTON_BEFORE_INTERVALS = True
NEWTON_BOUNDARIES_ONLY = True
MINIMAL_UI_TEXT = True
VERIFY_COORDINATE_INTERVALS = True
VECTOR_NEWTON_UI = True
JOINT_BOX_WORKFLOW = True
JOINT_BOX_WORKFLOW_VERSION = 11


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
        st.subheader('Nominal inputs')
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
        if st.checkbox('Use separate intervals for each input', key=f'separate_domains:{scope}') is True:
            for name in nominal:
                lo = st.text_input(f'D[{name}] lower', value=lower, key=f'domain_lower:{scope}:{name}')
                hi = st.text_input(f'D[{name}] upper', value=upper, key=f'domain_upper:{scope}:{name}')
                input_domains[name] = (lo, hi)

        st.divider()
        st.subheader('4. Apply Interval Newton Method')
        differentiation_method = st.selectbox('Derivative method',
            ['Symbolic Differentiation', 'Forward Mode AD', 'Reverse Mode AD'], key='differentiation_method')
        st.caption('Solve all extracted critical and branch equations simultaneously as F = 0. All input intervals vary together.')

        newton_tolerance = 1e-8
        newton_iterations = NEWTON_SEARCH_ITERATIONS
        newton_precision = 80
        newton_tolerance = st.number_input('Stopping tolerance \u03c4', min_value=1e-15, value=1e-8,
            format='%.12g', key='newton_tolerance',
            help='Stop at max coordinate interval width <= tau. Default: 1e-8. Small width alone does not certify a root.')
        st.number_input('Root enclosure decimal places', min_value=1, max_value=80,
            value=6, step=1, key='root_display_decimals',
            help='Display precision only. Bounds are rounded outward; exact enclosures and the stopping tolerance are unchanged.')
        with st.expander('Search settings'):
            newton_precision = st.number_input('Precision limit (decimal grid places)',
                min_value=80, max_value=4096, value=80, step=16, key='newton_precision',
                help='The validated elementary backend uses up to 80 grid places. Exact rational operations stay exact; higher P permits finer outward grids, not adaptive transcendental precision.')
            newton_iterations = st.number_input('Maximum Newton iterations per box',
                min_value=1, value=NEWTON_SEARCH_ITERATIONS, step=1, key='newton_iterations')
            newton_sweeps = st.number_input('Maximum Gauss–Seidel sweeps',
                min_value=1, value=NEWTON_SEARCH_SWEEPS, step=1, key='newton_sweeps')
            newton_rho = st.number_input('Contraction factor ρ', min_value=0.01, max_value=0.99,
                value=0.5, step=0.05, key='newton_rho',
                help='Continue contraction when the new widest width is at most ρ times the previous width; otherwise bisect.')
            newton_subdivisions = st.number_input('Maximum box subdivisions',
                min_value=0, value=NEWTON_SEARCH_SUBDIVISIONS, step=64, key='newton_subdivisions',
                help='The boundary search uses this subdivision cap. Region certification also uses this cap.')
            newton_seconds = st.number_input('Total search time (seconds)',
                min_value=1, value=NEWTON_SEARCH_SECONDS, step=10, key='newton_seconds',
                help='The full allowance is used for critical/branch boundary coverage. '
                     'The region button uses this allowance to prove defined outputs, C1 smoothness and the nominal path.')
        newton_requested = st.button(
            'Apply Interval Newton Method', key='apply_interval_newton',
            icon=':material/functions:', width='stretch',
            disabled=not VERIFICATION_AVAILABLE or st.session_state.get('critical_operations') is None,
            help='Certify common roots of every extracted equation; unresolved possible-root boxes are preserved.')

        st.divider()
        st.subheader('5. Form candidate input intervals')
        st.caption('Use each root enclosure from the Step 4 table. Leave an epsilon margin around each enclosure and retain the remaining input boxes for Verify.')
        interval_epsilon = st.number_input('Boundary exclusion ε (input units)',
            min_value=1e-12, value=0.1, format='%.12g', key='interval_epsilon',
            help='Expand each root enclosure by ε on both sides in each input coordinate.')

        intervals_requested = st.button(
            'Form Candidate Input Intervals', key='find_differentiable_intervals',
            icon=':material/linear_scale:', width='stretch',
            disabled=not VERIFICATION_AVAILABLE or not (st.session_state.get('trust_region_result') or {}).get('boundary_coverage_results'),
            help='Use the final combined Newton boundary matrix to form candidates outside its epsilon margin. Candidates require verification.')

        st.divider()
        st.subheader('6. Independent verification')
        verify_requested = st.button(
            'Verify', key='verify_intervals', icon=':material/check_circle:',
            width='stretch', disabled=not VERIFICATION_AVAILABLE or not ((st.session_state.get('trust_region_result') or {}).get('safe_region_results') or {}).get('candidate_boxes'),
            help='Independently recheck defined outputs, C1 smoothness and nominal-path agreement for every retained joint box.')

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
        request['newton_precision'] = newton_precision
        request['newton_sweeps'] = newton_sweeps
        request['newton_rho'] = newton_rho

    return request, build_requested, execute_requested, identify_requested, False, newton_requested

