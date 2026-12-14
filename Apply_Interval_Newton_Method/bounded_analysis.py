"""Whole-action deadlines, including non-cooperative symbolic preprocessing.

Public root searches run in a local subprocess. Nested searches share its
deadline instead of starting workers. Timeout retains the original domain as
unknown; no root or smoothness certificate is fabricated. In-process callers
may use hard_timeout=False when already supervised by another bounded worker.
"""
from functools import wraps
import importlib
import inspect
import os
from pathlib import Path
import pickle
import subprocess
import sys
import tempfile
import time

from ExecutionTracing.runtime import RuntimeLimits, runtime_budget, checkpoint, BudgetExceeded, _current

_WORKER = False
EPSILON_CANDIDATE_SCHEMA = 1


def _terminate(process):
    # Windows venv launchers can own a base-Python child. Kill the worker
    # process tree before waiting, otherwise that child retains file handles
    # and continues symbolic work after its launcher has exited.
    if process.poll() is None:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)


def _unknown(arguments, mode, reason):
    from .vector_newton import box_intervals, exact_box
    graph = arguments.get('graph', {})
    bounds = arguments.get('input_domains', arguments.get('bounds', {}))
    initial = exact_box(box_intervals(bounds))
    names = list(initial)
    result = dict(mode=mode, status='UNRESOLVED', reason=reason, variables=names,
                  equations=[], initial_box=initial, box=initial, certified_boxes=[],
                  excluded_boxes=[], unresolved_boxes=[dict(box=initial, reason=reason, root_verified=False)],
                  newton_checks=[], history=[], root_verified=False, unique=False,
                  existence_certificate=None, search_complete=False, subdivisions=0,
                  iterations=0, tolerance_reached=False, timed_out=True,
                  jacobian_shape=None, system_type='unclassified',
                  scope='The full input domain remains unresolved; no root or C1 certificate was established.')
    if mode == 'workflow':
        result['mode'] = 'vector_roots' if arguments.get('task') == 'Coupled roots' else 'vector_boxes'
    if mode == 'simultaneous_roots':
        result.update(mode='coupled_boundary_roots', status='INCOMPLETE', R=[],
                      U=result['unresolved_boxes'], diagnostics=[reason], equation_semantics='simultaneous')
    if mode == 'epsilon_candidates':
        result.update(mode='vector_interval_candidates', region_kind='epsilon_candidates',
            workflow_step=5, task='Form candidate input intervals', candidate_boxes=[],
            epsilon=str(arguments.get('epsilon', '0.1')), excluded_neighborhoods=[],
            complete=False, selection='all_boxes', c1_certified=False, trust_region_status='NOT_VERIFIED',
            nominal_point_in_candidates=False, newton_coverage_used=True,
            newton_coverage_complete=not (arguments.get('boundary_coverage') or {}).get('incomplete', True),
            scope='Candidate formation exceeded its deadline. No input region is certified.')
    if mode == 'path_region':
        result.update(mode='vector_interval_candidates',region_kind='nominal_path',selection='full_domain',
            candidate_boxes=[],different_path_boxes=[],unsafe_boxes=[],complete=False,domain_covered=True,
            resolution=str(arguments.get('resolution','0.1')),c1_certified=False,excluded_neighborhoods=[],
            workflow_step=5,task='Determine the verified trust region',trust_region_status='UNKNOWN',
            nominal_point_certified=False,newton_coverage_used=arguments.get('boundary_coverage') is not None,
            newton_boundary_enclosures=len((arguments.get('boundary_coverage') or {}).get('root_vectors', [])),
            newton_coverage_complete=(not arguments['boundary_coverage'].get('incomplete', False)
                                     if arguments.get('boundary_coverage') is not None else None),
            boundary_guided_subdivisions=0)
    if mode == 'joint':
        if arguments.get('roots_only'):
            result.update(mode='vector_boundary_roots', dimension=len(names), incomplete=True,
                boundary_errors=[dict(reason=reason)], boundary_searches=[],
                root_vectors=[dict(box=initial, equation='Unresolved boundary coverage',
                                   root_variables=names, status='UNRESOLVED', root_verified=False)])
        else:
            result.update(mode='vector_boxes', interval_box=initial, interval_box_status='UNRESOLVED',
                          interval_box_matrix=list(initial.values()), dimension=len(names),
                          jacobian_matrix=[], scope='The full input box remains unresolved.')
    return result


