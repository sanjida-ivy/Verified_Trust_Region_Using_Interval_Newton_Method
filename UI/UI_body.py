"""Main Streamlit body: source editor, graph actions, and displayed results."""
import PythonToComputationGraph as graph_provider
import hashlib
import json
import math
import importlib
import inspect

import streamlit as st
from UI import workflow as workflow_manager
from UI import execution_errors
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SUBDIVISIONS, MAX_SAMPLES
from UI import verification_backend
from UI import verification_view

render_interval_verification = importlib.reload(verification_view).render_interval_verification

verification_backend = importlib.reload(verification_backend)
verify_candidate_intervals = verification_backend.load_verifier(st.session_state)
if st.session_state.get('analysis_limits_profile') != 'high-v1':
    st.session_state['newton_seconds'] = ANALYSIS_SECONDS
    st.session_state['newton_subdivisions'] = MAX_SUBDIVISIONS
    st.session_state['analysis_limits_profile'] = 'high-v1'
    importlib.reload(importlib.import_module('UI.LeftSidePanel'))

# This script runs through runpy on Streamlit reruns, while imported modules
# can survive from an older app version. Refresh this stateless UI helper.
execution_errors = importlib.reload(execution_errors)
clean_sidebar = importlib.import_module('UI.LeftSidePanel')
if not getattr(clean_sidebar, 'MINIMAL_UI_TEXT', False):
    for module_name in ('UI.LeftSidePanel', 'UI.newton_results', 'UI.boundary_plot'):
        importlib.reload(importlib.import_module(module_name))
compact_results = importlib.import_module('UI.newton_results')
if not getattr(compact_results, 'ROOT_INTERVALS_ONLY', False):
    importlib.reload(compact_results)
selectable_plot = importlib.import_module('UI.boundary_plot')
if not getattr(selectable_plot, 'VISIBLE_CRITICAL_POINTS', False):
    importlib.reload(selectable_plot)
if not getattr(compact_results, 'COMPACT_ROOT_VIEW', False):
    for module_name in ('UI.newton_results', 'UI.boundary_plot', 'UI.LeftSidePanel'):
        importlib.reload(importlib.import_module(module_name))
isolation_solver = importlib.import_module('Apply_Interval_Newton_Method.interval_newton')
if not getattr(isolation_solver, 'INTERVAL_AD_BACKENDS', False):
    importlib.reload(isolation_solver)
    for module_name in ('Apply_Interval_Newton_Method.root_isolation',
                        'Apply_Interval_Newton_Method.verification',
                        'Apply_Interval_Newton_Method', 'UI.LeftSidePanel', 'UI.newton_results',
                        'UI.boundary_plot', 'Find_Cont_Diff_Interval.differentiable_interval'):
        importlib.reload(importlib.import_module(module_name))
solver_module = importlib.import_module('Apply_Interval_Newton_Method.interval_newton')
if not getattr(solver_module, 'SELECTED_ROOT_VARIABLE', False):
    importlib.reload(solver_module)
    for module_name in ('Apply_Interval_Newton_Method', 'UI.LeftSidePanel',
                        'UI.newton_results', 'UI.boundary_plot',
                        'Find_Cont_Diff_Interval.differentiable_interval'):
        importlib.reload(importlib.import_module(module_name))
