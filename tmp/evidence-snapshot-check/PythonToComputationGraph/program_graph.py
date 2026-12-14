"""Static scalar data/control graph. Construction never evaluates arithmetic.

Branches retain both alternatives; loop-carried values are represented by
cyclic merge nodes rather than nominal unrolling. This is a visualization
representation, not an input to the numerical verifier.
"""
import ast
from .graph_builder import GraphConstructionError, _BINARY, _COMPARE, _CALLS, return_components
from .input_parser import extract_numeric_literal
from .operations import OPERATIONS
from .scalar_operations import identify_scalar_operation


def source_key(node, kind, label):
    return [getattr(node, 'lineno', None), getattr(node, 'col_offset', None),
            getattr(node, 'end_lineno', None), getattr(node, 'end_col_offset', None), kind, label]


class ProgramGraphBuilder:
    def __init__(self, source, max_nodes):
        self.source, self.max_nodes = source, max_nodes
        self.nodes, self.edges, self.guards = [], [], []
        self.env = {}
        self.math_aliases, self.call_aliases = {'math'}, {}
        self.loops = []

    def fail(self, node, reason):
        raise GraphConstructionError(f"Line {getattr(node, 'lineno', 0)}: {reason}")

    def edge(self, source, target, kind='data', operand=None, **details):
        if kind == 'control':
            details.setdefault('relation', 'dependency')
        self.edges.append(dict(source=source, target=target, kind=kind, operand=operand, **details))

    def add(self, kind, label, syntax=None, operands=(), **details):
        if len(self.nodes) >= self.max_nodes:
            raise GraphConstructionError('Program graph node budget exhausted.')
        key = source_key(syntax, kind, label)
        node = dict(id=f's{len(self.nodes)}', kind=kind, label=label, value=None,
                    line=getattr(syntax, 'lineno', None), source_key=key,
                    expression=ast.get_source_segment(self.source, syntax) if syntax else None,
                    **details)
        self.nodes.append(node)
        for position, dependency in enumerate(operands, 1):
            self.edge(dependency, node['id'], operand=position)
        for guard, branch in self.guards:
            self.edge(guard, node['id'], 'control', branch=branch)
        return node['id']

    def expr(self, node):
        if isinstance(node, ast.Name):
            if node.id not in self.env:
                self.env[node.id] = self.add('unresolved', node.id, node)
            return self.env[node.id]
        if isinstance(node, ast.Constant) and type(node.value) in (int, float, bool):
            return self.add('constant', repr(node.value), node)
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id in self.math_aliases and node.attr in ('pi', 'e', 'tau')):
            return self.add('constant', 'math.' + node.attr, node)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return self.add('operation', _BINARY[type(node.op)][0], node,
                            [self.expr(node.left), self.expr(node.right)])
        if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub, ast.Not):
            return self.add('operation', {ast.UAdd:'+', ast.USub:'-', ast.Not:'not'}[type(node.op)],
                            node, [self.expr(node.operand)])
        if isinstance(node, ast.Compare):
            left, comparisons = self.expr(node.left), []
            for comparison_index, (operator, right) in enumerate(zip(node.ops, node.comparators)):
                if type(operator) not in _COMPARE:
                    self.fail(node, 'Unsupported comparison.')
                # Later comparisons in a chain execute only if earlier ones pass.
                prior = list(self.guards)
                self.guards.extend((comparison, 'true') for comparison in comparisons)
                right = self.expr(right)
                comparisons.append(self.add('comparison', _COMPARE[type(operator)][0], node, [left, right], comparison_index=comparison_index))
                self.guards = prior
                left = right
            return comparisons[0] if len(comparisons) == 1 else self.add('comparison', 'comparison chain', node, comparisons)
        if isinstance(node, ast.BoolOp):
            values, prior = [], list(self.guards)
            label = 'and' if isinstance(node.op, ast.And) else 'or'
            for value in node.values:
                value = self.expr(value)
                values.append(value)
                self.guards.append((value, 'true' if label == 'and' else 'false'))
            self.guards = prior
            return self.add('operation', label, node, values)
        if isinstance(node, ast.IfExp):
            condition = self.expr(node.test)
            self.guards.append((condition, 'true'))
            yes = self.expr(node.body)
            self.guards[-1] = (condition, 'false')
            no = self.expr(node.orelse)
            self.guards.pop()
            return self.add('operation', 'conditional selection', node, [condition, yes, no], operation='select')
        if isinstance(node, ast.Call):
            if node.keywords:
                self.fail(node, 'Keyword calls are unsupported.')
            name = None
            if isinstance(node.func, ast.Name):
                name = self.call_aliases.get(node.func.id, node.func.id)
                if node.func.id in self.env:
                    self.fail(node, 'Calls through variables are unsupported.')
            elif (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                  and node.func.value.id in self.math_aliases):
                name = node.func.attr
            scalar = identify_scalar_operation(node)
            if name not in _CALLS and scalar is None:
                self.fail(node, 'Only supported scalar math calls are allowed; helper calls are unsupported.')
            if ((name in ('sqrt', 'asin', 'acos', 'floor', 'ceil', 'trunc') and len(node.args) != 1)
                    or (name == 'log' and len(node.args) not in (1, 2))):
                self.fail(node, f'Invalid number of arguments to {name}.')
            operands = [self.expr(a) for a in node.args]
            operation = OPERATIONS[scalar or name]
            if operation.expand is not None:
                return self.piecewise_call(operation.name, operands, node)
            return self.add('operation', operation.name, node, operands)
        self.fail(node, f'Unsupported expression {type(node).__name__}.')

    def piecewise_call(self, operation, operands, syntax):
        """Retain both alternatives of scalar selectors without evaluating them."""
        if (operation in ('abs', 'fabs', 'relu', 'ceil', 'floor', 'trunc') and len(operands) != 1
                or operation in ('min', 'max') and len(operands) < 2):
            self.fail(syntax, f'Invalid number of arguments to {operation}.')
        start = len(self.nodes)

        def select(condition, yes, no):
            selection = self.add('operation', 'piecewise selection', operands=[condition, yes, no],
                                 operation='select', operand_roles=['condition', 'true_value', 'false_value'])
            self.nodes[int(selection[1:])]['operands'] = [condition, yes, no]
            return selection

        def expression(node_id):
            node = self.nodes[int(node_id[1:])]
            if node['kind'] in ('assignment', 'input'):
                return node['label']
            if node.get('operation') == 'select':
                return 'previous ' + operation
            return node.get('display_expression') or node['expression'] or node['label']

        def compare(relation, left, right):
            details = {}
            if operation in ('abs', 'fabs', 'relu'):
                details['display_expression'] = f'({expression(left)}) < 0'
            elif operation in ('min', 'max'):
                details['display_expression'] = f'{expression(left)} {relation} {expression(right)}'
            elif operation in ('ceil', 'floor', 'trunc'):
                details['display_expression'] = f'{expression(left)} {relation} {expression(right)}'
            if operation == 'floor' and self.nodes[int(right[1:])]['kind'] == 'operation':
                details['rounding_boundary'] = True
            return self.add('comparison', relation, operands=[left, right], **details)

        def negate(value):
            if operation == 'floor' and self.nodes[int(value[1:])]['label'] == '//':
                return self.add('operation', '-', operands=[value],
                                display_expression=f'[{expression(operands[0])}] (upper integer)')
            return self.add('operation', '-', operands=[value],
                            display_expression=f'-({expression(value)})')

        def apply(label, arguments):
            display = (f'[{expression(arguments[0])}]' if label == '//' and operation != 'floor'
                       else f'({expression(arguments[0])}) {label} ({expression(arguments[1])})')
            node_id = self.add('operation', label, operands=arguments, display_expression=display)
            self.nodes[int(node_id[1:])]['operands'] = list(arguments)
            if label == '%':
                self.nodes[int(node_id[1:])]['rounding_boundary'] = True
            return node_id

        selection = OPERATIONS[operation].expand(
            operands, lambda value: self.add('constant', str(value)), compare, negate, select, apply)
        owner = self.add('operation', operation, syntax, operands, operation=operation,
                         operand_roles=[f'argument {i+1}' for i in range(len(operands))],
                         piecewise_result=selection)
        self.edge(selection, owner, operand=len(operands)+1)
        for internal in self.nodes[start:-1]:
            internal['piecewise_owner'] = owner
        return owner

    def assign(self, target, dependency, statement):
        if not isinstance(target, ast.Name):
            self.fail(target, 'Only scalar assignments are supported.')
        self.env[target.id] = self.add('assignment', target.id, statement, [dependency])

    def merge(self, environments, syntax):
        merged = {}
        for name in sorted(set().union(*(env.keys() for env in environments))):
            sources = []
            for env in environments:
                source = env.get(name)
                if source is None:
                    source = self.add('unresolved', name + ' (unbound)', syntax)
                if source not in sources:
                    sources.append(source)
            merged[name] = sources[0] if len(sources) == 1 else self.add('merge', name, syntax, sources)
        return merged

    def block(self, statements, overrides=(), initialized=None):
        guards = list(self.guards)
        try:
            return self._block(statements, overrides, initialized)
        finally:
            self.guards = guards

    def _block(self, statements, overrides=(), initialized=None):
        initialized = set() if initialized is None else initialized
        for statement in statements:
            if isinstance(statement, (ast.Import, ast.ImportFrom)):
                if isinstance(statement, ast.Import):
                    for alias in statement.names:
                        if alias.name != 'math': self.fail(statement, 'Only math imports are supported.')
                        self.math_aliases.add(alias.asname or 'math')
                elif statement.module == 'math' and statement.level == 0:
                    for alias in statement.names:
                        if alias.name not in _CALLS: self.fail(statement, 'Unsupported math import.')
                        self.call_aliases[alias.asname or alias.name] = alias.name
                else: self.fail(statement, 'Only math imports are supported.')
            elif isinstance(statement, ast.FunctionDef):
                continue
            elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str):
                continue
            elif isinstance(statement, (ast.Assign, ast.AnnAssign)):
                targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                pending = []
                for target in targets:
                    if (isinstance(target, ast.Name) and target.id in overrides
                            and target.id not in initialized and extract_numeric_literal(statement.value) is not None):
                        initialized.add(target.id)
                    else: pending.append(target)
                if pending:
                    dependency = self.expr(statement.value)
                    for target in pending: self.assign(target, dependency, statement)
            elif isinstance(statement, ast.AugAssign) and type(statement.op) in _BINARY:
                if not isinstance(statement.target, ast.Name): self.fail(statement, 'Only scalar assignments are supported.')
                dependency = self.add('operation', _BINARY[type(statement.op)][0], statement,
                                      [self.expr(statement.target), self.expr(statement.value)])
                self.assign(statement.target, dependency, statement)
            elif isinstance(statement, ast.If):
                condition, before = self.expr(statement.test), dict(self.env)
                self.guards.append((condition, 'true'))
                yes_live = self.block(statement.body, overrides, set(initialized))
                yes = dict(self.env)
                self.env = dict(before)
                self.guards[-1] = (condition, 'false')
                no_live = self.block(statement.orelse, overrides, set(initialized))
                no = dict(self.env)
                self.guards.pop()
                live = ([yes] if yes_live else []) + ([no] if no_live else [])
                if not live: return False
                self.env = self.merge(live, statement)
                # Guard following statements when only one branch continues.
                if yes_live != no_live:
                    self.guards.append((condition, 'true' if yes_live else 'false'))
            elif isinstance(statement, (ast.For, ast.While)):
                if not self.loop(statement, overrides, initialized): return False
            elif isinstance(statement, ast.Return):
                components = return_components(statement)
                dependencies = [self.expr(item) for _, item in components]
                for (label, _), dependency in zip(components, dependencies):
                    self.add('output', label, statement, [dependency])
                return False
            elif isinstance(statement, (ast.Break, ast.Continue)):
                if not self.loops: self.fail(statement, 'Break or continue outside a loop.')
                event = 'break' if isinstance(statement, ast.Break) else 'continue'
                control = self.add('control', event, statement)
                self.loops[-1][event].append((dict(self.env), control))
                return False
            elif isinstance(statement, ast.Assert):
                self.add('assertion', 'assert', statement, [self.expr(statement.test)])
            elif isinstance(statement, ast.Expr): self.expr(statement.value)
            elif isinstance(statement, ast.Pass): pass
            else: self.fail(statement, f'Unsupported statement {type(statement).__name__}.')
        return True

    def loop(self, statement, overrides, initialized):
        before, prior = dict(self.env), list(self.guards)
        assigned = {n.id for item in statement.body for n in ast.walk(item)
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        is_for = isinstance(statement, ast.For)
        range_operands, target_name, nonempty = None, None, False
        if is_for:
            call = statement.iter
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                    and call.func.id == 'range' and not call.keywords
                    and 1 <= len(call.args) <= 3):
                self.fail(statement, 'For loops require range(...) with one to three arguments.')
            if not isinstance(statement.target, ast.Name):
                self.fail(statement, 'For loops require a scalar target.')
            target_name = statement.target.id
            assigned.discard(target_name)
            range_operands = [self.expr(a) for a in call.args]
            literals = [extract_numeric_literal(a) for a in call.args]
            if all(v is not None and v.is_integer() for v in literals):
                values = [int(v) for v in literals]
                start, stop, step = ((0, values[0], 1) if len(values) == 1 else
                                     (*values, 1) if len(values) == 2 else values)
                if step == 0: self.fail(statement, 'Range step must be nonzero.')
                nonempty = start < stop if step > 0 else start > stop

        entry = self.add('control', 'loop entry', statement, flow_role='loop_entry')
        phis = {}
        for name in sorted(assigned):
            initial = before.get(name)
            if initial is None:
                initial = self.add('unresolved', name + ' (unbound before loop)', statement)
            phi = self.add('merge', name + ' (loop)', statement, merge_role='loop_phi')
            self.edge(initial, phi, operand=1, incoming='entry', predecessor=entry)
            phis[name] = phi
            self.env[name] = phi
        if is_for:
            guard = self.add('iteration', 'range index', statement, range_operands)
            self.assign(statement.target, guard, statement)
            index_value = self.env[target_name]
        else:
            guard = self.expr(statement.test)
        self.edge(entry, guard, 'control', branch='enter', relation='flow')
        self.guards = list(prior) + [(guard, 'iteration' if is_for else 'true')]
        context = {'break': [], 'continue': []}
        self.loops.append(context)
        try:
            # Retain the surviving branch guards until the normal latch is made.
            falls_through = self._block(statement.body, overrides, set(initialized))
            normal_back = dict(self.env)
            latch = self.add('control', 'next iteration', statement, flow_role='loop_latch') if falls_through else None
        finally:
            self.loops.pop()
            self.guards = list(prior)
        back = ([(normal_back, latch, 'backedge')] if falls_through else [])
        back += [(env, control, 'continue') for env, control in context['continue']]
        for name, phi in phis.items():
            for index, (env, predecessor, role) in enumerate(back, 2):
                self.edge(env.get(name, phi), phi, operand=index,
                          incoming=role, predecessor=predecessor)
        if latch:
            self.edge(latch, guard, 'control', branch='next', relation='flow')
            # Completion follows the final assignment, not merely its guards.
            for dependency in set(normal_back.values()) - set(phis.values()):
                self.edge(dependency, latch, 'control', branch='complete', relation='flow')
        for _, control in context['continue']:
            self.edge(control, guard, 'control', branch='continue', relation='flow')

        exhausted = self.add('control', 'loop exhausted', statement, flow_role='loop_exhausted')
        self.edge(guard, exhausted, 'control', branch='exhausted' if is_for else 'false', relation='flow')
        self.env = {**before, **phis}
        if is_for:
            # The body may reassign the index variable; retain its final value,
            # while the next iteration still obtains its index from range.
            index_paths = [(env.get(target_name, index_value), predecessor, role)
                           for env, predecessor, role in back]
            index_sources = list(dict.fromkeys(value for value, _, _ in index_paths))
            last_index = index_sources[0] if len(index_sources) == 1 else index_value
            if len(index_sources) > 1:
                last_index = self.add('merge', target_name + ' (last iteration)', statement,
                                      merge_role='loop_index_state')
                for position, (value, predecessor, role) in enumerate(index_paths, 1):
                    self.edge(value, last_index, operand=position,
                              incoming=role, predecessor=predecessor)
            if nonempty:
                self.env[target_name] = last_index
            else:
                initial = before.get(target_name)
                if initial is None:
                    initial = self.add('unresolved', target_name + ' (unbound if zero iterations)', statement)
                final_index = self.add('merge', target_name + ' (loop exit)', statement, merge_role='loop_index_exit')
                self.edge(initial, final_index, operand=1, incoming='zero_iterations', predecessor=entry)
                self.edge(last_index, final_index, operand=2, incoming='iterated', predecessor=exhausted)
                self.env[target_name] = final_index
        self.guards = list(prior) + [(exhausted, 'normal')]
        normal_live = self._block(statement.orelse, overrides, set(initialized))
        normal = dict(self.env)
        normal_completion = None
        if normal_live:
            normal_completion = self.add('control', 'normal loop completion', statement,
                                         flow_role='loop_normal_exit')
            else_lines = {n.lineno for item in statement.orelse for n in ast.walk(item)
                          if hasattr(n, 'lineno')}
            for dependency in set(normal.values()):
                if self.nodes[int(dependency[1:])].get('line') in else_lines:
                    self.edge(dependency, normal_completion, 'control', branch='complete', relation='flow')
        self.guards = list(prior)
        exit_node = self.add('control', 'loop exit', statement, flow_role='loop_exit')
        exits, predecessors = [], []
        if normal_live:
            exits.append(normal)
            predecessors.append(normal_completion)
            self.edge(normal_completion, exit_node, 'control', branch='normal', relation='flow')
        for env, control in context['break']:
            exits.append(env)
            predecessors.append(control)
            self.edge(control, exit_node, 'control', branch='break', relation='flow')
        self.guards = list(prior) + [(exit_node, 'after_loop')]
        merge_start = len(self.nodes)
        self.env = self.merge(exits, statement) if exits else dict(before)
        for node in self.nodes[merge_start:]:
            if node['kind'] == 'merge':
                node['merge_role'] = 'loop_exit'
                node['incoming_paths'] = [dict(predecessor=p, value=env.get(node['label']))
                                          for p, env in zip(predecessors, exits)]
        return bool(exits)

