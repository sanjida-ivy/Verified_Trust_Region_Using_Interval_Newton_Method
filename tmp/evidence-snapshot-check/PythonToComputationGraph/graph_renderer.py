"""Readable left-to-right Graphviz layout for a nominal computation graph."""
import ast
import json
import re
from copy import deepcopy
from collections import defaultdict

from .operations import OPERATIONS

COMPOSED_INTERNAL_OPERATIONS = True
FAILED_EXECUTION_PATHS = True
INACTIVE_FAILED_RESULTS = True
STORED_OPERATION_INTERNALS = True


NODE_COLORS = {
    'input': '#DBEAFE',
    'constant': '#F3F4F6',
    'operation': '#EDE9FE',
    'assignment': '#EDE9FE',
    'comparison': '#FEF3C7',
    'output': '#DCFCE7',
    'iteration': '#F3E8FF',
    'assertion': '#FEE2E2',
}


def format_nominal_value(value):
    """Keep values short without changing the stored graph data."""
    return format(value, '.6g') if type(value) is float else str(value)


def format_source_expression(source):
    """Normalize Python spacing for readable node labels."""
    try:
        return ast.unparse(ast.parse(source.strip()))
    except (SyntaxError, ValueError):
        return source


def simplify_assignment_nodes(graph):
    """Fold a fresh operation and its sole assignment into one display node.

    The full computation graph stays intact. Assignments that alias an existing
    value, have multiple consumers, or change control scope remain explicit.
    """
    hidden = {node['id'] for node in graph['nodes'] if node.get('piecewise_owner')}
    graph = {
        'nodes': [node for node in graph['nodes'] if node['id'] not in hidden],
        'edges': [edge for edge in graph['edges']
                  if edge['source'] not in hidden and edge['target'] not in hidden],
    }
    nodes = {node['id']: deepcopy(node) for node in graph['nodes']}
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    guards = defaultdict(set)
    for edge in graph['edges']:
        if edge['kind'] == 'data':
            incoming[edge['target']].append(edge)
            outgoing[edge['source']].append(edge)
        else:
            guards[edge['target']].add(edge['source'])

    replacements = {}
    for node in graph['nodes']:
        if node['kind'] != 'assignment' or len(incoming[node['id']]) != 1:
            continue
        parent_id = incoming[node['id']][0]['source']
        parent = nodes[parent_id]
        if (parent['kind'] != 'operation' or len(outgoing[parent_id]) != 1
                or guards[parent_id] != guards[node['id']]):
            continue
        replacements[node['id']] = parent_id
        parent['label'] = format_source_expression(node['expression'] or node['label'])
        parent['line'] = node['line']
        parent['expression'] = node['expression']

    visible_nodes = [node for node_id, node in nodes.items() if node_id not in replacements]
    visible_edges = []
    seen = set()
    for edge in graph['edges']:
        source = replacements.get(edge['source'], edge['source'])
        target = replacements.get(edge['target'], edge['target'])
        key = (source, target, edge['kind'], edge['operand'])
        if source == target or key in seen:
            continue
        seen.add(key)
        visible_edges.append({**edge, 'source': source, 'target': target})
    return visible_nodes, visible_edges


def build_visual_graph(internal_graph):
    """Create an isolated display projection; never modify analysis data.

    Explicit scalar operations stay atomic. Only redundant assignment boxes
    are folded. Original node IDs are retained for inspection and provenance.
    This projection must not be used as an input to numerical analysis.
    """
    nodes, edges = simplify_assignment_nodes(internal_graph)
    return {
        'representation': 'visualization_only',
        'nodes': nodes,
        'edges': edges,
    }


def create_node_label(node):
    """Show names and expressions instead of internal node IDs."""
    value = format_nominal_value(node['value'])
    if node['kind'] == 'input':
        return f"{node['label']} = {value}"
    if node['kind'] == 'constant':
        return node['label']
    if node['kind'] == 'comparison':
        expression = format_source_expression(node['expression'] or node['label'])
        return f"{expression}\n{value}"
    if node['kind'] == 'output':
        expression = format_source_expression(node['expression'] or node['label'])
        title = node['label'] if node['label'].startswith('return[') else 'Output'
        return f"{title} = {value}\n{expression}"
    if node['kind'] == 'assignment':
        return f"{node['label']} = {value}"
    if node.get('operation') == 'select':
        expression = format_source_expression(node['expression'] or node['label'])
        return f"{expression}\n= {value} ({node['selected_branch']} branch)"
    if node.get('operation') in ('abs', 'min', 'max', 'relu'):
        name = 'ReLU' if node['operation'] == 'relu' else node['operation']
        return f'{name}\n= {value}'
    return f"{node['label']}\n= {value}"


