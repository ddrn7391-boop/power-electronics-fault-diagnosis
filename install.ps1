$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
py -3 -m venv .venv
if ($LASTEXITCODE) { throw "Python 3.11+ required" }
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
if ($LASTEXITCODE) { throw "Install failed" }
& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE) { throw "Offline tests failed" }
