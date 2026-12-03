"""Discover nominal-input candidates from Python source without executing it."""
import ast
import math
from .scalar_operations import identify_scalar_operation


def select_analysis_function(source: str, functions: dict) -> str | None:
    """Choose main, a sole function, or a unique caller without UI selection.

    Ambiguous files require a main function rather than silently analyzing an
    arbitrary function. Script mode is selected when there are no functions.
    """
    if not functions:
        return None
    if 'main' in functions:
        return 'main'
    if len(functions) == 1:
        return next(iter(functions))
    tree = ast.parse(source)
    called_functions = {
        node.func.id for definition in tree.body
        if isinstance(definition, ast.FunctionDef)
        for node in ast.walk(definition)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and identify_scalar_operation(node) is None
    }
    root_functions = [name for name in functions if name not in called_functions]
    if len(root_functions) == 1:
        return root_functions[0]
    raise ValueError('Multiple independent functions found. Define a main function to identify which computation to analyze.')


def extract_numeric_literal(node: ast.AST | None) -> float | None:
    """Extract finite numeric defaults without evaluating nonnumeric literals."""
    # Only literal numbers and one unary sign can supply a scalar default.
    # Avoid building containers or traversing arbitrary literal expressions.
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        sign = -1 if isinstance(node.op, ast.USub) else 1
        node = node.operand
    if not isinstance(node, ast.Constant) or type(node.value) not in (int, float):
        return None
    try:
        value = sign * float(node.value)
        return value if math.isfinite(value) else None
    except (ValueError, OverflowError):
        return None


def extract_input_parameters(source: str) -> tuple[dict, dict]:
    """Return function parameter definitions and module-level numeric inputs.

    Function entries retain parameter defaults and flag variadic signatures.
    Required or nonnumeric defaults are represented by None for UI entry.
    """
    tree = ast.parse(source)
    functions, script_inputs = {}, {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            if node.name in functions:
                raise ValueError(f'Duplicate function name: {node.name}')
            args = node.args
            positional = args.posonlyargs + args.args
            defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
            parameters = {
                argument.arg: extract_numeric_literal(default)
                for argument, default in zip(positional, defaults)
            }
            parameters.update({
                argument.arg: extract_numeric_literal(default)
                for argument, default in zip(args.kwonlyargs, args.kw_defaults)
            })
            functions[node.name] = {
                'inputs': parameters,
                'variadic': bool(args.vararg or args.kwarg),
            }
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = extract_numeric_literal(node.value)
            if value is not None:
                for target in targets:
                    if isinstance(target, ast.Name):
                        script_inputs.setdefault(target.id, value)
    return functions, script_inputs


def infer_function_call_inputs(source: str, entry_point: str) -> dict:
    """Prefill inputs from one unambiguous top-level call without executing code.

    Resolve only numeric literals and preceding literal assignments. Unknown
    passed arguments remain empty, and differing calls never choose arbitrary
    nominal values. Explicit sidebar edits remain authoritative.
    """
    tree=ast.parse(source)
    definition=next((node for node in tree.body
                     if isinstance(node,ast.FunctionDef) and node.name==entry_point),None)
    if definition is None: return {}
    positional=[arg.arg for arg in definition.args.posonlyargs+definition.args.args]
    allowed=set(positional+[arg.arg for arg in definition.args.kwonlyargs])
    positional_only={arg.arg for arg in definition.args.posonlyargs}
    known={}
    candidates=[]
    def value(node):
        if isinstance(node,ast.Name): return known.get(node.id)
        return extract_numeric_literal(node)
    for statement in tree.body:
        expression=(statement.value if isinstance(statement,(ast.Assign,ast.AnnAssign,ast.Expr)) else None)
        if (isinstance(expression,ast.Call) and isinstance(expression.func,ast.Name)
                and expression.func.id==entry_point):
            call=expression
            if len(call.args)>len(positional) or any(isinstance(arg,ast.Starred) for arg in call.args):
                return {}
            bound={name:value(arg) for name,arg in zip(positional,call.args)}
            for keyword in call.keywords:
                if keyword.arg not in allowed or keyword.arg in positional_only or keyword.arg in bound:
                    return {}
                bound[keyword.arg]=value(keyword.value)
            candidates.append(bound)
        if isinstance(expression,ast.Call):
            # Calls can mutate module state; do not carry bindings past them.
            known.clear()
        if isinstance(statement,(ast.Assign,ast.AnnAssign)):
            targets=statement.targets if isinstance(statement,ast.Assign) else [statement.target]
            numeric=value(statement.value)
            for target in targets:
                if isinstance(target,ast.Name):
                    known[target.id]=numeric
        elif isinstance(statement,ast.AugAssign) and isinstance(statement.target,ast.Name):
            known.pop(statement.target.id,None)
        elif isinstance(statement,(ast.If,ast.For,ast.While,ast.Try,ast.With)):
            # Conditional mutations cannot safely supply a literal prefill.
            for node in ast.walk(statement):
                if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)):
                    known.pop(node.id,None)
    if candidates and all(candidate==candidates[0] for candidate in candidates):
        return candidates[0]
    return {}
