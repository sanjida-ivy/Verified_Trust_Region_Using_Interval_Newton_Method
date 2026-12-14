"""Loop presentation helpers; leave the analysis graph untouched."""
import ast
import json
from PythonToComputationGraph.graph_renderer import static_node_label, readable_branches


def find_loops(graph):
    tree = ast.parse(graph['source'])
    body = tree
    if graph.get('entry_point'):
        body = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == graph['entry_point'])
    return sorted((n for n in ast.walk(body) if isinstance(n, (ast.For, ast.While))),
                  key=lambda n: n.lineno)


def loop_title(loop):
    return f'Line {loop.lineno}: ' + ast.unparse(loop).splitlines()[0]


def iteration_records(trace):
    """Separate loop invocations and retain nested events in their parents."""
    stack, records = [], []
    for event in trace:
        kind = event['event']
        if kind == 'loop_enter':
            stack.append({'line': event['line'], 'invocation': event['sequence'], 'active': None})
        elif kind == 'iteration' and 'iteration' in event and stack:
            frame = stack[-1]
            record = dict(line=frame['line'], invocation=frame['invocation'],
                          iteration=event['iteration'], events=[])
            records.append(record)
            frame['active'] = record
        elif kind == 'iteration_end' and stack:
            stack[-1]['active'] = None
        elif kind == 'loop_exit' and stack:
            stack.pop()
        for frame in stack:
            if frame['active'] is not None and ('node_id' in event or kind in ('break', 'continue')):
                frame['active']['events'].append(event)
    return records


def iteration_overlay(overlay, record, graph):
    mapping = overlay['runtime_to_program']
    active, values = set(), {}
    for event in record['events']:
        target = mapping.get(event.get('node_id'))
        if target:
            active.add(target)
            values[target] = event['value']
        if event['event'] in ('break', 'continue'):
            active.update(n['id'] for n in graph['nodes']
                          if n['kind'] == 'control' and n['line'] == event['line'])
    return dict(overlay, nodes=sorted(active), values=values,
                edges=[e for e in overlay['edges'] if e[1] in active],
                controls=[e for e in overlay['controls'] if e[1] in active])


