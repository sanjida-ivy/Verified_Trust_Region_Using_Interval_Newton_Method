"""Store operation internals once; graph views only project this structure.

Existing selector recipes already create analysis nodes. Domain/formula recipes
are normalized into the same node/edge description under operation_internals.
Those descriptions do not replace the numerical primitives or execution trace.
"""
import ast
from collections import defaultdict
from copy import deepcopy

from .operations import OPERATIONS

INTERNAL_GRAPH_SCHEMA = 1


def _expression(label, kind):
    if kind == 'assertion':
        return None, None
    alias = None
    if kind == 'operation' and '=' in label:
        left, label = label.split('=', 1)
        alias = left.strip() if left.strip().isidentifier() else None
    return ast.parse(label.strip(), mode='eval').body, alias


def _primitive(tree):
    if tree is None:
        return 'annotation'
    if isinstance(tree, ast.BinOp):
        return {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/',
                ast.Pow: '**', ast.Mod: '%', ast.FloorDiv: '//'}[type(tree.op)]
    if isinstance(tree, ast.Call) and isinstance(tree.func, ast.Name):
        return {'ln': 'log', 'arcsin': 'asin', 'arccos': 'acos'}.get(tree.func.id, tree.func.id)
    if isinstance(tree, ast.Compare):
        return 'comparison'
    return type(tree).__name__.lower()


def collect_operation_internals(graph):
    """Normalize module recipes into serializable nodes, dependencies and cases."""
    incoming, groups = defaultdict(list), defaultdict(list)
    for edge in graph['edges']:
        if edge['kind'] == 'data':
            incoming[edge['target']].append((edge['operand'], edge['source']))
    for node in graph['nodes']:
        if node.get('piecewise_owner'):
            groups[node['piecewise_owner']].append(node)
    descriptions = {}
    for owner in graph['nodes']:
        if owner.get('piecewise_owner') or owner['kind'] != 'operation':
            continue
        operation = owner.get('operation', owner['label'])
        arguments = owner.get('operands')
        if arguments is None:
            arguments = [source for _, source in sorted(incoming[owner['id']])]
        if owner.get('piecewise_result'):
            members = {node['id'] for node in groups[owner['id']]}
            descriptions[owner['id']] = dict(
                operation=operation, mode='expanded', arguments=list(arguments),
                result=owner['piecewise_result'], nodes=deepcopy(groups[owner['id']]),
                edges=[dict(edge) for edge in graph['edges']
                       if edge['target'] in members])
            continue
        definition = OPERATIONS.get(operation)
        if definition is None or definition.internal_branches is None:
            continue
        placeholders = [f'_arg{i}' for i in range(len(arguments))]
        nodes, paths = definition.internal_branches(*placeholders)
        paths = list(paths)
        cases = {case for _, _, _, case in paths}
        node_cases = defaultdict(set)
        for source, target, _, case in paths:
            node_cases[source].add(case)
            node_cases[target].add(case)
        node_cases['domain'].update(cases)
        bindings = {name: f'argument_{i}' for i, name in enumerate(placeholders)}
        parsed, aliases = {}, []
        for key, label, kind in nodes:
            tree, alias = _expression(label, kind)
            parsed[key] = tree
            if alias:
                bindings[alias] = key
                aliases.append(alias)
        normalized = []
        for key, label, kind in nodes:
            tree = parsed[key]
            function_names = {id(item.func) for item in ast.walk(tree)
                              if isinstance(item, ast.Call)} if tree is not None else set()
            operands = list(dict.fromkeys(bindings[item.id] for item in ast.walk(tree)
                            if isinstance(item, ast.Name) and id(item) not in function_names
                            and item.id in bindings)) if tree is not None else []
            normalized.append(dict(id=key, label=label, kind=kind,
                                   operation=_primitive(tree), operands=operands,
                                   cases=sorted(node_cases[key])))
            # The recipe provides control routes. Add actual data dependencies
            # inferred from its operand expressions, including a/b and b*k.
            for operand in operands:
                if not any(a == operand and b == key for a, b, _, _ in paths):
                    paths.extend((operand, key, '', case) for case in sorted(node_cases[key]))
        descriptions[owner['id']] = dict(
            operation=operation, mode='guarded', arguments=list(arguments),
            placeholders=placeholders, aliases=aliases, result='result', nodes=normalized,
            edges=[dict(source=a, target=b, label=label, case=case,
                        kind='control' if label in ('True', 'False') else 'data')
                   for a, b, label, case in paths])
    return descriptions


def with_operation_internals(graph):
    """Return the graph plus structural internals, without changing analysis nodes."""
    from .equation_systems import with_equation_systems
    graph = with_equation_systems(graph)
    return dict(graph, internal_graph_schema=INTERNAL_GRAPH_SCHEMA,
                operation_internals=collect_operation_internals(graph))
