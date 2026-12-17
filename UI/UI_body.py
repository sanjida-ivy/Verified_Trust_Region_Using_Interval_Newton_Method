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
search_limits = importlib.import_module('ExecutionTracing.analysis_limits')
if not hasattr(search_limits, 'NEWTON_LIMITS_PROFILE'):
    importlib.reload(search_limits)
if st.session_state.get('analysis_limits_profile') != search_limits.NEWTON_LIMITS_PROFILE:
    for setting, old_default, extended_default in (
            ('newton_seconds', 3600, search_limits.NEWTON_SEARCH_SECONDS),
            ('newton_subdivisions', 10000, search_limits.NEWTON_SEARCH_SUBDIVISIONS),
            ('newton_iterations', 1000, search_limits.NEWTON_SEARCH_ITERATIONS),
            ('newton_sweeps', 20, search_limits.NEWTON_SEARCH_SWEEPS)):
        if st.session_state.get(setting) in (None, old_default):
            st.session_state[setting] = extended_default
    st.session_state['analysis_limits_profile'] = search_limits.NEWTON_LIMITS_PROFILE
    importlib.reload(importlib.import_module('UI.LeftSidePanel'))

# This script runs through runpy on Streamlit reruns, while imported modules
# can survive from an older app version. Refresh this stateless UI helper.
execution_errors = importlib.reload(importlib.import_module('UI.execution_errors'))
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
if getattr(detector_module, 'BOUNDARY_EQUATION_SCHEMA', 0) < 12:
    importlib.reload(importlib.import_module('CriticalOperationDetection.symbolic_expression'))
    importlib.reload(importlib.import_module('CriticalOperationDetection.boundary_simplification'))
    importlib.reload(importlib.import_module('CriticalOperationDetection.nominal_branches'))
    importlib.reload(importlib.import_module('CriticalOperationDetection.branch_expansion'))
    importlib.reload(importlib.import_module('CriticalOperationDetection.resolved_boundaries'))
    importlib.reload(detector_module)
    importlib.reload(importlib.import_module('CriticalOperationDetection'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.boundary_equations'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.certified_system'))
    importlib.reload(importlib.import_module('UI.critical_boundary_rows'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.verification'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.interval_newton'))
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method'))
    importlib.reload(workflow_manager)
from UI import LeftSidePanel as sidebar_module
if not getattr(sidebar_module, 'VERIFY_COORDINATE_INTERVALS', False):
    importlib.reload(sidebar_module)
from UI.LeftSidePanel import render_file_upload, render_left_side_panel
if getattr(sidebar_module, 'JOINT_BOX_WORKFLOW_VERSION', 0) < 11:
    sidebar_module = importlib.reload(sidebar_module)
    render_file_upload = sidebar_module.render_file_upload
    render_left_side_panel = sidebar_module.render_left_side_panel
algorithm_backend = importlib.import_module('Apply_Interval_Newton_Method.algorithm42')
if getattr(algorithm_backend, 'ALGORITHM42_VERSION', 0) < 3:
    importlib.reload(algorithm_backend)
framework_backend = importlib.import_module('Apply_Interval_Newton_Method.generalized_framework')
if getattr(framework_backend, 'SIMULTANEOUS_SYSTEM_VERSION', 0) < 7:
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.certified_system'))
    importlib.reload(framework_backend)
result_backend = importlib.import_module('UI.simultaneous_results')
if getattr(result_backend, 'ALGORITHM42_RESULT_VERSION', 0) < 7:
    importlib.reload(result_backend)
vector_scalar_backend = importlib.import_module('Apply_Interval_Newton_Method.interval_newton')
derivative_backend = importlib.import_module('Apply_Interval_Newton_Method.derivatives')
if getattr(derivative_backend, 'JACOBIAN_BACKEND_VERSION', 0) < 1:
    for module_name in ('Apply_Interval_Newton_Method.ad_rules',
                        'Apply_Interval_Newton_Method.forward_ad',
                        'Apply_Interval_Newton_Method.reverse_ad',
                        'Apply_Interval_Newton_Method.derivatives'):
        importlib.reload(importlib.import_module(module_name))
if not getattr(vector_scalar_backend, 'VECTOR_INTERVAL_EVALUATION', False):
    importlib.reload(vector_scalar_backend)
