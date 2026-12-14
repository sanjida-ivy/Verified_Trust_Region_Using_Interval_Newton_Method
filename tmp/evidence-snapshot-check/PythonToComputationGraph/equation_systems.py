"""Structural input dependencies and ordered scalar/vector output systems.

Dependencies are conservative graph reachability, not symbolic derivatives.
Static graphs include alternative branches; nominal graphs describe only the
recorded path. No nominal input is substituted into an equation here.
"""
from collections import defaultdict, deque


def with_equation_systems(graph):
    """Annotate a graph, including cyclic static graphs, without changing edges."""
    nodes = graph['nodes']
    inputs = [node for node in nodes if node['kind'] == 'input']
    names = [node['label'] for node in inputs]

    def dependencies(include_control):
        reachable = {node['id']: set() for node in nodes}
        successors = defaultdict(set)
        for edge in graph['edges']:
            if edge['kind'] == 'data' or (
                include_control and edge['kind'] == 'control'
                and edge.get('relation', 'dependency') == 'dependency'
            ):
                successors[edge['source']].add(edge['target'])
        pending = deque()
        queued = set()
        for node in inputs:
            reachable[node['id']].add(node['label'])
            pending.append(node['id'])
            queued.add(node['id'])
        while pending:
            source = pending.popleft()
            queued.remove(source)
            for target in successors[source]:
                if not reachable[source].issubset(reachable[target]):
                    reachable[target].update(reachable[source])
                    if target not in queued:
                        pending.append(target)
                        queued.add(target)
        return {key: [name for name in names if name in values]
                for key, values in reachable.items()}

    data = dependencies(False)
    all_dependencies = dependencies(True)
    by_id = {node['id']: node for node in nodes}
    for node in nodes:
        node['data_input_dependencies'] = data[node['id']]
        node['input_dependencies'] = all_dependencies[node['id']]

    # Separate return statements describe alternative systems, never additional
    # simultaneous equations. Script terminal outputs form one ordered system.
    groups = {}
    for output in graph['outputs']:
        node = by_id[output]
        key = tuple(node['source_key'][:4]) if graph.get('entry_point') else ()
        groups.setdefault(key, []).append(output)
    systems = []
    for outputs in groups.values():
        systems.append({
            'input_names': list(names),
            'outputs': list(outputs),
            'shape': [len(outputs), len(names)],
            'is_square': len(outputs) == len(names),
            'components': [
                {'index': index, 'output': output,
                 'input_dependencies': all_dependencies[output],
                 'data_input_dependencies': data[output]}
                for index, output in enumerate(outputs)
            ],
        })
    return dict(graph, input_names=names, equation_system_schema=1,
                equation_systems=systems)
