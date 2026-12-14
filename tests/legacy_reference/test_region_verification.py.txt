"""Acceptance tests for authoritative whole-box verification and asymmetric search."""
import copy
import json
import pickle
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch
from PythonToComputationGraph import build_computation_graph as build
from CriticalOperationDetection import identify_critical_operations as detect
from ExecutionTracing.runtime import Interval as I, RuntimeLimits, BudgetExceeded
from Find_Non_Differentiable_Points.trust_region_verifier import (
    find_verified_trust_region as find, prepare_trust_region, certify_box,
    VerificationPolicy, SharedBudget,
)
from Find_Non_Differentiable_Points.trust_region_verifier import BoundaryEvaluator, METHODS
from Find_Non_Differentiable_Points.trust_region_verifier import isolate_root


class VerificationTests(unittest.TestCase):
    def setup_case(self, expression='1/x', m=None, source=None):
        m = {'x':1} if m is None else m
        source = source or 'import math\ndef f('+','.join(m)+'):\n return '+expression
        graph = build(source,m,'f')
        return graph,detect(graph)

    def run_case(self, expression='1/x', m=None, domain=None, **options):
        g,r = self.setup_case(expression,m)
        return find(g,r,domain or {n:(-2,2) for n in g['nominal_inputs']},**options)

    def test_abs_asymmetric_both_signs_and_methods(self):
        for method in METHODS:
            for nominal in (2,-2):
                r = self.run_case('abs(x)',{'x':nominal},{'x':(-10,10)},
                                  differentiation_method=method)
                self.assertTrue(r['certified'],r['reason'])
                a,b=r['region']['x']
                if nominal>0: self.assertGreater(a,0); self.assertEqual(b,10)
                else: self.assertEqual(a,-10); self.assertLess(b,0)
                self.assertNotEqual(r['radii']['x']['left'],r['radii']['x']['right'])
                self.assertFalse(r['maximal'])

    def test_closed_sqrt_and_strict_log_division(self):
        for expression in ('math.sqrt(x)','math.log(x)','1/x'):
            r=self.run_case(expression,domain={'x':(0,2)})
            self.assertTrue(r['certified'])
            self.assertEqual(r['region']['x'][1],2)
            if 'sqrt' in expression: self.assertEqual(r['region']['x'][0],0)
            else: self.assertGreater(r['region']['x'][0],0)
            self.assertEqual(r['endpoint_open']['x'],(False,False))

    def test_sqrt_nominal_boundary_and_abs_zero(self):
        for expression in ('math.sqrt(x)','abs(x)'):
            r=self.run_case(expression,{'x':0},{'x':(0,2)})
            self.assertTrue(r['certified'],r['reason'])
            if expression=='abs(x)': self.assertEqual(r['region']['x'],(0,0))

    def test_comparison_endpoint_and_equality(self):
        for op, closed in (('<',False),('<=',True),('==',True)):
            source=f'def f(x):\n if x{op}0:\n  return 1\n return 2'
            g,r=self.setup_case(m={'x':0 if op=='==' else -1},source=source)
            result=find(g,r,{'x':(-2,2)})
            self.assertTrue(result['certified'])
            if op=='==': self.assertEqual(result['region']['x'],(0,0))
            elif closed: self.assertEqual(result['region']['x'][1],0)
            else: self.assertLess(result['region']['x'][1],0)

    def test_multiple_constraints_nominal_component(self):
        source='def f(x):\n assert x>0\n assert x<=10\n return 1/(x-5)'
        g,r=self.setup_case(m={'x':2},source=source)
        result=find(g,r,{'x':(-10,12)},)
        self.assertTrue(result['certified'])
        a,b=result['region']['x']; self.assertGreater(a,0); self.assertLess(b,5)

    def test_nonlinear_intermediate_and_even_hole(self):
        for expr in ('math.log(x*x-1)','1/((x-1)**2)'):
            r=self.run_case(expr,{'x':2},{'x':(-4,4)})
            self.assertTrue(r['certified'])
            self.assertGreater(r['region']['x'][0],1)
            self.assertEqual(r['region']['x'][1],4)

    def test_coupled_cartesian_product_rejected(self):
        g,r=self.setup_case(m={'x':0,'y':0},source='def f(x,y):\n assert x+y<1\n return x-y')
        evaluator=BoundaryEvaluator(g)
        candidate=certify_box(evaluator,r,{'x':(0,F(3,4)),'y':(0,F(3,4))})
        self.assertFalse(candidate['certified'])
        result=find(g,r,{'x':(0,1),'y':(0,1)})
        self.assertTrue(result['certified']); self.assertLess(sum(b[1] for b in result['region'].values()),1)

    def test_unknown_loop_and_empty_list_still_checks_graph(self):
        g,r=self.setup_case(source='def f(x):\n for i in range(0):\n  x=x+1\n return x+1')
        self.assertFalse(r)
        result=find(g,r,{'x':(-2,2)})
        self.assertTrue(result['certified']); self.assertEqual(result['region']['x'],(1,1))
        self.assertTrue(any(not c['certified'] for c in result['checks']))

    def test_empty_list_affine_complete_outputs(self):
        r=self.run_case('x+1')
        self.assertTrue(r['certified']); self.assertEqual(r['region']['x'],(-2,2))
        self.assertTrue(r['output_enclosures'])
        self.assertGreater(r['candidate_count'],1)

    def test_unused_executed_operation_is_checked(self):
        g,r=self.setup_case(source='def f(x):\n unused=1/x\n return x+1')
        result=find(g,r,{'x':(-2,2)})
        self.assertTrue(result['certified']); self.assertGreater(result['region']['x'][0],0)

    def test_unsupported_and_incomplete_trace_unknown(self):
        g,r=self.setup_case('x+1'); evaluator=BoundaryEvaluator(g)
        operation=next(n for n in g['nodes'] if n['kind']=='operation')
        operation['operation']='unknown_operation'
        self.assertEqual(certify_box(evaluator,r,{'x':(0,2)})['status'],'UNKNOWN')
        g,r=self.setup_case(); evaluator=BoundaryEvaluator(g); evaluator.events={}
        self.assertEqual(certify_box(evaluator,r,{'x':(1,1)})['status'],'UNKNOWN')

    def test_independent_faces_fixed_inputs_nonintegral_caps(self):
        r=self.run_case('1/x+y',{'x':1,'y':0},{'x':(0,'2.123'),'y':(-3,4)},uncertain_inputs=['x'])
        self.assertEqual(r['region']['y'],(0,0)); self.assertEqual(r['region']['x'][1],F('2.123'))
        self.assertEqual(r['per_face']['x:upper']['stop_reason'],'SEARCH_LIMIT')
        r=self.run_case(domain={'x':(1,1)})
        self.assertEqual(r['region']['x'],(1,1))

    def test_budget_retains_saved_certificate_and_monotonicity(self):
        r=self.run_case(policy={'max_candidate_checks':3})
        self.assertTrue(r['certified']); self.assertFalse(r['search_complete'])
        accepted=r['combined_safe_region_list']
        for a,b in zip(accepted,accepted[1:]):
            for n in a: self.assertLessEqual(b[n][0],a[n][0]); self.assertGreaterEqual(b[n][1],a[n][1])
        self.assertEqual(r['certificate']['box'],r['region'])

    def test_artifact_integrity_and_legacy_roundtrip(self):
        g,r=self.setup_case()
        with patch('Find_Non_Differentiable_Points.trust_region_verifier.identify_critical_operations',side_effect=AssertionError('No redetection')):
            self.assertTrue(find(g,r,{'x':(1,2)})['certified'])
        for altered in ([],None):
            self.assertEqual(find(g,altered,{'x':(1,2)})['status'],'INVALID_INPUT')
        for key in ('source','entry_point','nominal_inputs','execution_trace'):
            changed=copy.deepcopy(g); changed[key]=None
            self.assertEqual(find(changed,r,{'x':(1,2)})['status'],'INVALID_INPUT')
        r[0]['operand_node_ids']=[]
        self.assertEqual(find(g,r,{'x':(1,2)})['status'],'INVALID_INPUT')
        g,r=self.setup_case()
        self.assertTrue(find(g,json.loads(json.dumps(r)),{'x':(1,2)})['certified'])
        self.assertTrue(find(g,pickle.loads(pickle.dumps(r)),{'x':(1,2)})['certified'])

    def test_backend_identity(self):
        a=self.run_case(); b=self.run_case(differentiation_method='Reverse Mode AD')
        self.assertNotEqual(a['policy_identity'],b['policy_identity'])
        self.assertEqual(b['differentiation_method'],'Reverse Mode AD')
        self.assertTrue(all(c['executed_method']=='Reverse Mode AD' for c in b['newton_checks']))

    def test_subdivision_covers_entire_parent(self):
        g,r=self.setup_case('1/(x*x-x+1)',{'x':F(1,2)})
        b=SharedBudget(VerificationPolicy())
        result=certify_box(BoundaryEvaluator(g),r,{'x':(0,1)},shared_budget=b)
        self.assertTrue(result['certified']); self.assertGreater(b.subdivisions,0)
        self.assertIn('children',result)

    def test_newton_even_root_exclusion_and_unknown(self):
        self.assertEqual(isolate_root(lambda x:((x-I.point(1)).power(2),I.point(2)*(x-I.point(1))),I(0,2))['status'],'ROOT_ENCLOSURE')
        self.assertEqual(isolate_root(lambda x:(x.power(2)+I.point(1),I.point(2)*x),I(-1,1))['status'],'NO_ROOT')
        r=isolate_root(lambda x:(I(-1,1),I(-1,1)),I(-1,1),max_steps=4)
        self.assertEqual(r['status'],'UNRESOLVED'); self.assertTrue(any(s.get('action')=='subdivide' for s in r['steps']))

    def test_forward_reverse_shared_nodes_reset_and_directional_rule(self):
        g,r=self.setup_case(m={'x':2,'y':3},source='def f(x,y):\n t=x*y\n return t*t+t')
        ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
        for method in METHODS:
            evaluator=BoundaryEvaluator(g,method)
            box={'x':(1,2),'y':(3,4)}
            value,gradient,evidence=evaluator.evaluate_with_derivatives(ref,box)
            self.assertLessEqual(gradient['x'].lo,21); self.assertGreaterEqual(gradient['x'].hi,68)
            self.assertLessEqual(gradient['y'].lo,7); self.assertGreaterEqual(gradient['y'].hi,34)
            self.assertEqual(evaluator.evaluate_with_derivatives(ref,box)[1],gradient)
            _,slope,_=evaluator.evaluate_parameterized(ref,box,{'x':I.point(2),'y':I.point(-1)})
            self.assertLessEqual(slope.lo,8); self.assertGreaterEqual(slope.hi,102)
            self.assertEqual(evidence['executed_method'],method)

    def test_derivatives_nonsmooth_unsupported_and_budget(self):
        for expression in ('abs(x)','math.sqrt(x)'):
            g,r=self.setup_case(expression,{'x':1})
            ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
            for method in METHODS:
                with self.assertRaises(ValueError): BoundaryEvaluator(g,method).evaluate_with_derivatives(ref,{'x':(0,1)})
        g,r=self.setup_case('x*x')
        ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
        for method in METHODS:
            with patch('Find_Non_Differentiable_Points.trust_region_verifier.checkpoint',side_effect=BudgetExceeded('deadline')):
                with self.assertRaises(BudgetExceeded): BoundaryEvaluator(g,method).evaluate_with_derivatives(ref,{'x':(1,2)})

    def test_placeholder_preserves_derivative_method(self):
        g,r=self.setup_case()
        result=prepare_trust_region(r,nominal_graph=g,input_domains={'x':(-2,2)},
                                   differentiation_method='Reverse Mode AD')
        self.assertFalse(result['certified'])
        self.assertEqual(result['status'],'UNAVAILABLE')
        self.assertEqual(result['differentiation_method'],'Reverse Mode AD')

    def test_worker_checkpoint_atomic_recovery(self):
        from Find_Non_Differentiable_Points.trust_region_verifier import _worker
        g,r=self.setup_case()
        with tempfile.TemporaryDirectory() as directory:
            request,output=Path(directory)/'request',Path(directory)/'output'
            with request.open('wb') as stream: pickle.dump(((g,r,{'x':(-2,2)}),{}),stream)
            _worker(request,output)
            with Path(str(output)+'.checkpoint').open('rb') as stream: recovered=pickle.load(stream)
            self.assertTrue(recovered['certified']); self.assertEqual(recovered['certificate']['box'],recovered['region'])

    def test_invalid_numeric_configuration(self):
        for policy in ({'growth_factor':1},{'max_candidate_checks':0}):
            self.assertEqual(self.run_case(policy=policy)['status'],'INVALID_INPUT')
        self.assertEqual(self.run_case(differentiation_method='invalid')['status'],'INVALID_INPUT')


    def test_nominal_statuses_and_explicit_predicates(self):
        g,r=self.setup_case('x+1')
        ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
        predicates=[{'expression':ref,'relation':'<','rhs':0}]
        result=find(g,r,{'x':(-2,2)},safety_predicates=predicates)
        self.assertFalse(result['certified']); self.assertEqual(result['status'],'INVALID_NOMINAL')
        result=find(g,r,{'x':(-2,2)},safety_predicates=[{'expression':'missing','relation':'>','rhs':0}])
        self.assertEqual(result['status'],'UNRESOLVED')
        result=find(g,r,{'x':(-2,2)},safety_predicates=[{'expression':ref,'relation':'<=','rhs':2}])
        self.assertTrue(result['certified']); self.assertLessEqual(result['region']['x'][1],1)
        self.assertIn('explicit safety predicates',result['proof_scope'])

    def test_selector_ties_and_inactive_pairwise_ties(self):
        for expr in ('min(x,2)','max(x,0)'):
            result=self.run_case(expr,{'x':2 if expr.startswith('min') else 0},{'x':(-2,3)})
            self.assertTrue(result['certified'],result['reason'])
        result=self.run_case('min(x,3,3)',{'x':1},{'x':(0,2)})
        self.assertTrue(result['certified'])

    def test_rigorous_violation_versus_zero_containing_enclosure(self):
        g,r=self.setup_case('1/x')
        evaluator=BoundaryEvaluator(g)
        self.assertEqual(certify_box(evaluator,r,{'x':(0,0)})['status'],'UNSAFE')
        self.assertFalse(certify_box(evaluator,r,{'x':(-1,1)})['certified'])
        g,r=self.setup_case('math.log(x)')
        self.assertEqual(certify_box(BoundaryEvaluator(g),r,{'x':(-2,-1)})['status'],'UNSAFE')

    def test_serialization_exact_and_infinity_explicit(self):
        from Find_Non_Differentiable_Points.trust_region_verifier import dumps_result,loads_result
        result=self.run_case()
        text=dumps_result(result)
        restored=loads_result(text)
        self.assertEqual(restored['region']['x'],list(result['region']['x']))
        self.assertEqual(restored['endpoint_open']['x'],[False,False])
        encoded=dumps_result({'endpoint':float('inf'),'endpoint_open':True})
        self.assertNotIn('Infinity',encoded)
        self.assertEqual(loads_result(encoded)['endpoint'],float('inf'))
        with self.assertRaises(ValueError): loads_result('{"x":Infinity}')

    def test_explicit_persisted_file_and_repeated_occurrences(self):
        g,r=self.setup_case(source='def f(x):\n for i in range(2):\n  t=1/(x+i)\n return t')
        self.assertEqual(len(r),2)
        self.assertNotEqual(r[0]['operand_node_ids'],r[1]['operand_node_ids'])
        self.assertNotEqual(r[0]['occurrence_id'],r[1]['occurrence_id'])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'explicit.json'
            path.write_text(json.dumps({'graph':g,'critical_operations':r}),encoding='utf-8')
            self.assertTrue(find(g,path,{'x':(1,1)})['certified'])

    def test_elementary_derivative_enclosures_both_backends(self):
        cases=[('math.exp(x)',(1,2),2,8),('math.log(x)',(1,2),F(1,2),1),
               ('math.sin(x)',(0,1),F(1,2),1),('x**3',(1,2),3,12)]
        for expression,box,lower,upper in cases:
            g,r=self.setup_case(expression)
            ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
            for method in METHODS:
                _,grad,_=BoundaryEvaluator(g,method).evaluate_with_derivatives(ref,{'x':box})
                # Analytic exp/sin checks use interior values; rational polynomials
                # and logarithm check the exact extrema of their derivative range.
                if expression=='math.exp(x)':
                    self.assertLess(grad['x'].lo,3); self.assertGreater(grad['x'].hi,7)
                elif expression=='math.sin(x)':
                    self.assertLess(grad['x'].lo,F(55,100)); self.assertGreaterEqual(grad['x'].hi,1)
                else:
                    self.assertLessEqual(grad['x'].lo,lower); self.assertGreaterEqual(grad['x'].hi,upper)


    def test_parent_timeout_recovers_checkpoint_after_growth(self):
        import subprocess
        from unittest.mock import MagicMock
        from Find_Non_Differentiable_Points.trust_region_verifier import run_verification,_worker
        g,r=self.setup_case()
        def simulate_timeout_after_worker_growth(command, **kwargs):
            request,output=command[-2:]
            _worker(request,output)
            # Simulate an interrupted final publication. The parent must read
            # the independently committed checkpoint, never this partial file.
            Path(output).write_bytes(b'partial candidate')
            process=MagicMock()
            process.wait.side_effect=subprocess.TimeoutExpired(command,1)
            process.poll.return_value=0
            process.returncode=0
            return process
        with patch('Find_Non_Differentiable_Points.trust_region_verifier.subprocess.Popen',side_effect=simulate_timeout_after_worker_growth):
            result=run_verification(g,r,0,'1/4',{'x':(-2,2)})
        self.assertTrue(result['certified']); self.assertFalse(result['search_complete'])
        self.assertGreater(result['region']['x'][1],1)
        self.assertEqual(result['certificate']['box'],result['region'])


    def test_short_circuit_operand_truth_and_derivatives(self):
        for expression, nominal in (('x and 1/x',0),('x or 1/x',1)):
            g,r=self.setup_case(expression,{'x':nominal})
            result=find(g,r,{'x':(-2,2)})
            self.assertTrue(result['certified'])
            if nominal == 0: self.assertEqual(result['region']['x'],(0,0))
            else: self.assertGreater(result['region']['x'][0],0)
        g,r=self.setup_case('x and x*x',{'x':1})
        ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
        for method in METHODS:
            _,gradient,_=BoundaryEvaluator(g,method).evaluate_with_derivatives(ref,{'x':(1,2)})
            self.assertLessEqual(gradient['x'].lo,2); self.assertGreaterEqual(gradient['x'].hi,4)


    def test_sine_branch_regression_both_methods(self):
        source='import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n  return 1/c+min(3,2*c)\n return abs(c)'
        for nominal in ({'x':2,'p':.5},{'x':1,'p':2}):
            g,r=self.setup_case(m=nominal,source=source)
            for method in METHODS:
                result=find(g,r,{'x':(-3,3),'p':(-3,3)},differentiation_method=method)
                self.assertTrue(result['certified'],result['reason'])
                self.assertTrue(result['output_enclosures'])
                self.assertTrue(certify_box(BoundaryEvaluator(g,method),r,result['region'])['certified'])

    def test_reverse_tape_and_selected_rule_limitations(self):
        g,r=self.setup_case('x*x')
        ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
        def exhaust(operation,**details):
            if operation=='reverse.tape': raise BudgetExceeded('Reverse tape budget exhausted')
        with patch('Find_Non_Differentiable_Points.trust_region_verifier.checkpoint',side_effect=exhaust):
            with self.assertRaises(BudgetExceeded):
                BoundaryEvaluator(g,'Reverse Mode AD').evaluate_with_derivatives(ref,{'x':(1,2)})
        for method in METHODS:
            with patch('Find_Non_Differentiable_Points.trust_region_verifier.propagate',side_effect=ValueError('Selected local rule unsupported')):
                with self.assertRaisesRegex(ValueError,'Selected local rule unsupported'):
                    BoundaryEvaluator(g,method).evaluate_with_derivatives(ref,{'x':(1,2)})


    def test_conditional_derivative_cannot_follow_stale_branch(self):
        g,r=self.setup_case('x*x if x>0 else -x',{'x':1})
        ref=next(n['id'] for n in g['nodes'] if n['kind']=='output')
        for method in METHODS:
            with self.assertRaisesRegex(ValueError,'selector differs'):
                BoundaryEvaluator(g,method).evaluate_with_derivatives(ref,{'x':(-2,-1)})
