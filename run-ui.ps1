$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    throw 'Create a virtual environment and install requirements-ui.txt first. See README.md.'
}
& $projectPython -u -m streamlit run (Join-Path $PSScriptRoot 'UI\streamlit_app.py') @args
exit $LASTEXITCODE