vector_verifier = importlib.import_module('Apply_Interval_Newton_Method.verification')
if not hasattr(vector_verifier, 'verify_execution_box'):
    importlib.reload(vector_verifier)
joint_root_backend = importlib.import_module('Apply_Interval_Newton_Method.joint_newton')
if getattr(joint_root_backend, 'BOUNDARY_DEPENDENCY_SCHEMA', 0) < 3:
    importlib.reload(joint_root_backend)
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.generalized_framework'))
if st.session_state.get('boundary_framework_schema') != 3:
    st.session_state['trust_region_result'] = None
    st.session_state['operation_regions'] = None
    st.session_state['boundary_framework_schema'] = 3
apply_joint_interval_newton = joint_root_backend.apply_joint_interval_newton
matrix_backend = importlib.import_module('Apply_Interval_Newton_Method.vector_newton')
if getattr(matrix_backend, 'MATRIX_INVERSE_NEWTON_VERSION', 0) < 2:
    importlib.reload(matrix_backend)
    importlib.reload(importlib.import_module('Apply_Interval_Newton_Method.vector_workflow'))
if st.session_state.get('matrix_newton_workflow_version') != 8:
    st.session_state['trust_region_result'] = None
    st.session_state['critical_operations'] = None
    st.session_state['operation_regions'] = None
    st.session_state['matrix_newton_workflow_version'] = 8
box_verifier_backend = importlib.import_module('Apply_Interval_Newton_Method.vector_workflow')
if not getattr(box_verifier_backend, 'JOINT_EXCLUSION_GRAPH', False):
    importlib.reload(box_verifier_backend)
original_verifier = importlib.import_module('Verify.verification')
if getattr(original_verifier, 'JOINT_VERIFICATION_VERSION', 0) < 1:
    importlib.reload(original_verifier)
    importlib.reload(importlib.import_module('Verify'))
if st.session_state.get('joint_verification_version') != original_verifier.JOINT_VERIFICATION_VERSION:
    previous_result = st.session_state.get('trust_region_result')
    if previous_result:
        previous_result.pop('interval_verification', None)
    st.session_state['joint_verification_version'] = original_verifier.JOINT_VERIFICATION_VERSION
verify_vector_boxes = box_verifier_backend.verify_vector_boxes
if st.session_state.get('joint_exclusion_graph_version') != 1:
    previous_result = st.session_state.get('trust_region_result')
    if previous_result:
        previous_result.pop('interval_verification', None)
    st.session_state['joint_exclusion_graph_version'] = 1
deadline_backend = importlib.import_module('Apply_Interval_Newton_Method.bounded_analysis')
if getattr(deadline_backend, 'EPSILON_CANDIDATE_SCHEMA', 0) < 1:
    importlib.reload(deadline_backend)
box_exclusion_backend = importlib.import_module('Find_Cont_Diff_Interval.box_exclusion')
if getattr(box_exclusion_backend, 'EPSILON_BOX_EXCLUSION_VERSION', 0) < 9:
    importlib.reload(box_exclusion_backend)
interval_boxes_from_roots = box_exclusion_backend.interval_boxes_from_roots
box_result_view = importlib.import_module('UI.vector_results')
if getattr(box_result_view, 'BOUNDARY_ROOT_VIEW_VERSION', 0) < 17:
    importlib.reload(box_result_view)
render_vector_results = box_result_view.render_vector_results
verified_box_view = importlib.import_module('UI.verified_boxes')
if getattr(verified_box_view, 'VERIFIED_BOX_VIEW_VERSION', 0) < 8:
    importlib.reload(verified_box_view)
render_verified_boxes = verified_box_view.render_verified_boxes
from UI import boundary_plot as plot_module
if not getattr(plot_module, 'NEWTON_ROOT_PLOTS', False):
    importlib.reload(plot_module)