detector_module = importlib.import_module('CriticalOperationDetection.critical_detector')
if getattr(detector_module, 'BOUNDARY_EQUATION_SCHEMA', 0) < 4:
    importlib.reload(importlib.import_module('CriticalOperationDetection.symbolic_expression'))
    importlib.reload(importlib.import_module('CriticalOperationDetection.resolved_boundaries'))
    importlib.reload(detector_module)
    importlib.reload(importlib.import_module('CriticalOperationDetection'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.verification'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.interval_newton'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method'))
    importlib.reload(workflow_manager)
from UI import LeftSidePanel as sidebar_module
if not getattr(sidebar_module, 'VERIFY_COORDINATE_INTERVALS', False):
    importlib.reload(sidebar_module)
from UI.LeftSidePanel import render_file_upload, render_left_side_panel
from UI import boundary_plot as plot_module
if not getattr(plot_module, 'NEWTON_ROOT_PLOTS', False):
    importlib.reload(plot_module)
# Streamlit reruns this file through runpy but retains imported packages.
# Refresh both the implementation and package export when upgrading a live app.
from UI import newton_backend
newton_backend = importlib.reload(newton_backend)
apply_interval_newton = newton_backend.load_newton_backend()
interval_module = importlib.import_module('Find_Cont_Diff_Interval.differentiable_interval')
if not getattr(interval_module, 'PARTIAL_PARAMETER_CANDIDATES', False):
    importlib.reload(interval_module)
candidates_from_newton = interval_module.candidates_from_newton
from UI import newton_results as results_module
if (not getattr(results_module, 'SYSTEMATIC_ROOT_RESULTS', False)
        or not getattr(results_module, 'LOCAL_COVERAGE_RESULTS', False)):
    importlib.reload(results_module)
from UI.newton_results import render_newton_results
from UI.graph_viewer import render_graph
from UI.loop_graph import find_loops, loop_title, iteration_records, iteration_overlay, loop_graph_to_dot
from PythonToComputationGraph import (
    GraphConstructionError, computation_graph_to_dot,
)


def build_program_computation_graph(source, input_names, entry_point):
    return graph_provider.build_program_graph(source, input_names, entry_point)


def clear_built_graph():
    """Require a new explicit build after changing the source or request."""
    for key in ('prepared_request', 'prepared_digest', 'graph_build_digest',
                'computation_graph', 'nominal_graph', 'execution_overlay', 'nominal_execution_trace',
                'critical_operations', 'trust_region_result', 'operation_regions', 'nominal_digest',
                'failed_operation', 'failed_critical_ids'):
        st.session_state[key] = None


st.session_state.setdefault('prepared_request', None)
st.session_state.setdefault('prepared_digest', None)
st.session_state.setdefault('graph_build_digest', None)
st.session_state.setdefault('computation_graph', None)
st.session_state.setdefault('nominal_graph', None)
st.session_state.setdefault('execution_overlay', None)
st.session_state.setdefault('critical_operations', None)
st.session_state.setdefault('trust_region_result', None)
st.session_state.setdefault('operation_regions', None)
st.session_state.setdefault('failed_operation', None)
st.session_state.setdefault('failed_critical_ids', None)
if not workflow_manager.VERIFICATION_AVAILABLE:
    st.session_state.trust_region_result = None
    st.session_state.operation_regions = None

st.title('Python to computation graph')
filename = render_file_upload(on_change=clear_built_graph)
with st.expander('Python source', expanded=not bool(st.session_state.get('input_source', '').strip())):
    source = st.text_area('Python source', key='input_source', height=300,
                          help='Loaded from your file. You can also paste or edit Python here.',
                          on_change=clear_built_graph)
request, build_requested, execute_requested, identify_requested, find_requested, newton_requested = render_left_side_panel(source, filename)
source = request['source']
nominal = request['m']

digest = hashlib.sha256(json.dumps({'source': source, 'entry_point': request['entry_point'], 'input_names': sorted(nominal), 'graph_schema': 'stored-operation-internals-v1'},
                                  sort_keys=True).encode()).hexdigest()
if st.session_state.graph_build_digest != digest:
    clear_built_graph()
nominal_digest = hashlib.sha256(json.dumps(nominal, sort_keys=True).encode()).hexdigest()
if st.session_state.get('nominal_digest') != nominal_digest:
    for key in ('nominal_graph', 'nominal_execution_trace', 'execution_overlay',
                'critical_operations', 'trust_region_result', 'operation_regions',
                'failed_operation', 'failed_critical_ids'):
        st.session_state[key] = None
    st.session_state['nominal_digest'] = nominal_digest
if st.session_state.graph_build_digest == digest:
    st.session_state.prepared_request = request
# Verification settings invalidate results without rebuilding either graph.
verification_request = {key: value for key, value in request.items() if key not in ('intervals_requested', 'verify_requested', 'interval_epsilon')}
verification_digest = hashlib.sha256(json.dumps({'request': verification_request, 'search_geometry': 'local_parameter_coverage_v1'}, sort_keys=True).encode()).hexdigest()
if st.session_state.get('verification_digest') != verification_digest:
    st.session_state.trust_region_result = None
    st.session_state.operation_regions = None
st.session_state['verification_digest'] = verification_digest
# The exclusion margin changes candidates, not the boundary-root calculation.
if st.session_state.get('interval_exclusion_epsilon') != request['interval_epsilon']:
    if st.session_state.trust_region_result is not None:
        st.session_state.trust_region_result.pop('safe_region_results', None)
        st.session_state.trust_region_result.pop('interval_verification', None)
    st.session_state.operation_regions = None
st.session_state['interval_exclusion_epsilon'] = request['interval_epsilon']
# Derivative selection changes verification, but does not invalidate the traced graph.
if (st.session_state.trust_region_result is not None and
        st.session_state.trust_region_result.get('differentiation_method') != request['differentiation_method']):
    st.session_state.trust_region_result = None
    st.session_state.operation_regions = None
if build_requested:
    clear_built_graph()
    try:
        with st.spinner('Constructing the program graph…'):
            graph = build_program_computation_graph(source, nominal, request['entry_point'])
            print(json.dumps(graph, indent=2), flush=True)
        st.session_state.prepared_request = request
        st.session_state.prepared_digest = digest
        st.session_state.computation_graph = graph
        st.session_state.graph_build_digest = digest
        st.session_state.nominal_digest = nominal_digest
    except (GraphConstructionError, ValueError, SyntaxError, RecursionError) as error:
        st.error(f'Cannot build computation graph: {error}')

prepared = st.session_state.prepared_request
if execute_requested:
    st.session_state.failed_operation = None
    st.session_state.failed_critical_ids = None
    st.session_state.trust_region_result = None
    st.session_state.operation_regions = None
    st.session_state.critical_operations = None
    st.session_state.execution_overlay = None
    st.session_state.nominal_graph = None
    st.session_state.nominal_execution_trace = None
    if prepared is None or st.session_state.prepared_digest != digest:
        st.error('Build the graph for the current inputs before executing its nominal path.')
    else:
        try:
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in nominal.values()):
                raise ValueError('Enter finite nominal values for every input.')
            workflow_manager.validate_domains(nominal, request['input_domains'])
            with st.spinner('Executing and highlighting the nominal path…'):
                execution = workflow_manager.get_execution_path(
                    source, nominal, request['entry_point'], graph=st.session_state.computation_graph)
            st.session_state.execution_overlay = execution['execution_overlay']
            st.session_state.nominal_execution_trace = execution['execution_trace']
            st.session_state.nominal_graph = execution['nominal_graph']
        except (ValueError, SyntaxError, RecursionError) as error:
            st.session_state.failed_operation = execution_errors.failed_operation_details(error)
            st.session_state.failed_critical_ids = execution_errors.failed_operation_node_ids(
                st.session_state.computation_graph, st.session_state.failed_operation)
            st.session_state.execution_overlay = execution_errors.failed_execution_overlay(
                st.session_state.computation_graph, st.session_state.failed_operation)
            import logging
            logging.getLogger(__name__).exception('Nominal execution diagnostic')
            st.error(execution_errors.execution_error_message(error))
if identify_requested:
    st.session_state.trust_region_result = None
    st.session_state.operation_regions = None
    st.session_state.critical_operations = None
    if prepared is None or st.session_state.prepared_digest != digest:
        st.error('Build the graph and execute the nominal path for the current inputs first.')
    elif st.session_state.failed_operation is not None:
        st.session_state.failed_critical_ids = execution_errors.failed_operation_node_ids(
            st.session_state.computation_graph, st.session_state.failed_operation)
        st.session_state.critical_operations = []
    elif st.session_state.execution_overlay is None:
        st.error('Build the graph and execute the nominal path for the current inputs first.')
    else:
        try:
            st.session_state.critical_operations = workflow_manager.find_critical_operations(
                st.session_state.nominal_graph, st.session_state.nominal_execution_trace)
        except (ValueError, KeyError, TypeError) as error:
            st.error(f'Cannot identify critical operations: {error}')
if newton_requested or request.get('intervals_requested', False):
    st.session_state.operation_regions = None
    if (prepared is None or st.session_state.prepared_digest != digest
            or st.session_state.critical_operations is None or st.session_state.nominal_graph is None):
        st.error('Build and identify critical operations for the current inputs first.')
    else:
        try:
            workflow_manager.validate_domains(nominal, request['input_domains'])
            if request.get('intervals_requested', False):
                verification = st.session_state.trust_region_result
                if verification:
                    verification.pop('interval_verification', None)
                if not verification or verification.get('newton_results', {}).get('mode') != 'boundary_roots':
                    raise ValueError('Click Apply Interval Newton Method for the current inputs and D first.')
                candidates = candidates_from_newton(verification['newton_results'],
                    request['input_domains'], request['interval_epsilon'])
                for name, group in candidates.items():
                    for item in group['intervals']:
                        item['contains_nominal'] = item['lower'] <= nominal[name] <= item['upper']
                verification['safe_region_results'] = {
                    'mode': 'differentiable_intervals',
                    'verified_intervals': candidates,
                    'root_exclusion_epsilon': request['interval_epsilon'],
                    'scope': 'Coordinate intervals from root exclusions; other inputs fixed nominal.',
                }
            if newton_requested:
                if st.session_state.trust_region_result is None:
                    st.session_state.trust_region_result = {}
                st.session_state.trust_region_result.pop('safe_region_results', None)
                st.session_state.trust_region_result.pop('interval_verification', None)
                with st.spinner('Solving critical boundary equations on D using Interval Newton…'):
                    newton_result = apply_interval_newton(
                        st.session_state.critical_operations, st.session_state.nominal_graph,
                        request['input_domains'],
                        epsilon=request['interval_epsilon'],
                        tolerance=request['newton_tolerance'],
                        max_iterations=request['newton_iterations'], roots_only=True,
                        max_subdivisions=request.get('newton_subdivisions', 256),
                        differentiation_method=request['differentiation_method'],
                        max_seconds=request.get('newton_seconds', 60),
                        )
                    st.session_state.trust_region_result['newton_results'] = newton_result
                    st.session_state.trust_region_result['differentiation_method'] = request['differentiation_method']
            st.session_state.operation_regions = {
                'operation_regions': st.session_state.trust_region_result.get('operation_regions', [])}
        except ValueError as error:
            st.error(str(error))
if request.get('verify_requested', False):
    result = st.session_state.trust_region_result
    if not result or 'safe_region_results' not in result or st.session_state.nominal_graph is None:
        st.error('Find Cont. Differentiable Interval for the current inputs first.')
    else:
        with st.spinner('Checking every candidate interval…'):
            result['interval_verification'] = verify_candidate_intervals(
                st.session_state.nominal_graph, result['safe_region_results']['verified_intervals'],
                seconds=ANALYSIS_SECONDS, max_samples=MAX_SAMPLES,
                max_subdivisions=MAX_SUBDIVISIONS)

if (prepared is not None and st.session_state.graph_build_digest == digest
        and st.session_state.computation_graph is not None):
    if st.session_state.prepared_digest != digest:
        st.info('Inputs changed. Build the computation graph again.')
    else:
        root_view = (st.session_state.trust_region_result or {}).get('newton_results', {}).get('mode') == 'boundary_roots'
        if not root_view:
            graph = st.session_state.computation_graph
            overlay = st.session_state.execution_overlay
            critical = st.session_state.critical_operations
            mapping = overlay.get('runtime_to_program', {}) if overlay else {}
            from PythonToComputationGraph import graph_renderer
            # Streamlit can retain a module imported before a code update.
            if (not getattr(graph_renderer, 'COMPOSED_INTERNAL_OPERATIONS', False)
                    or not getattr(graph_renderer, 'FAILED_EXECUTION_PATHS', False)
                    or not getattr(graph_renderer, 'INACTIVE_FAILED_RESULTS', False)):
                graph_renderer = importlib.reload(graph_renderer)
            if not getattr(graph_renderer, 'STORED_OPERATION_INTERNALS', False):
                graph_renderer = importlib.reload(graph_renderer)
            critical_ids = graph_renderer.potential_critical_node_ids(critical or [], mapping)
            critical_ids.update(st.session_state.failed_critical_ids or ())
            st.subheader('Computation graph')
            internal_tab, visual_tab = st.tabs([
                'Internal computation graph', 'Computation graph'])
            with internal_tab:
                render_graph(computation_graph_to_dot(graph, simplified=False, execution_overlay=overlay, critical_node_ids=critical_ids),
                                  key='internal_graph_viewer',
                                  alt='Internal program graph including inactive branches')
            with visual_tab:
                loops = find_loops(graph)
                visual_overlay = overlay
                if loops:
                    loop_by_line = {loop.lineno: loop for loop in loops}
                    expanded = st.multiselect('Expand loop bodies', list(loop_by_line),
                        default=list(loop_by_line),
                        format_func=lambda line: loop_title(loop_by_line[line]),
                        key='expanded_loop_operations_' + digest)
                    records = iteration_records(st.session_state.get('nominal_execution_trace') or [])
                    if records:
                        choice = st.selectbox('Nominal iteration', [-1] + list(range(len(records))),
                            format_func=lambda i: 'All iterations' if i == -1 else
                                f"Line {records[i]['line']} · call {records[i]['invocation']} · iteration {records[i]['iteration']}",
                            key='loop_iteration_' + digest + nominal_digest)
                        if choice != -1:
                            record = records[choice]
                            visual_overlay = iteration_overlay(overlay, record, graph)
                            # Expand the selected loop and its ancestors to expose its operations.
                            selected_loop = loop_by_line[record['line']]
                            expanded = set(expanded) | {loop.lineno for loop in loops
                                if loop.lineno <= selected_loop.lineno <= loop.end_lineno}
                            rows = [{'Line': event.get('line'), 'Expression': event.get('expression') or event['label'],
                                     'Value': str(event['value'])}
                                    for event in record['events'] if 'node_id' in event]
                            if rows:
                                st.dataframe(rows, hide_index=True, width='stretch',
                                             alt='Values computed in the selected loop iteration')
                    elif overlay:
                        pass
                    else:
                        pass
                    visual_dot = loop_graph_to_dot(graph, expanded, visual_overlay, critical_ids)
                else:
                    visual_dot = computation_graph_to_dot(graph, execution_overlay=overlay, critical_node_ids=critical_ids)
                render_graph(visual_dot, key='visual_graph_viewer',
                                  alt='Readable program graph with nominal execution highlights')
            if critical is not None:
                st.subheader('Critical operation records')
                rows = [{'Operation':record['operation_expression'],
                         'Boundary equation': '; '.join(record.get('boundary_equations', [])) or 'Unresolved'}
                        for record in critical]
                if rows:
                    st.dataframe(rows, hide_index=True, width='stretch',
                                 alt='Critical operations and boundary equations')
                elif st.session_state.failed_critical_ids:
                    failure = st.session_state.failed_operation
                    st.error(f"Critical condition: {failure['condition']}. {failure['reason']}")
                else:
                    st.info('No potential critical operations detected on the executed path.')

        verification = st.session_state.trust_region_result
        if verification is not None:
            if 'differentiable_intervals' in verification and 'newton_results' not in verification:
                st.subheader('Continuously differentiable interval candidates')
                for name, group in verification['differentiable_intervals'].items():
                    st.markdown(f'**Input: {name}**')
                    if group['intervals']:
                        st.dataframe(group['intervals'], hide_index=True, width='stretch',
                                     alt=f'Closed candidate regions for {name}')
                    if group['reason']:
                        st.info(group['reason'])
            if 'newton_results' in verification and 'safe_region_results' not in verification:
                render_newton_results(verification['newton_results'])
            if 'safe_region_results' in verification:
                render_newton_results(verification['safe_region_results'])
            if 'interval_verification' in verification:
                render_interval_verification(
                    verification['interval_verification'],
                    (st.session_state.nominal_graph or {}).get('nominal_inputs', {}))
            if verification.get('diagnostic'):
                st.json(verification['diagnostic'])





