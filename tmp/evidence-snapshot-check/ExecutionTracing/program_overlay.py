"""Project executed occurrences onto stable static source nodes."""
from collections import defaultdict, deque
from .execution_overlay import build_execution_overlay


def build_program_overlay(program, executed):
    if program['source'] != executed['source'] or program['entry_point'] != executed['entry_point']:
        raise ValueError('Execution does not match the program graph.')
    lookup = defaultdict(list)
    nodes = {node['id']: node for node in program['nodes']}
    for node in program['nodes']:
        lookup[(tuple(node['source_key']), node.get('comparison_index'))].append(node['id'])
    mapping, active, values, counts = {}, set(), {}, defaultdict(int)
    runtime_overlay = build_execution_overlay(executed, executed['execution_trace'])
    runtime_active = set(runtime_overlay['nodes'])
    runtime_edges = {tuple(edge) for edge in runtime_overlay['edges']}
    for node in executed['nodes']:
        if node.get('piecewise_owner'): continue
        candidates = lookup.get((tuple(node.get('source_key', ())), node.get('comparison_index')), [])
        if candidates:
            target = candidates[0]
            mapping[node['id']] = target
    # Synthetic selector nodes have no source span. Match their ordered
    # structure within the owning source operation (including loop occurrences).
    static_internals = defaultdict(list)
    runtime_internals = defaultdict(list)
    for node in program['nodes']:
        if node.get('piecewise_owner'):
            static_internals[node['piecewise_owner']].append(node)
    for node in executed['nodes']:
        if node.get('piecewise_owner'):
            runtime_internals[node['piecewise_owner']].append(node)
    for owner, internals in runtime_internals.items():
        static = static_internals.get(mapping.get(owner), [])
        if len(static) != len(internals):
            raise ValueError('Piecewise execution does not match the static graph. Rebuild the graph.')
        for actual, structural in zip(internals, static):
            if (actual['kind'], actual['label']) != (structural['kind'], structural['label']):
                raise ValueError('Piecewise operation structure differs. Rebuild the graph.')
            mapping[actual['id']] = structural['id']
    for node in executed['nodes']:
        target = mapping.get(node['id'])
        if target is not None and node['id'] in runtime_active:
            active.add(target)
            values[target] = node['value']
            counts[target] += 1
    incoming = defaultdict(list)
    runtime_nodes = {node['id']: node for node in executed['nodes']}
    for edge in program['edges']:
        if edge['kind'] == 'data': incoming[edge['target']].append(edge)
    selected = set()

    # Explicit break/continue statements are trace events rather than value nodes.
    for event in executed['execution_trace']:
        if event['event'] in ('break', 'continue'):
            for node in program['nodes']:
                if node['kind'] == 'control' and node['line'] == event['line'] and node['label'] == event['event']:
                    active.add(node['id'])
    # Structural loop-control nodes have no numerical runtime node. Project
    # their actual transitions from invocation-scoped trace events instead.
    flow_nodes = {(node['line'], node.get('flow_role')): node['id']
                  for node in program['nodes'] if node.get('flow_role')}
    def mark_flow(line, role):
        target = flow_nodes.get((line, role))
        if target:
            active.add(target)
            counts[target] += 1

    loop_stack = []
    for event in executed['execution_trace']:
        kind = event['event']
        if kind == 'loop_enter':
            loop_stack.append(dict(line=event['line'], broken=False, returning=False, transfer=None, exhausted=False))
            mark_flow(event['line'], 'loop_entry')
        elif kind == 'iteration' and 'iteration' in event and loop_stack:
            loop_stack[-1]['transfer'] = None
        elif kind in ('break', 'continue') and loop_stack:
            frame = next((frame for frame in reversed(loop_stack) if not frame['exhausted']), None)
            if frame:
                frame['transfer'] = kind
                if kind == 'break': frame['broken'] = True
        elif kind == 'loop_exhausted' and loop_stack:
            loop_stack[-1]['exhausted'] = True
            mark_flow(event['line'], 'loop_exhausted')
        elif kind == 'output':
            for frame in loop_stack: frame['returning'] = True
        elif kind == 'iteration_end' and loop_stack:
            frame = loop_stack[-1]
            if frame['transfer'] is None and not frame['returning']:
                mark_flow(frame['line'], 'loop_latch')
        elif kind == 'loop_exit' and loop_stack:
            frame = loop_stack.pop()
            if not frame['returning']:
                mark_flow(frame['line'], 'loop_exit')
                if not frame['broken']:
                    mark_flow(frame['line'], 'loop_normal_exit')

    def connect(source, target, operand):
        # Only transparent merges may bridge a runtime dependency. Never walk
        # through inactive computations or add the other side of a merge.
        queue = deque([(target, [])])
        seen = set()
        while queue:
            current, path = queue.popleft()
            if current in seen: continue
            seen.add(current)
            for edge in incoming[current]:
                if current == target and edge['operand'] != operand: continue
                if nodes[current].get('merge_role') == 'loop_exit':
                    paths = nodes[current].get('incoming_paths', [])
                    if not any(path['value'] == edge['source'] and path['predecessor'] in active
                               for path in paths):
                        continue
                step = (edge['source'], edge['target'], edge['operand'])
                if edge['source'] == source:
                    selected.update(path + [step])
                    for a, b, _ in path + [step]: active.update((a, b))
                    return
                if nodes[edge['source']]['kind'] == 'merge':
                    queue.append((edge['source'], path + [step]))

    for edge in executed['edges']:
        if (edge['kind'] == 'data' and edge['source'] in mapping and edge['target'] in mapping
                and (edge['source'], edge['target'], edge['operand']) in runtime_edges):
            operand = edge['operand']
            runtime_target = runtime_nodes[edge['target']]
            if runtime_target.get('label') == 'conditional selection' and operand == 2:
                operand = 2 if runtime_target['selected_branch'] == 'true' else 3
            connect(mapping[edge['source']], mapping[edge['target']], operand)
    controls = set()
    for edge in program['edges']:
        if edge['kind'] == 'control' and edge['source'] in active and edge['target'] in active:
            controls.add((edge['source'], edge['target'], edge.get('branch')))
    return dict(nodes=sorted(active), edges=sorted(selected), controls=sorted(controls),
                values=values, counts=dict(counts), runtime_to_program=mapping)