def readable_loop_graph(graph):
    """Project bookkeeping into labelled routes; retain every data operation."""
    graph = dict(graph, nodes=[dict(n) for n in graph['nodes']],
                 edges=[dict(e) for e in graph['edges']])
    # A shared header value needs no extra analysis phi, but showing a final
    # value makes the false-condition exit visible in the readable diagram.
    original = {n['id']: n for n in graph['nodes']}
    loops = {loop.lineno: loop for loop in find_loops(graph)}
    for phi in list(graph['nodes']):
        if phi.get('merge_role') != 'loop_phi': continue
        loop = loops[phi['line']]
        consumers = [e for e in graph['edges'] if e['kind'] == 'data' and e['source'] == phi['id']
                     and (original[e['target']].get('line') or 0) > loop.end_lineno]
        if not consumers: continue
        exit_node = next(n for n in graph['nodes'] if n.get('flow_role') == 'loop_exit' and n['line'] == phi['line'])
        key = 'view_final_' + phi['id']
        graph['nodes'].append(dict(phi, id=key, label=phi['label'].replace(' (loop)', ''),
            merge_role='loop_exit', incoming_paths=[dict(predecessor=e['source'], value=phi['id'])
                for e in graph['edges'] if e['kind'] == 'control' and e['target'] == exit_node['id']
                and e.get('relation') == 'flow']))
        for edge in consumers: edge['source'] = key
        graph['edges'].append(dict(source=phi['id'], target=key, kind='data', operand=1))
    nodes = {n['id']: n for n in graph['nodes']}
    hidden = {key for key, n in nodes.items() if n.get('flow_role') or
              (n['kind'] == 'control' and n['label'] in ('break', 'continue'))}
    incoming = {}
    for edge in graph['edges']:
        incoming.setdefault(edge['target'], []).append(edge)

    def conditions(predecessor, seen=None):
        seen = set() if seen is None else seen
        if predecessor in seen: return []
        seen.add(predecessor)
        found = []
        for edge in incoming.get(predecessor, []):
            if edge['kind'] != 'control': continue
            source = edge['source']
            if source in hidden:
                found.extend(conditions(source, seen))
            elif nodes[source]['kind'] in ('comparison', 'iteration'):
                found.append((source, edge.get('branch', '')))
        # Inner/later predicates determine the local transfer; enclosing guards
        # remain represented along the path that leads to that predicate.
        if not found: return []
        latest = max(nodes[source].get('line') or 0 for source, _ in found)
        return list(dict.fromkeys((source, branch) for source, branch in found
                                 if (nodes[source].get('line') or 0) == latest))

    edges = []
    for edge in graph['edges']:
        if edge['source'] in hidden or edge['target'] in hidden: continue
        if edge['kind'] == 'control':
            if nodes[edge['target']]['kind'] in ('constant', 'merge', 'unresolved'): continue
            # Keep only the first operation on each guarded data path.
            siblings = {e['target'] for e in graph['edges'] if e['kind'] == 'control'
                        and e['source'] == edge['source'] and e.get('branch') == edge.get('branch')}
            queue, visited, redundant = [edge['target']], set(), False
            while queue:
                target = queue.pop()
                if target in visited: continue
                visited.add(target)
                for dependency in incoming.get(target, []):
                    if dependency['kind'] != 'data': continue
                    source = dependency['source']
                    if nodes[source]['kind'] in ('merge', 'constant', 'unresolved'): continue
                    if source in siblings:
                        redundant = True
                        break
                    queue.append(source)
                if redundant: break
            if redundant: continue
        edges.append(edge)

    def route(predecessor, target, suffix='', repeat=False):
        for source, branch in conditions(predecessor):
            label = {'true': 'True', 'false': 'False', 'exhausted': 'Exhausted'}.get(branch, branch)
            if suffix: label += ': ' + suffix
            edges.append(dict(source=source, target=target, kind='control', operand=None, branch=label,
                              route_highlights=(source, predecessor), repeat=repeat))

    for node in graph['nodes']:
        if node.get('merge_role') == 'loop_exit':
            for path in node.get('incoming_paths', []):
                predecessor = path['predecessor']
                route(predecessor, node['id'], 'break' if nodes[predecessor]['label'] == 'break' else '')
            for edge in edges:
                if edge['kind'] != 'data' or edge['target'] != node['id']: continue
                paths = [path for path in node.get('incoming_paths', []) if path['value'] == edge['source']]
                exits = ['break' if nodes[path['predecessor']]['label'] == 'break' else 'normal exit' for path in paths]
                edge['display_label'] = ' / '.join(dict.fromkeys(exits))
        if node.get('merge_role') == 'loop_phi':
            for edge in incoming.get(node['id'], []):
                if edge.get('incoming') in ('backedge', 'continue'):
                    predecessor = edge['predecessor']
                    route(predecessor, node['id'], 'continue' if edge['incoming'] == 'continue' else 'repeat', repeat=True)
                    gates = conditions(predecessor)
                    condition_text = ', '.join(static_node_label(nodes[source])
                                              + ' = ' + branch for source, branch in gates)
                    edge['display_label'] = ('unchanged' if edge['source'] == node['id'] else 'updated value')
                    if condition_text: edge['display_label'] += '\n' + condition_text
    visible = []
    for key, node in nodes.items():
        if key in hidden: continue
        node = dict(node)
        if node.get('merge_role') == 'loop_phi':
            node['label'] = node['label'].replace('(loop)', '(loop merge)')
        elif node.get('merge_role') == 'loop_exit':
            node['label'] += ' (final)'
        visible.append(node)
    return dict(graph, nodes=visible, edges=edges)


