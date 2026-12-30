param([Parameter(Mandatory)][string]$Config)
$ErrorActionPreference = "Stop"
$exe = Join-Path $PSScriptRoot ".venv\Scripts\pefd.exe"
$configJson = Get-Content -Raw -Encoding UTF8 $Config
$OutputEncoding = [Text.UTF8Encoding]::new($false)
$id = ($configJson | & $exe import_waveform - | ConvertFrom-Json).record_id
if (!$id) { throw "Import failed" }
@{record_id=$id} | ConvertTo-Json -Compress | & $exe diagnose_fault -
if ($LASTEXITCODE) { throw "Diagnosis failed" }
