"""Square-root operation and its domain and derivative branches."""

from ._operation import Operation



def internal_branches(argument):
    """Describe the real square-root paths for an arbitrary operand expression."""
    radicand = argument if argument.isidentifier() else f'({argument})'
    nodes = (
        ('domain', f'({argument}) <= 0', 'comparison'),
        ('at_zero', f'({argument}) == 0', 'comparison'),
        ('positive', f'f(x) = ({argument}) ** (1/2)', 'operation'),
        ('zero', 'f(x) = 0', 'operation'),
        ('derivative', 'No finite derivative', 'assertion'),
        ('error', 'Domain error', 'assertion'),
    )
    edges = (
        ('domain', 'positive', 'False', 'positive'),
        ('domain', 'at_zero', 'True', 'zero'),
        ('at_zero', 'zero', 'True', 'zero'),
        ('at_zero', 'error', 'False', 'negative'),
        ('positive', 'result', '', 'positive'),
        ('zero', 'result', '', 'zero'),
        ('at_zero', 'derivative', 'True', 'zero'),
    )
    return nodes, edges


OPERATION = Operation("sqrt", internal_branches=internal_branches)