def static_node_label(node):
    """Label one operation, never an enclosing loop copied as provenance."""
    if node.get('flow_role') or node['kind'] in ('merge', 'unresolved'):
        return node['label']
    expression = node.get('expression') or ''
    if expression.lstrip().startswith(('for ', 'while ')):
        if node['kind'] == 'assignment':
            return node['label'] + ' ← next index'
        if node['kind'] == 'iteration':
            return 'Next index: ' + expression.splitlines()[0].strip().rstrip(':')
        return node['label']
    if node.get('operation') == 'select':
        return 'Select value'
    return node.get('display_expression') or expression or node['label']


def readable_branches(graph, overlay=None):
    """Show each decision outcome once, connected to its first operations."""
    lookup = {n['id']: n for n in graph['nodes']}
    incoming, groups = {}, {}
    for edge in graph['edges']:
        if edge['kind'] == 'data': incoming.setdefault(edge['target'], []).append(edge['source'])
        elif edge.get('branch', '').lower() in ('true', 'false') and not edge.get('repeat'):
            groups.setdefault((edge['source'], edge['branch'].lower()), []).append(edge)
    replaced = {id(e) for group in groups.values() for e in group}
    nodes = list(graph['nodes'])
    edges = [e for e in graph['edges'] if id(e) not in replaced]
    active = set((overlay or {}).get('nodes', []))
    controls = set(tuple(e) for e in (overlay or {}).get('controls', []))
    for (source, branch), group in groups.items():
        candidates = {e['target'] for e in group
                      if lookup[e['target']]['kind'] not in ('constant', 'unresolved')}
        roots = set()
        for target in candidates:
            queue, seen, dependent = list(incoming.get(target, [])), {target}, False
            while queue:
                parent = queue.pop()
                if parent in seen: continue
                seen.add(parent)
                # Do not cross a phi into a previous iteration or another path.
                if lookup[parent]['kind'] == 'merge': continue
                if parent in candidates:
                    dependent = True
                    break
                queue.extend(incoming.get(parent, []))
            if not dependent: roots.add(target)
        if not roots: continue
        key = f'branch_{source}_{branch}'
        nodes.append(dict(id=key, kind='branch', label=branch.title(), expression=None,
                          line=None, value=None, source_key=[]))
        edges.append(dict(source=source, target=key, kind='control', operand=None, branch=''))
        chosen = any((source, e['target'], e.get('branch')) in controls or
                     (e.get('route_highlights') and all(n in active for n in e['route_highlights']))
                     for e in group)
        if chosen:
            active.add(key)
            controls.add((source, key, ''))
        for target in sorted(roots):
            edges.append(dict(source=key, target=target, kind='control', operand=None, branch=''))
            if chosen and target in active: controls.add((key, target, ''))
    if overlay is not None:
        overlay = dict(overlay, nodes=sorted(active), controls=sorted(controls))
    return dict(graph, nodes=nodes, edges=edges), overlay