def loop_graph_to_dot(graph, expanded, overlay=None, critical_ids=()):
    # Expanding a loop exposes its high-level body operations, not their recipes.
    hidden = {node['id'] for node in graph['nodes'] if node.get('piecewise_owner')}
    if hidden:
        graph = dict(graph,
                     nodes=[node for node in graph['nodes'] if node['id'] not in hidden],
                     edges=[edge for edge in graph['edges']
                            if edge['source'] not in hidden and edge['target'] not in hidden])
    graph = readable_loop_graph(graph)
    graph, overlay = readable_branches(graph, overlay)
    loops = find_loops(graph)
    nodes = {n['id']: n for n in graph['nodes']}
    owners = {}
    collapsed = {}
    for loop in loops:
        if loop.lineno in expanded:
            continue
        key = f'loop_{loop.lineno}'
        members = {n['id'] for n in nodes.values()
                   if n.get('line') and loop.lineno <= n['line'] <= loop.end_lineno}
        members.update(n['id'] for n in nodes.values() if n.get('piecewise_owner') in members)
        members -= owners.keys()
        if members:
            collapsed[key] = (loop, members)
            owners.update({member: key for member in members})
    active = set(overlay['nodes']) if overlay else set()
    critical = set(critical_ids)
    lines = ['digraph loops {', 'graph [rankdir=LR, splines=ortho, ranksep=0.9, nodesep=0.5, pad=0.3, bgcolor="transparent"];',
             'node [shape=box, style="rounded,filled", fontname="Arial"];',
             'edge [fontname="Arial", fontsize=10, color="#64748B"];']
    def add(key, label, members, shape='box', color='#EDE9FE'):
        if active.intersection(members): color = '#BBF7D0'
        if critical.intersection(members): color = '#FDBA74'
        lines.append(f'{key} [label={json.dumps(label)}, shape={shape}, fillcolor="{color}"];')
    for key, (loop, members) in collapsed.items():
        add(key, loop_title(loop) + '\nLoop body (collapsed)', members, 'box3d', '#DBEAFE')
    for key, node in nodes.items():
        if key in owners: continue
        label = static_node_label(node)
        if node['kind'] == 'merge': label = node['label'].replace('(loop)', '(previous iteration)')
        if overlay and key in overlay.get('values', {}): label += '\n= ' + str(overlay['values'][key])
        color = '#DBEAFE' if node['kind'] == 'input' else '#DCFCE7' if node['kind'] == 'output' else '#F3F4F6' if node['kind'] == 'constant' else '#EDE9FE'
        add(key, label, {key}, 'diamond' if node['kind'] == 'comparison' else 'box', color)
    seen = set()
    selected = {tuple(e) for e in (overlay or {}).get('edges', [])}
    controls = {tuple(e) for e in (overlay or {}).get('controls', [])}
    for edge in graph['edges']:
        source, target = (owners.get(edge[k], edge[k]) for k in ('source', 'target'))
        if source == target and source in collapsed: continue
        control = edge['kind'] == 'control'
        back = (not control and nodes[edge['target']]['kind'] == 'merge'
                and nodes[edge['target']].get('merge_role') == 'loop_phi' and edge['operand'] >= 2)
        label = edge.get('branch', '') if control else edge.get('display_label', 'previous iteration' if back else '')
        if control:
            label = {'true': 'True', 'false': 'False'}.get(label, label)
        signature = (source, target, label, control)
        if signature in seen: continue
        seen.add(signature)
        match = (edge['source'], edge['target'], edge.get('branch') if control else edge['operand'])
        highlight = match in (controls if control else selected)
        if edge.get('route_highlights'):
            highlight = all(key in active for key in edge['route_highlights'])
        color = '#15803D' if highlight else '#C08A2A' if control else '#64748B'
        style = 'dashed' if control else 'solid'
        constraint = ', constraint=false' if back or edge.get('repeat') else ''
        lines.append(f'{source} -> {target} [xlabel={json.dumps(label)}, color="{color}", style={style}{constraint}];')
    return '\n'.join(lines + ['}'])
