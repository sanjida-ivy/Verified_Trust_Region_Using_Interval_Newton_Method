"""Record review scope, source hashes, findings and independent evidence."""
import hashlib
import json
from pathlib import Path

paths = sorted(Path('Apply_Interval_Newton_Method').glob('*.py'))
paths += [Path(name) for name in (
    'Find_Cont_Diff_Interval/__init__.py', 'Find_Cont_Diff_Interval/box_exclusion.py',
    'Find_Cont_Diff_Interval/differentiable_interval.py', 'ExecutionTracing/runtime.py',
    'ExecutionTracing/analysis_limits.py', 'Verify/__init__.py', 'Verify/verification.py',
    'UI/UI_body.py', 'UI/LeftSidePanel.py', 'UI/vector_results.py', 'UI/workflow.py',
    'UI/verified_boxes.py', 'UI/streamlit_app.py', 'UI/execution_errors.py',
    'CriticalOperationDetection/symbolic_expression.py', 'CriticalOperationDetection/resolved_boundaries.py',
    'CriticalOperationDetection/boundary_builder.py', 'CriticalOperationDetection/critical_detector.py',
    'CriticalOperationDetection/critical_registry.py', 'CriticalOperationDetection/nominal_classification.py',
    'CriticalOperationDetection/record_builder.py')]
manifest = [dict(path=p.as_posix(), reviewed_lines=[1,len(p.read_text(encoding='utf-8-sig').splitlines())],
                 sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths]
report = dict(
    date='2026-12-11',
    scope='Complete line-by-line source review of the listed solver, arithmetic, boundary-resolution, verification and UI integration files. '
          'This is not a review of every repository file or third-party dependency, nor a formal correctness proof.',
    production_code_changed=False,
    files=manifest, source_file_count=len(manifest),
    physical_lines=sum(item['reviewed_lines'][1] for item in manifest),
    documentation_reviewed=['Apply_Interval_Newton_Method/README.md','Find_Cont_Diff_Interval/README.md'],
    findings=[
        dict(id='F1',priority='HIGH',title='Symbolic constant conversion changes the equation being certified',
             locations=['CriticalOperationDetection/symbolic_expression.py:27','CriticalOperationDetection/symbolic_expression.py:90'],
             evidence='For x >= 0.1, the graph constant is 3602879701896397/36028797018963968 but the root solver certifies x=1/10. '
                      'For x >= math.pi, the certified point 3141592653589793/10**15 does not intersect the runtime enclosure of pi.',
             recommendation='Preserve exact graph constants consistently. Recognize mathematical constants symbolically; '
                            'do not turn a non-point constant enclosure into an exact decimal. Check certificates against the original expression.'),
        dict(id='F2',priority='HIGH',title='C1 verifier admits integer jump points at box endpoints for modulo and floor division',
             locations=['Apply_Interval_Newton_Method/verification.py:89','ExecutionTracing/runtime.py:377'],
             evidence='verify_execution_box and differentiable-box search certify x%1 and x//1 on [1,3/2], although both have a jump at x=1.',
             qualification='This concerns differentiability of the original program at every included input. '
                           'The normal UI boundary-exclusion phase can prevent exposure, and currently rejects unresolved integer families; '
                           'the C1 verification API itself is still unsound for this claim.',
             recommendation='Require strict exclusion of integer quotient boundaries, or fail closed for these operations.'),
        dict(id='F3',priority='MEDIUM',title='Advertised time allowance does not include symbolic preprocessing',
             locations=['Apply_Interval_Newton_Method/coupled_boundaries.py:31','Apply_Interval_Newton_Method/rectangular_newton.py:98'],
             evidence='A controlled 50ms equation-extraction delay with a 1ms requested budget completes preprocessing before any budget is started; '
                      'solver elapsed_seconds excludes the delay. SymPy simplify/rank/polynomial operations also have no interruptible deadline.',
             recommendation='Measure the entire action under one deadline and use a bounded worker for non-cooperative symbolic computations.'),
        dict(id='F4',priority='MEDIUM',title='Complete test suite is not green and contains stale references and module-mocking interference',
             evidence='237 tests: 4 failures and 11 errors. Three test modules import missing trust_region_verifier. '
                      'A mocked sys.modules scope leaves stale UI module attributes, producing reload ImportError and subsequent missing-widget errors. '
                      'Other failures include outdated settings/colour expectations and a changed domain-exclusion expectation.',
             recommendation='Repair obsolete imports and expectations, isolate module-mocking tests, and rerun full discovery.')],
    mathematical_assessment=dict(
        square='Standard inverse-enclosure interval Newton with exclusion, regularity and existence tests; singular cases remain unresolved.',
        underdetermined='Regular square-block interval Newton with interval parameters. It verifies a root per parameter value, not that every point of the output rectangle is a zero.',
        overdetermined='Square subsystem contraction with all equations retained; existence uses exact identities or an exact common midpoint. Conservative, not complete overdetermined polynomial certification.',
        componentwise='Mixed-midpoint scalar Newton contractors preserve possible zeros; retained boundary boxes do not carry existence certificates.',
        region='Individual-boundary union exclusion followed by definedness/C1/path checks. Conservative nominal-box selection, not a largest-region algorithm.',
        not_implemented=['A general Krawczyk backend','A full Hansen-Sengupta backend','Rational-univariate-representation certification for general overdetermined polynomial systems']),
    validation=dict(full_suite=dict(tests=237,failures=4,errors=11,log='tmp/interval-audit-full-tests.txt'),
                    targeted_suite=dict(tests=94,passed=True,log='tmp/interval-audit-targeted-tests.txt'),
                    arithmetic=json.loads(Path('tmp/interval_audit_arithmetic.json').read_text()),
                    probes='tmp/interval_audit_probes.json', probe_script='tmp/audit_interval_workflow.py'),
    sources=[
        dict(title='Neumaier, Interval Methods for Systems of Equations (1990)',url='https://www.cambridge.org/core/books/interval-methods-for-systems-of-equations/1BC3BDF16A2F4EC44EAFAD75051733DA'),
        dict(title='Kubica, Interval Methods for Solving Underdetermined Nonlinear Equations Systems, Reliable Computing 15, 207–217 (2011)',url='https://www.reliable-computing.org/reliable-computing-15-pp-207-217.pdf'),
        dict(title='Van Hentenryck, McAllester and Kapur, SIAM J. Numer. Anal. 34(2), 797–827 (1997)',url='https://doi.org/10.1137/S0036142995281504'),
        dict(title='Duff, Hein and Sottile, Certification for polynomial systems via square subsystems, J. Symbolic Computation 109, 367–385 (2022)',url='https://doi.org/10.1016/j.jsc.2020.07.010'),
        dict(title='Jaulin, Kieffer, Didrit and Walter, Applied Interval Analysis (2001)',url='https://doi.org/10.1007/978-1-4471-0249-6')])
Path('tmp/interval_newton_source_audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(dict(files=report['source_file_count'],physical_lines=report['physical_lines'],findings=len(report['findings'])),indent=2))