def expanded_ceil_view(graph, overlay, critical_node_ids):
    """Replace atomic ceil/floor calls in the display only, preserving analysis data."""
    owners = {n['id']: n['piecewise_result'] for n in graph['nodes']
              if n.get('operation') in ('ceil', 'floor', 'trunc') and n.get('piecewise_result')}
    if not owners:
        return graph, overlay, critical_node_ids
    critical = set(critical_node_ids or ())
    critical_owners = critical & owners.keys()
    critical.difference_update(owners)
    call_labels = [(format_source_expression(n.get('expression') or ''), f"result_{owners[n['id']]}")
                   for n in graph['nodes'] if n['id'] in owners]
    nodes = []
    for original in graph['nodes']:
        if original['id'] in owners:
            continue
        node = dict(original)
        for field in ('expression', 'display_expression'):
            if node.get(field):
                text = format_source_expression(node[field])
                for call, result in sorted(call_labels, key=lambda pair: len(pair[0]), reverse=True):
                    if call:
                        text = text.replace(call, result)
                node[field] = text
        if node.get('piecewise_owner') in owners:
            node['internal_primitive'] = True
            if node['piecewise_owner'] in critical_owners and (node['label'] in ('//', '>', '==') or node.get('rounding_boundary')):
                critical.add(node['id'])
            if (node['piecewise_owner'] in critical_owners and node['label'] == 'and'
                    and overlay and overlay['values'].get(node['operands'][1]) is True):
                critical.add(node['id'])
            # The owner is absent in this display projection.
            node.pop('piecewise_owner')
        nodes.append(node)
    edges = [dict(e, source=owners.get(e['source'], e['source']))
             for e in graph['edges'] if e['target'] not in owners]
    # Assignment/output source text must not reintroduce the expanded call.
    consumers = {e['target'] for e in graph['edges'] if e['source'] in owners and e['kind'] == 'data'}
    for node in nodes:
        if node['id'] in consumers and node['kind'] in ('assignment', 'output'):
            node['expression'] = node['label'] if node['kind'] == 'assignment' else 'return expanded result'
            node['display_expression'] = node['expression']
    if overlay is not None:
        def remap_edge(edge):
            return (owners.get(edge[0], edge[0]), *edge[1:])
        overlay = dict(overlay,
                       edges=[remap_edge(e) for e in overlay['edges'] if e[1] not in owners],
                       controls=[remap_edge(e) for e in overlay.get('controls', []) if e[1] not in owners])
    return dict(graph, nodes=nodes, edges=edges), overlay, critical


def potential_critical_node_ids(records, mapping=None):
    """Highlight every detected potential boundary, regardless of nominal status."""
    mapping = mapping if mapping is not None else {r['node_id']: r['node_id'] for r in records}
    return {mapping[r['node_id']] for r in records if r['node_id'] in mapping}


def nominal_critical_node_ids(records, mapping=None):
    """Highlight nominal criticality; retain all candidate records for verification."""
    mapping = mapping if mapping is not None else {r['node_id']: r['node_id'] for r in records}
    return {mapping[r['node_id']] for r in records
            if r.get('critical_at_nominal', True) and r['node_id'] in mapping}


def computation_graph_to_dot(graph, simplified=True, execution_overlay=None, critical_node_ids=None):
    """Place inputs on the left, computations in the middle, outputs right."""
    if not simplified:
        graph, execution_overlay, critical_node_ids = expanded_ceil_view(
            graph, execution_overlay, critical_node_ids)
    if graph.get('representation') == 'static_program':
        return program_graph_to_dot(graph, execution_overlay, critical_node_ids, simplified)
    visual_graph = build_visual_graph(graph) if simplified else graph
    nodes, edges = visual_graph['nodes'], visual_graph['edges']
    node_lookup = {node['id']: node for node in nodes}
    lines = [
        'digraph computation {',
        'graph [rankdir=LR, ranksep=0.8, nodesep=0.4, pad=0.25, splines=ortho, bgcolor="transparent"];',
        'node [shape=box, style="rounded,filled", fontname="Arial", fontsize=14, margin="0.18,0.12", color="#CBD5E1"];',
        'edge [fontname="Arial", fontsize=10, color="#64748B", arrowsize=0.7];',
    ]
    for node in nodes:
        shape = 'diamond' if node['kind'] == 'comparison' else 'box'
        node_label = create_node_label(node)
        if not simplified:
            node_label = f"{node['id']} | {node['kind']}\n{node_label}"
        label = json.dumps(node_label)
        tooltip = json.dumps(f"Line {node['line']}: {node['expression']}" if node['line'] else node['label'])
        color = NODE_COLORS[node['kind']]
        if execution_overlay is not None:
            color = '#BBF7D0' if node['id'] in execution_overlay['nodes'] else '#F1F5F9'
        if node['id'] in (critical_node_ids or ()):
            color = '#FDBA74'
        lines.append(f"{node['id']} [label={label}, tooltip={tooltip}, shape={shape}, fillcolor=\"{color}\"];")

    for kind, rank in [('input', 'source'), ('output', 'sink')]:
        node_ids = '; '.join(node['id'] for node in nodes if node['kind'] == kind)
        if node_ids:
            lines.append(f'{{ rank={rank}; {node_ids}; }}')

    # Draw one arrow for repeated operands such as a*a, and retain their roles
    # in its tooltip. Control links are visually secondary to data dependencies.
    grouped_edges = defaultdict(list)
    for edge in edges:
        key = (edge['source'], edge['target'], edge['kind'],
               None if simplified else edge['operand'])
        grouped_edges[key].append(edge)
    for (source, target, kind, _), matching in grouped_edges.items():
        if kind == 'control':
            condition = node_lookup[source]
            decision = str(condition['value']).lower() if condition['kind'] == 'comparison' else 'iteration'
            attributes = f'style=dashed, color="#C08A2A", xlabel={json.dumps(decision)}, weight=0.2'
        else:
            positions = ', '.join(str(edge['operand']) for edge in matching)
            attributes = f'tooltip="Operand {positions}"'
            target_node = node_lookup[target]
            roles = target_node.get('operand_roles')
            if roles:
                role = ', '.join(roles[edge['operand'] - 1]
                                 if edge['operand'] <= len(roles) else 'piecewise result'
                                 for edge in matching)
                if not all(part.strip().startswith('argument ') for part in role.split(',')):
                    attributes += f', xlabel={json.dumps(role)}'
            if target_node['label'] in ('-', '/', '//', '%', '**', '<', '<=', '>', '>='):
                role = 'left' if matching[0]['operand'] == 1 else 'right'
                attributes += f', xlabel="{role}"'
        if execution_overlay is not None:
            executed_edges = {tuple(edge) for edge in execution_overlay['edges']}
            active_nodes = set(execution_overlay['nodes'])
            executed = (source in active_nodes and target in active_nodes
                        if kind == 'control' or simplified else
                        any((source, target, edge['operand']) in executed_edges for edge in matching))
            attributes += ', color="#15803D", penwidth=2.5' if executed else ', color="#CBD5E1", style=dashed'
        lines.append(f'{source} -> {target} [{attributes}];')
    return '\n'.join(lines + ['}'])


