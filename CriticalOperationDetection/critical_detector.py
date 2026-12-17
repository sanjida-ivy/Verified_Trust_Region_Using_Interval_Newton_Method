"""Detect critical executed occurrences, excluding synthetic piecewise nodes."""
from .critical_registry import CRITICAL_OPERATIONS
from .boundary_builder import construct_boundaries
from .record_builder import instantiate_record, instantiate_truth_record
from .detection_result import DetectedCriticalOperations
from .nominal_classification import NominalClassifier
from .resolved_boundaries import resolve_record_boundaries

BOUNDARY_EQUATION_SCHEMA = 12


def identify_critical_operations(graph, execution_trace=None):
    """Return executed C_i=(operation, type, b_i, V_i) records in trace order.

    This is symbolic detection only, not completeness or safety certification.
    Truth tests without binary comparisons are represented by value = 0.
    Existing boundaries and node references are retained for scalarization.
    """
    trace = graph['execution_trace'] if execution_trace is None else execution_trace
    if execution_trace is not None and execution_trace != graph['execution_trace']:
        raise ValueError('Execution trace does not match this computation graph.')
    nodes = {node['id']:node for node in graph['nodes']}
    classifier = NominalClassifier(graph)
    records = []
    boundary_count=0
    for event in trace:
        node_id = event.get('node_id')
        if node_id is None:
            # Binary comparison events already record their switching surface.
            if event['event'] != 'branch':
                continue
            node_id = event['condition_id']
            node = nodes[node_id]
            # Literal conditions (including while True) have no switching
            # surface in input space. Do not send Boolean literals to Newton.
            if node['kind'] == 'constant':
                continue
            if node['kind'] == 'comparison' or node.get('label') in ('and','or','not'):
                continue
            records.append({
                'occurrence_id': f"event-{event['sequence']}", 'node_id':node_id,
                'operation':'truth test', 'operation_type':'Branch',
                **instantiate_truth_record(node_id, nodes),
                'line':event['line'], 'operand_node_ids':[node_id],
                'boundaries':[{'expression':node_id,'relation':'= 0',
                               'operand_node_ids':[node_id], 'note':'Scalar truth switching surface.'}],
                **classifier.classify('truth test', [node_id], node_id),
            })
            continue
        node = nodes[node_id]
        if node.get('piecewise_owner') or node['kind'] not in ('operation','comparison'):
            continue
        operation = node.get('operation', node['label'])
        rule = CRITICAL_OPERATIONS.get(operation)
        if rule is None:
            continue
        operands = list(event['operands'])
        boundaries = construct_boundaries(rule.boundary_rule, operands, nodes)
        boundary_count+=len(boundaries)
        if boundary_count>10000:
            raise ValueError('Total critical boundaries exceed resource limit (10000).')
        if boundaries:
            details = classifier.classify(operation, operands, node_id)
            if operation == 'sqrt':
                argument = nodes[operands[0]]['value']
                positive = argument > 0
                details = {
                    'nominal_differentiable': positive,
                    'critical_at_nominal': not positive,
                    'nominal_status': ('Differentiable: positive argument' if positive
                                       else 'No finite derivative at zero'),
                    'boundary_explanation': ('Square root is differentiable for positive arguments. '
                                             'Zero is the domain boundary with no finite derivative; '
                                             'negative arguments are outside the real domain.'),
                }
            if operation in ('ceil', 'floor', 'trunc'):
                argument = nodes[operands[0]]['value']
                at_integer = argument == int(argument) and (operation != 'trunc' or argument != 0)
                internals = [n for n in nodes.values() if n.get('piecewise_owner') == node_id]
                details = {
                    'nominal_differentiable': not at_integer,
                    'nominal_status': ('Not differentiable: integer jump' if at_integer
                                       else 'Differentiable locally; derivative = 0'),
                    'critical_at_nominal': at_integer,
                    'internal_boundary_node_ids': [n['id'] for n in internals
                                                  if n['label'] in ('//', '>', '==') or n.get('rounding_boundary')
                                                  or (n['label'] == 'and'
                                                      and nodes[n['operands'][1]]['value'])],
                    'boundary_explanation': ('Integer crossings cause the jump (except zero for trunc). '
                                             'Remainder operations and the piecewise result '
                                             'implement this boundary; sign checks only group cases.'),
                }
            records.append({
                'occurrence_id':f"event-{event['sequence']}", 'node_id':node_id,
                'operation':operation, 'operation_type':rule.operation_type,
                **instantiate_record(operation, rule, node, operands, boundaries, nodes),
                'line':node['line'], 'operand_node_ids':operands,
                'boundaries':boundaries,
                **details,
            })
    resolve_record_boundaries(records, graph)
    return DetectedCriticalOperations(records, graph)

