"""Execution styling data referencing existing nodes, without graph mutation."""
def build_execution_overlay(graph, events):
    lookup = {node['id']: node for node in graph['nodes']}
    active = {event['node_id'] for event in events if 'node_id' in event}
    edges = set()
    visited = set()

    def visit(node_id):
        if node_id in visited:
            return
        visited.add(node_id)
        active.add(node_id)
        node = lookup[node_id]
        incoming = [edge for edge in graph['edges'] if edge['kind']=='data' and edge['target']==node_id]
        if node.get('operation') == 'select' and len(node['operands']) == 3:
            chosen = 2 if node['selected_branch']=='true' else 3
            incoming = [edge for edge in incoming if edge['operand'] in (1, chosen)]
        for edge in incoming:
            edges.add((edge['source'], node_id, edge['operand']))
            visit(edge['source'])

    for node_id in list(active):
        visit(node_id)
    return {'nodes':sorted(active), 'edges':sorted(edges)}