def standalone_extrema_flow(graph, overlay, critical_node_ids):
    """Draw the binary min/max flow in the internal graph's left-to-right style."""
    owners = [node for node in graph['nodes']
              if node.get('operation') in ('min', 'max') and node.get('piecewise_result')]
    if len(owners) != 1 or any(edge['kind'] == 'control' for edge in graph['edges']):
        return None
    owner = owners[0]
    lookup = {node['id']: node for node in graph['nodes']}
    result = owner['piecewise_result']
    unequal, ordered, equal = lookup[result]['operands']
    if lookup[unequal]['label'] != '!=' or lookup[ordered].get('operation') != 'select':
        return None
    compare, left, right = lookup[ordered]['operands']
    if any(lookup[value]['kind'] != 'input' for value in (left, right)):
        return None
    members = {owner['id'], result, unequal, ordered, compare, left, right}
    previous = owner['id']
    for node in graph['nodes']:
        if node['id'] in members:
            continue
        inputs = [edge['source'] for edge in graph['edges'] if edge['target'] == node['id']]
        if node['kind'] not in ('assignment', 'output') or inputs != [previous]:
            return None
        previous = node['id']
    if lookup[previous]['kind'] != 'output':
        return None

    first, second = lookup[left]['label'], lookup[right]['label']
    name = owner['operation'].capitalize()
    relation = lookup[compare]['label']
    edges = {tuple(edge) for edge in overlay['edges']} if overlay else set()
    differs = (ordered, result, 2) in edges
    ties = (equal, result, 3) in edges
    first_selected = differs and (left, ordered, 2) in edges
    second_selected = differs and (right, ordered, 3) in edges
    nodes = [
        ('start', 'Start', 'control', bool(edges)),
        ('input', f'Input {first}, {second}', 'input', bool(edges)),
        ('unequal', f'{first} - {second} != 0', 'comparison', bool(edges)),
        ('compare', f'{first} {relation} {second}', 'comparison', differs),
        ('first', f'{name} = {first}', 'operation', first_selected),
        ('second', f'{name} = {second}', 'operation', second_selected),
        ('equal', 'Output\n"Numbers are equal"', 'output', ties),
        ('output', f'Output {name}', 'output', differs),
        ('end', 'End', 'control', bool(edges)),
    ]
    lines = ['digraph program {', 'graph [rankdir=LR, splines=ortho, ranksep=0.9, nodesep=0.5, pad=0.3, bgcolor="transparent"];',
             'node [shape=box, style="rounded,filled", fontname="Arial"];']
    critical = set(critical_node_ids or ())
    for key, label, kind, active in nodes:
        shape = 'diamond' if kind == 'comparison' else 'box'
        color = '#BBF7D0' if active else NODE_COLORS.get(kind, '#E2E8F0')
        if key == 'unequal' and critical.intersection((owner['id'], unequal)):
            color = '#FDBA74'
        if key == 'compare' and compare in critical:
            color = '#FDBA74'
        lines.append(f'{key} [label={json.dumps(label)}, shape={shape}, fillcolor="{color}"];')
    connections = [
        ('start', 'input', '', bool(edges)),
        ('input', 'unequal', '', bool(edges)),
        ('unequal', 'compare', 'Yes', differs),
        ('unequal', 'equal', 'No', ties),
        ('compare', 'first', 'Yes', first_selected),
        ('compare', 'second', 'No', second_selected),
        ('first', 'output', '', first_selected),
        ('second', 'output', '', second_selected),
        ('output', 'end', '', differs),
        ('equal', 'end', '', ties),
    ]
    for source, target, label, active in connections:
        color = '#15803D' if active else '#C08A2A' if label else '#64748B'
        style = 'dashed' if label else 'solid'
        lines.append(f'{source} -> {target} [xlabel={json.dumps(label)}, color="{color}", style={style}, penwidth={2.5 if active else 1}];')
    lines.extend(['{ rank=same; compare; equal; }', '{ rank=same; first; second; }', '}'])
    return '\n'.join(lines)


