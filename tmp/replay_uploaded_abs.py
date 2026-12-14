from pathlib import Path
import replay_three_cases as runner

if __name__ == '__main__':
    runner.CASES=[dict(key='07_abs',operation='abs',title='Absolute value',
        source=Path(r'E:/uploaded_python/10_absolute_value.py').read_text(encoding='utf-8'),
        nominal={'x':-2.0},domains={'x':['-10','10']},subdivisions=16)]
    runner.OUT=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/critical_operations')
    runner.main()