def build_program_graph(source, input_names=(), entry_point=None, max_nodes=2000):
    """Construct all supported branches without nominal numerical execution."""
    if len(source) > 1000000:
        raise GraphConstructionError('Source exceeds resource limit (1000000 characters).')
    tree = ast.parse(source)
    builder = ProgramGraphBuilder(source, max_nodes)
    names = list(input_names)
    body = tree.body
    if entry_point is not None:
        definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == entry_point]
        if len(definitions) != 1: raise GraphConstructionError('Select one unambiguous function.')
        function = definitions[0]
        if function.decorator_list or function.args.vararg or function.args.kwarg:
            raise GraphConstructionError('Decorators and variadic functions are unsupported.')
        names = [a.arg for a in function.args.posonlyargs + function.args.args + function.args.kwonlyargs]
        builder.block([n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))])
        body = function.body
    for name in names:
        builder.env[name] = builder.add('input', name)
    builder.block(body, names if entry_point is None else ())
    if entry_point is None:
        consumed = {e['source'] for e in builder.edges if e['kind'] == 'data'}
        for name, node in builder.env.items():
            if node not in consumed: builder.add('output', name, operands=[node])
    from .internal_graphs import with_operation_internals
    return with_operation_internals(dict(representation='static_program', source=source, entry_point=entry_point,
                input_names=names, nodes=builder.nodes, edges=builder.edges,
                outputs=[n['id'] for n in builder.nodes if n['kind'] == 'output'],
                scope='Static scalar program graph; branches retained and loops represented cyclically.'))
