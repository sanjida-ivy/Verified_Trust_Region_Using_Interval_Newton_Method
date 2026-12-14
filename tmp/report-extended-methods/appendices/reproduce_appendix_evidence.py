"""Capture current-checkout AD evidence; never overwrite historical results.

Run with the Safe-Input-Region virtual environment from this report directory.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.metadata
import json
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
import zipfile
from decimal import Decimal, localcontext

parser = argparse.ArgumentParser()
parser.add_argument('--repo', type=Path, default=Path('D:/Thesis/Safe-Input-Region'))
parser.add_argument('--repeats', type=int, default=9)
args = parser.parse_args()
if args.repeats < 1:
    parser.error('--repeats must be positive')
repo = args.repo.resolve()
sys.path.insert(0, str(repo / 'src'))
from safe_input_region.computation_graph import ComputationGraph
from safe_input_region.derivative_backends import get_derivative_backend, resolve_derivative_method
from safe_input_region.final_safe_region import AnalysisSettings, analyze_graph
from safe_input_region.forward_pass_execution import SafeConstraint
from safe_input_region.interval_arithmetic import Interval

out = Path(__file__).parent / 'evidence'
out.mkdir(exist_ok=True)
def git(*parts):
    result = subprocess.run(['git', '-C', str(repo), *parts], text=True, capture_output=True)
    return result.stdout.strip() if result.returncode == 0 else 'not available (snapshot directory)'
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def serial(v):
    if isinstance(v, Interval):
        return [v.lo, v.hi]
    if isinstance(v, dict):
        return {k: serial(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [serial(x) for x in v]
    return v
def write(name, value):
    (out / name).write_text(json.dumps(serial(value), indent=2) + '\n', encoding='utf8')
def measure(call):
    call()  # warmup outside measurements
    times = []
    for _ in range(args.repeats):
        start = time.perf_counter_ns()
        result = call()
        times.append((time.perf_counter_ns() - start) / 1e6)
    # Separate allocation measurement; this is Python allocation, not process RSS.
    tracemalloc.start()
    call()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, statistics.median(times), peak / 1024

smooth = ComputationGraph.from_dict({'inputs': {'x': 1., 'y': 2.}, 'nodes': [
    {'id': 'xy', 'op': 'mul', 'inputs': ['x', 'y']},
    {'id': 'sin_x', 'op': 'sin', 'inputs': ['x']},
    {'id': 'f', 'op': 'add', 'inputs': ['xy', 'sin_x']}], 'outputs': ['f']})
box = {'x': Interval(.9, 1.1), 'y': Interval(1.8, 2.2)}
c = SafeConstraint(node_id='f', op='test', kind='variable', variable='f',
    interval=Interval(-10, 10), current_value=0., reason='appendix smooth reference')
affine = ComputationGraph.from_dict({'inputs': {'x': 0., 'y': 0.}, 'nodes': [
    {'id': 'two_y', 'op': 'mul', 'inputs': [2., 'y']},
    {'id': 'f', 'op': 'add', 'inputs': ['x', 'two_y']}],
    'outputs': ['f'], 'output_target': [-1., 1.]})
ad = []
import math
for method in ('forward', 'reverse', 'auto'):
    selected = resolve_derivative_method(method, smooth, [c])
    grad, ms, kib = measure(lambda: get_derivative_backend(selected).constraint_gradient(smooth, box, c))
    oracle_pass = all(grad['x'].contains(y + math.cos(x)) and grad['y'].contains(x)
        for x in (.9, 1., 1.1) for y in (1.8, 2., 2.2))
    settings = AnalysisSettings(max_radius=1., rho_search_upper=1., newton_iterations=30,
        derivative_method=method)
    result, total_ms, total_kib = measure(lambda: analyze_graph(affine, settings))
    ad.append(dict(requested=method, smooth_selected=selected, gradient=grad,
        sampled_oracle_pass=oracle_pass, derivative_median_ms=ms, derivative_peak_python_kib=kib,
        affine_total_median_ms=total_ms, affine_peak_python_kib=total_kib,
        safe_radius=result.safe_radius, verification=result.final_verification_result,
        summary=result.interval_newton_final_summary, iterations=result.interval_newton_iterations))
    assert oracle_pass and result.final_verification_result['passed']
    assert abs(result.safe_radius - 1/3) < 1e-8
write('ad_comparison.json', dict(repeats=args.repeats, warmups=1, smooth_box=box,
    smooth_function='x*y + sin(x)', affine_function='x + 2*y', records=ad))

historical = json.loads((repo / 'results/validation/validation_exact_runs.json').read_text())
write('division_certificate_excerpt.json', {k: historical[0][k] for k in (
    'file', 'nominal', 'targets', 'rho_upper', 'safe_radius', 'input_box',
    'output_enclosures', 'constraints', 'verification', 'reached_search_bound')})
write('exact_run_configurations.json', [{k: r.get(k) for k in (
    'file', 'nominal', 'targets', 'rho_upper', 'safe_radius', 'limiting_constraint',
    'verification', 'warnings')} for r in historical])

# Re-evaluate saved graphs with explicit current settings. These are graph
# replays, not claims of regenerated source conversion or historical settings.
replays = []
for record in historical:
    stem = Path(record['file']).stem
    path = repo / 'results/generated_graphs' / f'{stem}_runtime_trace_graph.json'
    if not path.exists():
        replays.append(dict(file=record['file'], status='graph unavailable', graph=str(path)))
        continue
    try:
        graph = ComputationGraph.from_json_file(path)
        graph.output_targets = {k: Interval(*v) for k, v in record['targets'].items()}
        settings = AnalysisSettings(max_radius=record['rho_upper'],
            rho_search_upper=record['rho_upper'], derivative_method='forward')
        result = analyze_graph(graph, settings)
        replays.append(dict(file=record['file'], graph=str(path.relative_to(repo)),
            graph_sha256=digest(path), settings=vars(settings), safe_radius=result.safe_radius,
            verification=result.final_verification_result,
            summary=result.interval_newton_final_summary))
    except Exception as exc:
        replays.append(dict(file=record['file'], status='replay error', error=str(exc)))
write('current_graph_replays.json', replays)

source_files = list((repo / 'src/safe_input_region').glob('*.py'))
source_files += [repo / 'results/validation/validation_exact_runs.json',
    repo / 'results/generated_graphs/division_runtime_trace_graph.json']
source_files += list((repo / 'case_studies/python').glob('*.py'))
manifest = dict(captured_at=time.strftime('%Y-%m-%dT%H:%M:%S%z'),
    interpretation='Current dirty checkout, not the environment of historical exact runs',
    repo_head=git('rev-parse', 'HEAD'), repo_status=git('status', '--porcelain'),
    python=sys.version, executable=sys.executable, platform=platform.platform(),
    machine=platform.machine(), dependencies=sorted(
        f'{d.metadata["Name"]}=={d.version}' for d in importlib.metadata.distributions()),
    hashes={str(p.relative_to(repo)).replace('\\', '/'): digest(p) for p in source_files},
    script_sha256=digest(Path(__file__)), repeats=args.repeats, random_seed=None)
write('reproducibility_manifest.json', manifest)
archive_files = [p for p in (repo / 'src').rglob('*.py')]
archive_files += list((repo / 'case_studies/python').glob('*.py'))
archive_files += [repo / 'results/validation/validation_exact_runs.json']
archive_files += [repo / r['graph'] for r in replays if 'graph_sha256' in r]
archive_files += [repo / 'results/generated_graphs/division_runtime_trace_graph.json']
archive_files += list((repo / 'tests/interval_certification').rglob('*.py'))
archive_files += [repo / 'pyproject.toml', repo / 'requirements.txt',
    repo / 'results/test_runs/failure_non_certification/report.json']
with zipfile.ZipFile(out / 'source_snapshot.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
    for p in sorted(set(archive_files)):
        archive.write(p, str(p.relative_to(repo)))
(out / 'dependencies-lock.txt').write_text('\n'.join(manifest['dependencies']) + '\n', encoding='utf8')
write('snapshot_manifest.json', dict(archive_sha256=digest(out / 'source_snapshot.zip'),
    files={str(p.relative_to(repo)).replace('\\', '/'): digest(p) for p in sorted(set(archive_files))}))

def tex(s):
    return str(s).replace('_', r'\_')
def num(x):
    return str(x)
rows = []
for r in historical:
    name = 'Feedback loop' if r['file'].startswith('1d_') else r'\path{' + r['file'] + '}'
    nominal = ', '.join(f'{tex(k)}={v}' for k, v in r['nominal'].items())
    target = ', '.join(f'{tex(k)}: [{v[0]}, {v[1]}]' for k, v in r['targets'].items())
    rows.append(f'{name} & {nominal} & {target} & ${r["rho_upper"]}$ \\\\')
(out / 'configurations.tex').write_text(r'''
\small
\begin{longtable}{@{}>{\raggedright\arraybackslash}p{3.7cm}>{\raggedright\arraybackslash}p{5.0cm}>{\raggedright\arraybackslash}p{3.0cm}r@{}}
\caption{Exact-run configurations transcribed from the stored JSON.}\label{tab:appendix-configurations}\\
\toprule Case & Nominal parameters & Output target & $\rho_{\max}$ \\ \midrule
\endfirsthead
\toprule Case & Nominal parameters & Output target & $\rho_{\max}$ \\ \midrule
\endhead
''' + '\n'.join(rows) + '\n' + r'\bottomrule\end{longtable}\normalsize' + '\n', encoding='utf8')
with localcontext() as ctx:
    ctx.prec = 70
    D = Decimal
    references = {'division.py': D('.05'), 'reciprocal.py': D(2)-D(1)/D('.55'),
        'reciprocal_product.py': D(3)-(D(1)+D(1)/D('.1875')).sqrt(),
        'branch_boundary.py': (D(1)-D('1e-10'))/2,
        'logarithm.py': D(1)-D('-.1').exp(), 'ReLU.py': D('.36')}
    for r in historical:
        if r['file'] not in references and r['reached_search_bound']:
            references[r['file']] = D(str(r['rho_upper']))
    rows = []
    for r in historical:
        name = 'Feedback loop' if r['file'].startswith('1d_') else r'\path{' + r['file'] + '}'
        ref = references.get(r['file'])
        if ref is None:
            rows.append(f'{name} & not derived & --- \\\\')
        else:
            error = abs(ref - D.from_float(r['safe_radius']))
            rows.append(f'{name} & ${float(ref):.16g}$ & ${error:.3E}$ \\\\')
(out / 'analytical_errors.tex').write_text(r'''
\small
\begin{longtable}{@{}>{\raggedright\arraybackslash}p{5.2cm}rr@{}}
\caption{Search-capped analytical references and absolute differences from stored radii.}\label{tab:appendix-analytical-errors}\\
\toprule Case & Analytical reference & Absolute difference \\ \midrule\endfirsthead
\toprule Case & Analytical reference & Absolute difference \\ \midrule\endhead
''' + '\n'.join(rows) + '\n' + r'\bottomrule\end{longtable}\normalsize' + '\n', encoding='utf8')
rows = []
for r in ad:
    rows.append(f'{r["requested"]} ({r["smooth_selected"]}) & {r["derivative_median_ms"]:.4f} & '
        f'{r["derivative_peak_python_kib"]:.2f} & {r["affine_total_median_ms"]:.4f} & '
        f'{r["affine_peak_python_kib"]:.2f} & ${r["safe_radius"]:.17g}$ \\\\')
(out / 'ad_measurements.tex').write_text(r'''
\begin{table}[htbp]\centering\small
\caption{Recorded AD comparison: median milliseconds and peak traced Python KiB.}\label{tab:appendix-ad-measurements}
\begin{tabular}{@{}lrrrrr@{}}\toprule
Mode (smooth choice) & AD ms & AD KiB & Solve ms & Solve KiB & Verified radius \\ \midrule
''' + '\n'.join(rows) + '\n' + r'\bottomrule\end{tabular}\end{table}' + '\n', encoding='utf8')
rows = []
for r in replays:
    if 'safe_radius' in r:
        name = 'Feedback loop' if r['file'].startswith('1d_') else r'\path{' + r['file'] + '}'
        status = 'passed' if r['verification']['passed'] else 'failed'
        rows.append(f'{name} & ${r["safe_radius"]:.17g}$ & {status} \\\\')
(out / 'current_replays.tex').write_text(r'''
\small\begin{longtable}{@{}>{\raggedright\arraybackslash}p{5.8cm}rl@{}}
\caption{Current-checkout replay of the saved graphs; all use verified bisection.}\label{tab:appendix-current-replays}\\
\toprule Case & Replayed safe radius & Status \\ \midrule\endfirsthead
\toprule Case & Replayed safe radius & Status \\ \midrule\endhead
''' + '\n'.join(rows) + '\n' + r'\bottomrule\end{longtable}\normalsize' + '\n', encoding='utf8')
print(json.dumps([{k: r[k] for k in ('requested', 'smooth_selected', 'gradient',
    'derivative_median_ms', 'derivative_peak_python_kib', 'affine_total_median_ms',
    'affine_peak_python_kib', 'safe_radius')} for r in serial(ad)], indent=2))
