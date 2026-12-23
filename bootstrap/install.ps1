#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$installer = Join-Path $scriptDir "install.py"

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    $pythonCmd = Get-Command py -ErrorAction SilentlyContinue
}
if (-not $pythonCmd) {
    Write-Error "Python 3.10 or newer was not found on PATH. Install Python and run this script again."
    exit 1
}

if ($pythonCmd.Name -eq "py.exe" -or $pythonCmd.Name -eq "py") {
    & $pythonCmd.Source -3 $installer @args
} else {
    & $pythonCmd.Source $installer @args
}
exit $LASTEXITCODE
