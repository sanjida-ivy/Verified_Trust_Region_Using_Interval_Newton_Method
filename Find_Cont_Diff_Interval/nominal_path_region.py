"""Full-domain interval paving of safe inputs preserving the recorded path.

Every leaf is certified same-path, proved different-path, proved unsafe, or
unresolved. No leaf is discarded because it lies in a broad root enclosure.
Closed children share faces; a finite paving may leave curved boundaries
unresolved. Pure path replay can include non-strict guard equality; retaining
a verified region additionally requires C1 smoothness and strict input-dependent
switching-boundary exclusion.
"""
from collections import deque
from fractions import Fraction
from functools import lru_cache
import time

from ExecutionTracing.runtime import (Interval, RuntimeLimits, runtime_budget, checkpoint,
    BudgetExceeded, ProvedViolation, compare, truth, evaluate_operation, _current)
from Apply_Interval_Newton_Method.vector_newton import box_intervals, exact_box
from Apply_Interval_Newton_Method.bounded_analysis import bounded_analysis


class DifferentPath(ValueError):
    """Every point reaches a guard whose decision differs from nominal."""


def _boundary_guides(coverage, initial):
    """Read Step 4 enclosures as refinement hints, never as safety proofs."""
    if coverage is None:
        return []
    if coverage.get('mode') != 'vector_boundary_roots':
        raise ValueError('Step 5 requires individual critical/branch boundary coverage from Step 4.')
    if coverage.get('initial_box') != exact_box(initial):
        raise ValueError('The domain differs from Step 4. Apply Interval Newton Method again.')
    if set(coverage.get('variables', [])) != set(initial):
        raise ValueError('The Step 4 boundary variables differ from the input domain.')
    guides = []
    for item in coverage.get('root_vectors', []):
        checkpoint('path_region.read_newton_enclosure')
        box = box_intervals(item['box'])
        if set(box) != set(initial):
            raise ValueError('Every stored boundary enclosure must contain all input coordinates.')
        names = item.get('root_variables', list(initial))
        if not set(names) <= set(initial):
            raise ValueError('A boundary enclosure names an unknown input.')
        guides.append((box, names))
    return guides


def _guided_split(active, guides, widest, resolution):
    """Prefer balanced cuts at stored boundary bounds, retaining both sides."""
    best = None
    for box, names in guides:
        checkpoint('path_region.newton_guided_split')
        if any(active[name].intersect(box[name]) is None for name in active):
            continue
        for name in names:
            interval = active[name]
            if interval.width <= resolution:
                continue
            for cut in (box[name].lo, box[name].hi):
                # Avoid almost-degenerate slivers: ordinary bisection will
                # refine those bounds under the same resolution and budgets.
                if interval.lo + interval.width/16 <= cut <= interval.hi - interval.width/16:
                    score = (abs(cut-interval.mid)/interval.width, -interval.width)
                    if best is None or score < best[0]:
                        best = (score, name, cut)
    return (best[1], best[2], True) if best is not None else (widest, active[widest].mid, False)


def determine_verified_trust_region(graph, input_domains, boundary_coverage, **settings):
    """Compatibility entry point for Step 5 epsilon candidate formation.

    The resulting input boxes require independent Step 6 verification.
    """
    from .box_exclusion import form_candidate_input_intervals
    return form_candidate_input_intervals(graph, input_domains, boundary_coverage, **settings)


def classify_path_box(graph, bounds, *, operation_evaluator=evaluate_operation):
    """Replay the nominal trace, checking guards before downstream operations."""
    box=box_intervals(bounds)
    if set(box)!=set(graph['nominal_inputs']):
        raise ValueError('Supply every nominal input interval.')
    incoming={}
    for edge in graph['edges']:
        if edge['kind']=='data':
            incoming.setdefault(edge['target'],[]).append((edge['operand'],edge['source']))
    decisions={}
    ranges=[]
    for event in graph['execution_trace']:
        if event['event']=='branch':
            decisions.setdefault(event['condition_id'],[]).append(event['taken'])
        elif event['event']=='range_bounds':
            ranges.append(event)
    values={}
    for node in graph['nodes']:
        checkpoint('path_region.replay')
        if node.get('piecewise_owner'):
            continue
        kind,key=node['kind'],node['id']
        if kind=='input':
            value=box[node['label']]
        elif kind=='constant':
            value=Interval(*map(Fraction,node['nominal_bounds']))
        else:
            refs=node.get('operands')
            if refs is None:
                refs=[ref for _,ref in sorted(incoming.get(key,[]))]
            args=[values[ref] for ref in refs]
            operation=node.get('operation',node['label'])
            if kind in ('assignment','output') and len(args)==1:
                value=args[0]
            elif kind=='iteration':
                if any(v.lo!=v.hi or v.lo.denominator!=1 for v in args):
                    raise ValueError('Range bounds must be fixed integers throughout this box.')
                value=Interval(*map(Fraction,node['nominal_bounds']))
            elif kind=='comparison':
                if refs[0]==refs[1]:
                    args=[Interval.point(0),Interval.point(0)]
                value=compare(operation,*args)
            elif kind=='operation':
                if operation in ('and','or'):
                    raise ValueError('Short-circuit boolean path paving is unsupported.')
                value=operation_evaluator(operation,args)
            else:
                raise ValueError(f'Unsupported path node: {kind}')
        values[key]=value
        for expected in decisions.get(key,[]):
            if truth(value)!=expected:
                raise DifferentPath('A reached branch decision is proved opposite to the nominal decision.')
    for event in ranges:
        for ref in event['operands']:
            value=values[ref]
            if value.lo!=value.hi or value.lo.denominator!=1:
                raise ValueError('Range bounds must be fixed integers throughout this box.')
    if not graph['outputs'] or any(key not in values for key in graph['outputs']):
        raise ValueError('No enclosing numerical output was proved.')
    from Verify.verification import _internal_selections
    if _internal_selections(graph,values)!=_internal_selections(graph):
        raise ValueError('Nominal internal selections were not proved on this box.')
    return {key:[str(values[key].lo),str(values[key].hi)] for key in graph['outputs']}


