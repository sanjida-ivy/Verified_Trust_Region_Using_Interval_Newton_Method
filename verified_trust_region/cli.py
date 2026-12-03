"""Build a nominal graph and report its critical operations from a Python file."""
import argparse
import contextlib
import json
from pathlib import Path
import sys
import tokenize

from PythonToComputationGraph import build_graph
from CriticalOperationDetection import identify_critical_operations


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--entry-point', help='Function to analyze; omit for a script.')
    parser.add_argument('--inputs', required=True, help='Nominal inputs as a JSON object, e.g. {"x": 2}.')
    parser.add_argument('--output', type=Path, help='Write the graph and records as JSON.')
    args = parser.parse_args(argv)
    try:
        inputs = json.loads(args.inputs)
        if not isinstance(inputs, dict):
            raise ValueError('--inputs must be a JSON object.')
        with tokenize.open(args.source) as stream:
            source = stream.read()
        with contextlib.redirect_stdout(sys.stderr):
            graph = build_graph(source, inputs, args.entry_point, hard_timeout=True)
            print(graph)
        result = {'graph': graph, 'critical_operations': identify_critical_operations(graph)}
        encoded = json.dumps(result, indent=2)
        if args.output:
            args.output.write_text(encoded, encoding='utf-8')
        else:
            print(encoded)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
