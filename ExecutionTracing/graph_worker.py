"""Graph-only subprocess runner, independent of trust-region verification."""
import json
import os
from pathlib import Path
import pickle
import subprocess
import sys
import tempfile
import time
import traceback
from PythonToComputationGraph.graph_builder import GraphConstructionError
from .runtime import RuntimeLimits


def _worker(request_path, result_path):
    from PythonToComputationGraph.graph_api import build_graph
    with open(request_path, 'rb') as stream:
        source, inputs, entry_point, limits = pickle.load(stream)
    try:
        result = {'graph': build_graph(source, inputs, entry_point, runtime_limits=limits)}
    except Exception as error:
        result = {'error': {'exception_type': type(error).__name__, 'reason': str(error),
                            'traceback': traceback.format_exc()}}
        if getattr(error, 'failed_operation', None):
            result['error']['failed_operation'] = error.failed_operation
    with open(result_path, 'wb') as stream:
        pickle.dump(result, stream)


def run_bounded_graph(source, inputs, entry_point=None, *, limits=None):
    limits = limits or RuntimeLimits()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='computation-graph-') as directory:
        request_path, result_path = Path(directory)/'request.pkl', Path(directory)/'result.pkl'
        stderr_path = Path(directory)/'stderr.txt'
        with request_path.open('wb') as stream:
            pickle.dump((source, inputs, entry_point, limits), stream)
        with stderr_path.open('w') as stderr:
            process = subprocess.Popen(
                [sys.executable, '-m', 'ExecutionTracing.graph_worker',
                 '--worker', str(request_path), str(result_path)],
                cwd=str(Path(__file__).resolve().parents[1]),
                stdout=subprocess.DEVNULL, stderr=stderr,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            timed_out = False
            try:
                process.wait(timeout=max(.001, limits.seconds-(time.monotonic()-started)))
            except subprocess.TimeoutExpired:
                timed_out = True
            finally:
                if process.poll() is None:
                    if os.name == 'nt':
                        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       timeout=2, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=2)
        if not timed_out and result_path.exists():
            with result_path.open('rb') as stream:
                result = pickle.load(stream)
            if 'graph' in result:
                return result['graph']
            raise GraphConstructionError(json.dumps(result['error']))
        raise GraphConstructionError(json.dumps({
            'status': 'TIMEOUT' if timed_out else 'ERROR',
            'reason': 'Execution deadline exceeded.' if timed_out else 'Graph worker exited without a result.',
            'elapsed_seconds': time.monotonic()-started, 'exitcode': process.returncode,
            'stderr': stderr_path.read_text(errors='replace')[-4096:]}))


if __name__ == '__main__' and len(sys.argv) == 4 and sys.argv[1] == '--worker':
    _worker(*sys.argv[2:])