def bounded_analysis(mode):
    def decorate(function):
        signature = inspect.signature(function)

        @wraps(function)
        def call(*args, **kwargs):
            hard_timeout = kwargs.pop('hard_timeout', True)
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            seconds = bound.arguments.get('max_seconds', 60)
            if mode == 'simultaneous_roots':
                import math
                try:
                    valid_seconds = math.isfinite(float(seconds)) and float(seconds) > 0
                except (ValueError, TypeError, OverflowError):
                    valid_seconds = False
                if not valid_seconds:
                    return dict(mode='coupled_boundary_roots', status='INVALID_INPUT',
                        reason='Time budget must be finite and positive.', R=[], U=[],
                        certified_boxes=[], unresolved_boxes=[], excluded_boxes=[], newton_checks=[],
                        search_complete=False, subdivisions=0, diagnostics=[])
            limits = RuntimeLimits(seconds=seconds)
            started = time.monotonic()
            if _WORKER or not hard_timeout or _current.get() is not None:
                try:
                    with runtime_budget(limits):
                        checkpoint('analysis.action_start')
                        result = function(*args, **kwargs)
                        checkpoint('analysis.action_finish')
                except BudgetExceeded:
                    result = _unknown(bound.arguments, mode, 'The candidate-formation deadline was reached.'
                        if mode == 'epsilon_candidates' else 'The complete root-search deadline was reached.')
            else:
                result = _run(function.__module__, function.__name__, args, kwargs,
                              started + seconds, bound.arguments, mode)
            result['elapsed_seconds'] = time.monotonic()-started
            result['time_limit_seconds'] = seconds
            if 'differentiation_method' in bound.arguments:
                result['differentiation_method'] = bound.arguments['differentiation_method']
            return result

        return call
    return decorate


def _run(module, name, args, kwargs, deadline, arguments, mode):
    reason = ('The candidate-formation deadline was reached; the initial domain remains unresolved.'
              if mode == 'epsilon_candidates' else
              'The complete root-search deadline was reached; the initial domain remains unresolved.')
    with tempfile.TemporaryDirectory(prefix='interval-newton-') as directory:
        request = Path(directory)/'request.pkl'
        output = Path(directory)/'result.pkl'
        trace = Path(directory)/'trace.txt'
        with request.open('wb') as stream:
            try:
                pickle.dump((module, name, args, kwargs, deadline, sys.path), stream)
            except (pickle.PicklingError, TypeError, AttributeError) as error:
                raise ValueError('Bounded analysis requires serializable arguments. Use a module-level validator, '
                                 'or hard_timeout=False inside an already supervised caller.') from error
        remaining = deadline-time.monotonic()
        if remaining <= 0:
            return _unknown(arguments, mode, reason)
        with trace.open('w', encoding='utf-8') as stream:
            process = subprocess.Popen([sys.executable, '-m', 'ExecutionTracing.analysis_worker', str(request), str(output)],
                cwd=str(Path(__file__).resolve().parents[1]), stdout=stream, stderr=stream,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            try:
                process.wait(timeout=max(.001, deadline-time.monotonic()))
            except subprocess.TimeoutExpired:
                _terminate(process)
                return _unknown(arguments, mode, reason)
            finally:
                _terminate(process)
        if not output.exists():
            # A worker crash is unknown, never an empty root set.
            return _unknown(arguments, mode, 'Root-search worker exited without a result.')
        with output.open('rb') as stream:
            payload = pickle.load(stream)
        if 'error' in payload:
            raise ValueError(payload['error'])
        # Bound diagnostic output separately; complete calculations remain in
        # the structured history returned by the solver.
        with trace.open('r', encoding='utf-8', errors='replace') as stream:
            diagnostic = stream.read(65536)
        if diagnostic:
            print(diagnostic, end='', flush=True)
        return payload['result']


def _worker(request, output):
    global _WORKER
    _WORKER = True
    with open(request, 'rb') as stream:
        module, name, args, kwargs, deadline, search_path = pickle.load(stream)
    sys.path[:] = search_path
    # -m executes this file as __main__; publish the flag on the canonical
    # module used by decorators imported by the solver.
    canonical = importlib.import_module('Apply_Interval_Newton_Method.bounded_analysis')
    canonical._WORKER = True
    try:
        remaining = deadline-time.monotonic()
        if remaining <= 0:
            raise BudgetExceeded({'reason': 'Worker startup used the action budget.'})
        with runtime_budget(RuntimeLimits(seconds=remaining)):
            result = getattr(importlib.import_module(module), name)(*args, **kwargs)
        payload = dict(result=result)
    except BudgetExceeded:
        # Parent timeout handling conservatively restores the whole domain.
        return
    except Exception as error:
        payload = dict(error=f'{type(error).__name__}: {error}')
    with open(output, 'wb') as stream:
        pickle.dump(payload, stream)


if __name__ == '__main__' and len(sys.argv) == 4 and sys.argv[1] == '--worker':
    _worker(sys.argv[2], sys.argv[3])