def internal_value_labels(graph):
    """Name expanded results and rebuild consumers from their actual operands.

    Source text is provenance: it can contain calls already expanded elsewhere.
    Do not copy that text into downstream arithmetic or identity branch labels.
    """
    nodes = {node['id']: node for node in graph['nodes']}
    incoming, assignments = defaultdict(list), defaultdict(list)
    for edge in graph['edges']:
        if edge['kind'] != 'data':
            continue
        incoming[edge['target']].append((edge['operand'], edge['source']))
        if nodes[edge['target']]['kind'] == 'assignment':
            assignments[edge['source']].append(nodes[edge['target']]['label'])
    expanded = [node['id'] for node in graph['nodes']
                if node.get('piecewise_result') or
                (node['kind'] == 'operation' and
                 getattr(OPERATIONS.get(node.get('operation', node['label'])), 'internal_branches', None))]
    reserved = {node['label'] for node in graph['nodes'] if node['kind'] in ('input', 'assignment')}
    names, temporary = {}, 1
    for node_id in expanded:
        if len(assignments[node_id]) == 1:
            names[node_id] = assignments[node_id][0]
        else:
            while f't{temporary}' in reserved:
                temporary += 1
            names[node_id] = f't{temporary}'
            reserved.add(names[node_id])
            temporary += 1
    composed = bool(expanded) and sum(node['kind'] == 'operation' and not node.get('piecewise_owner')
                                     for node in graph['nodes']) > 1
    labels, active = {}, set()

    def operands(node_id):
        return nodes[node_id].get('operands') or [source for _, source in sorted(incoming[node_id])]

    def reference(node_id):
        node = nodes[node_id]
        if node_id in names:
            return names[node_id]
        if node['kind'] in ('assignment', 'input', 'constant', 'merge', 'unresolved'):
            return node['label']
        if node.get('operation') == 'select':
            return f'value_{node_id}'
        if node_id in active:
            return node['label']
        return '(' + expression(node_id) + ')'

    def expression(node_id):
        if node_id in labels:
            return labels[node_id]
        node = nodes[node_id]
        if node_id in active:
            return node['label']
        active.add(node_id)
        try:
            refs = operands(node_id)
            operation = node.get('operation', node['label'])
            if node_id in names:
                value = names[node_id] + ' = selected value'
            elif node['kind'] == 'assignment':
                value = node['label']
            elif node['kind'] == 'output' and len(refs) == 1:
                label = node['label'] if node['label'].startswith('return[') else 'return'
                value = label + ' ' + reference(refs[0])
            elif operation in ('+', '-', '*', '/', '**', '//', '%', '<', '<=', '>', '>=', '==', '!=', 'and', 'or') and len(refs) == 2:
                left, right = map(reference, refs)
                value = f'{left} {operation} {right}'
                if node.get('piecewise_owner') and operation == '<':
                    value = f'({left}) < {right}'
            elif operation in ('+', '-', 'not') and len(refs) == 1:
                value = f'{operation}({reference(refs[0])})'
            elif operation in OPERATIONS and refs:
                value = f'{operation}(' + ', '.join(reference(ref) for ref in refs) + ')'
            else:
                value = static_node_label(node)
            labels[node_id] = value
            return value
        finally:
            active.remove(node_id)

    if composed:
        for node_id in nodes:
            expression(node_id)
    return labels, reference, names, composed