# Streamlit reruns this file through runpy but retains imported packages.
# Refresh both the implementation and package export when upgrading a live app.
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
verification_digest = hashlib.sha256(json.dumps({'request': verification_request, 'search_geometry': 'algorithm1_parametric_verification_v3'}, sort_keys=True).encode()).hexdigest()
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
            st.rerun()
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
                if not verification or 'boundary_coverage_results' not in verification:
                    raise ValueError('Click Apply Interval Newton Method for the current inputs and D first.')
                coverage = verification.get('boundary_coverage_results')
                search = verification.get('newton_results', {})
                if 'R' in search and coverage is not None:
                    coverage = dict(coverage, root_vectors=search['R'])
                if coverage is None:
                    raise ValueError('Apply Interval Newton Method again to store individual boundary coverage.')
                from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
                verification['safe_region_results'] = form_candidate_input_intervals(
                    st.session_state.nominal_graph, request['input_domains'], coverage,
                    epsilon=request['interval_epsilon'],
                    max_seconds=request.get('newton_seconds', 60))
            if newton_requested:
                if st.session_state.trust_region_result is None:
                    st.session_state.trust_region_result = {}
                st.session_state.trust_region_result.pop('safe_region_results', None)
                st.session_state.trust_region_result.pop('interval_verification', None)
                st.session_state.trust_region_result.pop('boundary_coverage_results', None)
                st.session_state.trust_region_result.pop('common_root_results', None)
                with st.spinner('Applying generalized Interval Newton with matrix preconditioning and bisection…'):
                    from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
                    framework_result = apply_generalized_interval_newton(
                        st.session_state.critical_operations, st.session_state.nominal_graph,
                        request['input_domains'],
                        tolerance=request['newton_tolerance'], max_iterations=request['newton_iterations'],
                        max_subdivisions=request.get('newton_subdivisions', 256),
                        max_seconds=request.get('newton_seconds', 60),
                        differentiation_method=request['differentiation_method'],
                        precision_limit=request.get('newton_precision', 80),
                        contraction_factor=request.get('newton_rho', 0.5),
                        max_sweeps=request.get('newton_sweeps', 20), nominal_only=True)
                    st.session_state.trust_region_result.update(framework_result)
            st.session_state.operation_regions = {
                'operation_regions': st.session_state.trust_region_result.get('operation_regions', [])}
            st.rerun()
        except ValueError as error:
            st.error(str(error))
if request.get('verify_requested', False):
    result = st.session_state.trust_region_result
    if not result or 'safe_region_results' not in result or st.session_state.nominal_graph is None:
        st.error('Form Candidate Input Intervals for the current inputs first.')
    else:
        with st.spinner('Checking complete multidimensional interval boxes…'):
            result['interval_verification'] = verify_vector_boxes(
                st.session_state.nominal_graph, result['safe_region_results'],
                max_seconds=ANALYSIS_SECONDS, max_samples=MAX_SAMPLES,
                max_subdivisions=MAX_SUBDIVISIONS)

if (prepared is not None and st.session_state.graph_build_digest == digest
        and st.session_state.computation_graph is not None):
    if st.session_state.prepared_digest != digest:
        st.info('Inputs changed. Build the computation graph again.')
    else:
        root_view = (st.session_state.trust_region_result or {}).get('newton_results', {}).get('mode') in ('vector_boxes', 'vector_boundary_roots', 'coupled_boundary_roots')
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
                from UI.critical_boundary_rows import critical_boundary_rows
                rows = critical_boundary_rows(critical)
                if rows:
                    st.caption('Nominal path marks the branch taken at the recorded inputs, not a zero of its boundary equation. Apply Interval Newton Method receives the Newton equation from each Yes row directly; conditions are listed separately.')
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
            if 'newton_results' in verification:
                with st.expander('4. Newton search results', expanded='safe_region_results' not in verification):
                    from UI.newton_worked_solution import render_worked_solution
                    render_worked_solution(verification['newton_results'],
                        records=st.session_state.critical_operations, key='boundary_worked')
                    if st.checkbox('Load detailed boundary results', key='load_newton_boundary_details'):
                        render_vector_results(verification['newton_results'])
            if 'safe_region_results' in verification:
                st.subheader('5. Candidate input intervals')
                render_vector_results(verification['safe_region_results'])
            if 'interval_verification' in verification:
                st.subheader('6. Independent verification results')
                render_verified_boxes(verification['interval_verification'], request['input_domains'])
            if verification.get('diagnostic'):
                st.json(verification['diagnostic'])





