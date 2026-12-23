$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$logFolder = Join-Path $projectRoot 'data/local/thermal'
New-Item -ItemType Directory -Force -Path $logFolder | Out-Null
$pythonCommand = (Get-Command python.exe -ErrorAction Stop).Source
& $pythonCommand (Join-Path $PSScriptRoot 'update_local_hourly.py') *>> (Join-Path $logFolder 'hourly.log')
exit $LASTEXITCODE