def program_graph_to_dot(graph, overlay=None, critical_node_ids=None, simplified=True):
    """Keep all static branches visible, overlaying only executed dependencies."""
    if not simplified:
        flow = standalone_extrema_flow(graph, overlay, critical_node_ids)
        if flow is not None:
            return flow
    graph, overlay = readable_branches(graph, overlay)
    internal_labels, value_reference, result_names, composed = internal_value_labels(graph) if not simplified else ({}, None, {}, False)
    lines = ['digraph program {', 'graph [rankdir=LR, splines=ortho, ranksep=0.9, nodesep=0.5, pad=0.3, bgcolor="transparent"];',
             'node [shape=box, style="rounded,filled", fontname="Arial"];']
    active = set(overlay['nodes']) if overlay else set()
    edges = {tuple(e) for e in overlay['edges']} if overlay else set()
    controls = {tuple(e) for e in overlay.get('controls', [])} if overlay else set()
    critical = set(critical_node_ids or ())
    hidden = {node['id'] for node in graph['nodes'] if simplified and node.get('piecewise_owner')}
    lookup = {node['id']: node for node in graph['nodes']}
    abs_sources = {node['id']: node['piecewise_result'] for node in graph['nodes']
                   if node.get('operation') in ('abs', 'fabs') and node.get('piecewise_result')}
    sqrt_results = set()
    domain_operations = {}
    if not simplified:
        from .internal_graphs import collect_operation_internals
        stored_internals = graph.get('operation_internals')
        if stored_internals is None:
            stored_internals = collect_operation_internals(graph)
        for edge in graph['edges']:
            if edge['kind'] != 'data' or edge['operand'] != 1:
                continue
            result = edge['target']
            node = lookup[result]
            definition = OPERATIONS.get(node.get('operation', node['label']))
            if (node['kind'] != 'operation' or node.get('internal_primitive')
                    or definition is None or definition.internal_branches is None):
                continue
            # Infix symbols are not valid unquoted Graphviz ID components.
            display_name = 'mod' if definition.name == '%' else definition.name
            domain_operations[result] = display_name
            sqrt_results.add(result)
            description = stored_internals[result]
            argument_refs = [operand['source'] for operand in sorted(
                (e for e in graph['edges'] if e['target'] == result and e['kind'] == 'data'),
                key=lambda e: e['operand'])]
            substitutions = {placeholder: value_reference(ref) for placeholder, ref in
                             zip(description['placeholders'], argument_refs)}

            def bind(label):
                if composed:
                    for alias in description.get('aliases', ()):
                        label = re.sub(r'\b' + re.escape(alias) + r'\b', alias + '_' + result, label)
                return re.sub(r'\b_arg\d+\b', lambda match: substitutions[match.group()], label)

            nodes = [(node['id'], bind(node['label']), node['kind'])
                     for node in description['nodes']]
            paths = [(link['source'], link['target'], link['label'], link['case'])
                     for link in description['edges']]
            ids = {key: f'{result}_{display_name}_{key}' for key, _, _ in nodes}
            ids['result'] = result
            ids.update({f'argument_{index}': abs_sources.get(ref, ref)
                        for index, ref in enumerate(argument_refs)})
            value = overlay['values'].get(result) if overlay else None
            selected = None if value is None else 'zero' if definition.name == 'sqrt' and value == 0 else 'positive'
            if overlay and result in overlay.get('failed_nodes', ()):
                selected = 'negative'
            visited = {target for _, target, _, path in paths if selected == path}
            if selected == 'negative' and definition.name == 'sqrt':
                visited.add('at_zero')
            if selected:
                visited.add('domain')
            for key, label, kind in nodes:
                if composed:
                    label = label.replace('f(x)', result_names[result])
                shape = 'diamond' if kind == 'comparison' else 'box'
                color = '#BBF7D0' if key in visited else NODE_COLORS[kind]
                if key == 'domain' and result in critical:
                    color = '#FDBA74'
                lines.append(f'{ids[key]} [label={json.dumps(label, ensure_ascii=False)}, shape={shape}, fillcolor="{color}"];')
            rendered_paths = set()
            for source, target, label, path in paths:
                taken = path == selected or (selected == 'negative' and definition.name == 'sqrt'
                                             and source == 'domain' and target == 'at_zero')
                # A guard input can belong to both valid/error cases. Render
                # one physical dependency, highlighted for either active case.
                signature = (source, target, label)
                if signature in rendered_paths:
                    continue
                rendered_paths.add(signature)
                taken = taken or any(a == source and b == target and text == label and case == selected
                                     for a, b, text, case in paths)
                color = '#15803D' if taken else '#C08A2A' if label else '#64748B'
                style = 'dashed' if label in ('True', 'False') else 'solid'
                lines.append(f'{ids[source]} -> {ids[target]} [xlabel={json.dumps(label)}, color="{color}", style={style}];')
    abs_owners = {
        node['id']: node['piecewise_result']
        for node in graph['nodes']
        if not simplified and node.get('operation') in ('abs', 'fabs') and node.get('piecewise_result')
    }
    abs_selectors = {selector: lookup[selector]['operands'] for selector in abs_owners.values()}
    abs_conditions = {condition for condition, _, _ in abs_selectors.values()}
    abs_negations = {negative for _, negative, _ in abs_selectors.values()}
    hidden.update(abs_owners)
    hidden.update(edge['source'] for edge in graph['edges']
                  if edge['target'] in abs_conditions and edge['operand'] == 2)
    critical.update(abs_selectors[abs_owners[node]][0] for node in critical & abs_owners.keys())
    result_owners = abs_owners.keys() | sqrt_results
    if len(result_owners) == 1 and not any(edge['kind'] == 'control' for edge in graph['edges']):
        owner = next(iter(result_owners))
        trailing = [node for node in graph['nodes'] if node['kind'] in ('assignment', 'output')]
        standalone_abs = owner in abs_owners and len(graph['nodes']) - len(trailing) == 6
        standalone_sqrt = owner in sqrt_results and all(
            node['kind'] in ('assignment', 'output')
            for node in graph['nodes'][int(owner[1:]) + 1:]
        )
        if standalone_abs or standalone_sqrt:
            upstream = owner
            for node in trailing:
                inputs = [edge['source'] for edge in graph['edges'] if edge['target'] == node['id']]
                if inputs != [upstream]:
                    break
                upstream = node['id']
            else:
                hidden.update(node['id'] for node in trailing)
    for selector, (condition, negative, nonnegative) in abs_selectors.items():
        false_node = selector + '_false'
        argument = lookup[nonnegative]
        label = 'f(x) = ' + value_reference(nonnegative)
        if composed:
            owner_id = next(owner for owner, result in abs_owners.items() if result == selector)
            label = result_names[owner_id] + ' = ' + value_reference(nonnegative)
        false_active = (nonnegative, selector, 3) in edges
        fill = '#BBF7D0' if false_active else '#E2E8F0'
        lines.append(f'{false_node} [label={json.dumps(label)}, fillcolor="{fill}"];')
        data_source = abs_owners.get(nonnegative, nonnegative)
        data_color = '#15803D' if false_active else '#64748B'
        lines.append(f'{data_source} -> {false_node} [color="{data_color}", style=solid];')
        lines.append(f'{condition} [ordering=out];')
        lines.append(f'{{ rank=same; {false_node}; {negative}; }}')
        for branch, target, source, operand in (
            ('False', false_node, nonnegative, 3),
            ('True', negative, negative, 2),
        ):
            selected = (source, selector, operand) in edges
            color = '#15803D' if selected else '#C08A2A'
            lines.append(f'{condition} -> {target} [xlabel="{branch}", color="{color}", style=dashed];')
    extrema_labels = {}
    extrema_routes = {}
    order_checks = set()
    for node in graph['nodes']:
        operation = node.get('operation')
        owner = lookup.get(node.get('piecewise_owner'))
        if (simplified or operation != 'select' or owner is None
                or owner.get('operation') not in ('min', 'max')):
            continue
        selector = node['id']
        condition, yes, no = node['operands']
        if lookup[condition]['label'] != '!=':
            continue
        order_check, left, right = lookup[yes]['operands']
        order_checks.add(order_check)
        name = owner['operation'].capitalize()
        extrema_labels[yes] = f'Selected {name.lower()}'
        extrema_labels[selector] = f'Result = {name.lower()}'

        def branch(source, target, operand, value, label):
            branch_id = f'{target}_branch{operand}'
            selected = (value, target, operand) in edges
            fill = '#BBF7D0' if selected else '#E2E8F0'
            color = '#15803D' if selected else '#C08A2A'
            choice = 'True' if operand == 2 else 'False'
            lines.append(f'{branch_id} [label={json.dumps(label)}, fillcolor="{fill}"];')
            lines.append(f'{source} -> {branch_id} [xlabel="{choice}", color="{color}", style=dashed];')
            extrema_routes[target, operand] = branch_id

        color = '#15803D' if (yes, selector, 2) in edges else '#C08A2A'
        lines.append(f'{condition} -> {order_check} [xlabel="True", color="{color}", style=dashed];')
        equal_value = lookup[no]['expression'] or lookup[no]['label']
        branch(condition, selector, 3, no, f'{name} = {equal_value} (equal inputs)')
        for operand, value in ((2, left), (3, right)):
            argument = lookup[value]
            expression = extrema_labels.get(value) or argument['expression'] or argument['label']
            branch(order_check, yes, operand, value, f'{name} = {expression}')
    for node in graph['nodes']:
        if node['id'] in hidden: continue
        label = internal_labels.get(node['id'], static_node_label(node)) if not simplified else static_node_label(node)
        if node['id'] in critical and node['id'] in abs_conditions:
            label += '\nPotential nondifferentiability: argument = 0'
        label = extrema_labels.get(node['id'], label)
        if node['id'] in abs_negations:
            owner_id = node.get('piecewise_owner')
            label = (result_names.get(owner_id, 'f(x)') if composed else 'f(x)') + ' = ' + label
        if node['id'] in abs_selectors or node['id'] in sqrt_results:
            owner_id = next((owner for owner, result in abs_owners.items() if result == node['id']), node['id'])
            label = result_names.get(owner_id, 'result') + ' = selected value' if composed else 'result = f(x)'
        if node['kind'] == 'merge': label = node['label'] + ' [merge]'
        if overlay and node['id'] in overlay['values']:
            label += '\n= ' + format_nominal_value(overlay['values'][node['id']])
            count = overlay['counts'].get(node['id'], 0)
            if count > 1: label += f' ({count} evaluations; last value)'
        kind = 'output' if node['id'] in abs_selectors or node['id'] in sqrt_results else node['kind']
        color = NODE_COLORS.get(kind, '#E2E8F0')
        if overlay and node['id'] in active: color = '#BBF7D0'
        if overlay and kind == 'output' and (node['id'] not in active
                                             or node['id'] in overlay.get('failed_nodes', ())):
            color = '#E2E8F0'
        if node['id'] in critical and node['id'] not in sqrt_results: color = '#FDBA74'
        if kind == 'branch' and node['id'] not in active: color = '#EFF6FF'
        shape = 'diamond' if kind == 'comparison' else 'box'
        lines.append(f'{node["id"]} [label={json.dumps(label)}, fillcolor="{color}", shape={shape}];')
    for edge in graph['edges']:
        source = abs_owners.get(edge['source'], edge['source'])
        target = edge['target']
        if source in hidden or target in hidden:
            continue
        control = edge['kind'] == 'control'
        if not control and target in domain_operations:
            # Operand wiring comes from the stored internal graph. In
            # particular modulo's dividend feeds arithmetic, not its b==0 guard.
            continue
        if not control and target in order_checks:
            continue
        if not control and target in extrema_labels and edge['operand'] == 1:
            continue
        key = (edge['source'], edge['target'], edge.get('branch') if control else edge['operand'])
        highlighted = key in (controls if control else edges)
        color = '#15803D' if overlay and highlighted else '#C08A2A' if control else '#64748B'
        label = edge.get('branch', '') if control else ''
        roles = lookup[edge['target']].get('operand_roles', [])
        if not control and edge['operand'] <= len(roles):
            role = roles[edge['operand']-1]
            label = '' if role.startswith('argument ') else {'true_value': 'True', 'false_value': 'False'}.get(role, role)
        if not control and target in abs_conditions:
            label = ''
        if not control and target in abs_selectors:
            if edge['operand'] == 1:
                continue
            if edge['operand'] == 3:
                source = edge['target'] + '_false'
            label = ''
        if not control and target in extrema_labels:
            source = extrema_routes.get((target, edge['operand']), source)
            label = ''
        if not control and lookup[target]['kind'] in ('assignment', 'output'):
            label = ''
        if not control and target in domain_operations:
            target = f'{target}_{domain_operations[target]}_domain'
            label = ''
        style = 'dashed' if control else 'solid'
        lines.append(f'{source} -> {target} [xlabel={json.dumps(label)}, color="{color}", style={style}, penwidth={2.5 if highlighted else 1}];')
    return '\n'.join(lines + ['}'])
