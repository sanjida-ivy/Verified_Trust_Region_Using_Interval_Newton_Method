"""Public entry point for converting Python source to a nominal computation graph."""
from .graph_builder import build_computation_graph as _build_computation_graph


def build_graph(source, nominal_inputs, entry_point=None, *, runtime_limits=None, hard_timeout=False):
    """Construct a computation graph with optional runtime limits and a hard timeout.

    Numerical and subprocess support is provided by ExecutionTracing.
    """
    if hard_timeout:
        from ExecutionTracing.graph_worker import run_bounded_graph
        graph = run_bounded_graph(source,nominal_inputs,entry_point,limits=runtime_limits)
    else:
        from ExecutionTracing.runtime import runtime_budget, checkpoint
        with runtime_budget(runtime_limits, nominal_inputs):
            checkpoint('graph.start')
            graph = _build_computation_graph(source, nominal_inputs, entry_point)
            checkpoint('graph.complete')
    from pprint import pformat
    print(f"Graph construction completed. Graph has {len(graph['nodes'])} nodes and {len(graph['edges'])} edges.", flush=True)
    print(pformat(graph, sort_dicts=False), flush=True)
    return graph


