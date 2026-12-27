$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
.\.venv\Scripts\python.exe scripts/local.py
