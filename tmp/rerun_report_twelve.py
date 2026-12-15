import json
from pathlib import Path
import replay_three_cases as runner

BASE=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs')
AUDIT=Path(__file__).resolve().parent/'report_twelve_audit'
FIELDS=['key','operation','title','source','nominal','domains','subdivisions','uploaded_filename']

def canonical(value):
    if isinstance(value,dict):
        return {k:canonical(v) for k,v in value.items() if k not in ('elapsed_seconds','newton_elapsed_seconds')}
    if isinstance(value,list):return [canonical(v) for v in value]
    return value

if __name__=='__main__':
    AUDIT.mkdir(exist_ok=True)
    results=[]
    for folder in ['uploaded_programs','simultaneous_three']:
        paths=sorted((BASE/folder).glob('[0-9][0-9]_*.json'))
        old={p.name:json.loads(p.read_text()) for p in paths}
        for p in paths:(AUDIT/(folder+'_'+p.name)).write_bytes(p.read_bytes())
        runner.CASES=[{k:v for k,v in old[p.name].items() if k in FIELDS} for p in paths]
        runner.OUT=BASE/folder
        runner.main()
        for p in paths:
            actual=json.loads(p.read_text());r=actual['result']['newton_results']
            unchanged=canonical(old[p.name])==canonical(actual)
            results.append(dict(folder=folder,record=p.name,unchanged_except_timing=unchanged,
                root_status=r['status'],records=len(r['R']),unresolved=len(r['U']),
                local_attempts=len(r['newton_checks']),subdivisions=r['subdivisions'],
                candidates=len(actual['result']['safe_region_results']['candidate_boxes']),
                disabled_actions=actual['disabled_buttons']))
            print('REPLAY COMPARISON',folder,p.name,'UNCHANGED' if unchanged else 'CHANGED',flush=True)
    assert len(results)==12
    (AUDIT/'replay_comparison.json').write_text(json.dumps(results,indent=2))