@bounded_analysis('path_region')
def find_nominal_path_region(graph, input_domains, *, resolution='0.1',
                             max_subdivisions=10000, max_seconds=60, boundary_coverage=None):
    """Partition all of D; the certified union is an inner safe-path enclosure."""
    initial=box_intervals(input_domains)
    if not initial or set(initial)!=set(graph['nominal_inputs']):
        raise ValueError('Supply a domain for every nominal input.')
    if any(not initial[name].lo<=Fraction(value)<=initial[name].hi
           for name,value in graph['nominal_inputs'].items()):
        raise ValueError('The initial domain must contain the nominal input.')
    resolution=Fraction(str(resolution))
    if resolution<=0 or type(max_subdivisions) is not int or max_subdivisions<0:
        raise ValueError('Resolution must be positive and subdivision limit nonnegative.')
    guides = _boundary_guides(boundary_coverage, initial)
    certified,different,unsafe,unresolved=[],[],[],[]
    pending=deque([initial])
    active=None
    splits=0
    guided_splits=0
    started=time.monotonic()
    @lru_cache(maxsize=4096)
    def cached_operation(operation,args):
        return evaluate_operation(operation,args)

    def operation_evaluator(operation,args):
        return cached_operation(operation,tuple(args))

    with runtime_budget(RuntimeLimits(seconds=max_seconds)):
        budget=_current.get()
        # Leave time to return the complete partition to the supervising
        # worker. Otherwise a hard kill could discard useful safe progress.
        deadline=min(started+max_seconds,budget.started+budget.limits.seconds)-.25
        try:
            while pending:
                active=pending.popleft()
                if time.monotonic()>=deadline:
                    raise BudgetExceeded({'reason':'Return the current paving before the hard deadline.'})
                checkpoint('path_region.search')
                try:
                    outputs=classify_path_box(graph,active,operation_evaluator=operation_evaluator)
                    # Definedness/path replay and C1 replay are separate proofs.
                    from Apply_Interval_Newton_Method.verification import verify_execution_box
                    verify_execution_box(graph, active)
                    certified.append(dict(box=exact_box(active),status='CERTIFIED',
                        reason='Defined outputs, C1 operations and the nominal path proved throughout this box.',
                        smoothness='YES', c1_certified=True,
                        nominal_path='YES',output_bounds=outputs))
                    active=None
                    continue
                except BudgetExceeded:
                    raise
                except DifferentPath as error:
                    different.append(dict(box=exact_box(active),status='DIFFERENT_PATH',reason=str(error)))
                    active=None
                    continue
                except ProvedViolation as error:
                    unsafe.append(dict(box=exact_box(active),status='UNSAFE',reason=str(error)))
                    active=None
                    continue
                except (ValueError,ArithmeticError,TypeError,KeyError,NotImplementedError,RecursionError) as error:
                    reason=str(error)
                widest=max(active,key=lambda name:active[name].width)
                if splits>=max_subdivisions or active[widest].width<=resolution:
                    unresolved.append(dict(box=exact_box(active),status='UNRESOLVED',reason=reason,
                        stop_reason='SUBDIVISION_LIMIT' if splits>=max_subdivisions else 'RESOLUTION_LIMIT'))
                else:
                    split_name, split_at, guided = _guided_split(active, guides, widest, resolution)
                    left,right=dict(active),dict(active)
                    left[split_name]=Interval(active[split_name].lo,split_at)
                    right[split_name]=Interval(split_at,active[split_name].hi)
                    pending.extend((left,right))
                    splits+=1
                    guided_splits+=int(guided)
                active=None
        except BudgetExceeded:
            unresolved.extend(dict(box=exact_box(box),status='UNRESOLVED',stop_reason='TIME_LIMIT',
                reason='The full-domain search time limit was reached.')
                for box in ([active] if active is not None else [])+list(pending))
    nominal_certified=any(all(Fraction(item['box'][name][0])<=Fraction(value)<=Fraction(item['box'][name][1])
        for name,value in graph['nominal_inputs'].items()) for item in certified)
    return dict(mode='vector_interval_candidates',region_kind='nominal_path',selection='full_domain',
        workflow_step=5,task='Determine the verified trust region',
        trust_region_status='VERIFIED' if nominal_certified else 'PARTIAL' if certified else 'UNKNOWN',
        newton_coverage_used=boundary_coverage is not None,newton_boundary_enclosures=len(guides),
        newton_coverage_complete=not boundary_coverage.get('incomplete', False) if boundary_coverage is not None else None,
        boundary_guided_subdivisions=guided_splits,
        variables=list(initial),initial_box=exact_box(initial),candidate_boxes=certified,
        nominal_inputs={name:str(Fraction(value)) for name,value in graph['nominal_inputs'].items()},
        nominal_point_certified=nominal_certified,
        different_path_boxes=different,unsafe_boxes=unsafe,unresolved_boxes=unresolved,
        resolution=str(resolution),subdivisions=splits,complete=not unresolved,
        domain_covered=True,c1_certified=True,excluded_neighborhoods=[],
        scope='Every retained box proves defined outputs, C1 smoothness and the nominal path; unresolved boxes are unclassified.',
        elapsed_seconds=time.monotonic()-started)
