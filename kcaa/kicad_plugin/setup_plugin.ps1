# kcaa setup for Windows (PowerShell)
#   powershell -ExecutionPolicy Bypass -File setup_plugin.ps1 [-KiCadVersion 9.0]
param([string]$KiCadVersion = "9.0")
$ErrorActionPreference = "Stop"

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $Here
$Venv = Join-Path $Root ".venv"
$PluginDir = Join-Path $env:USERPROFILE "Documents\KiCad\$KiCadVersion\scripting\plugins"
$KiCadPy = Join-Path $env:ProgramFiles "KiCad\$KiCadVersion\bin\python.exe"
$SettingsDir = Join-Path $env:APPDATA "kcaa"

Write-Host "==> Creating virtualenv at $Venv"
$py = (Get-Command py -ErrorAction SilentlyContinue)
if ($py) { & py -3 -m venv $Venv } else { & python -m venv $Venv }
$VenvPy = Join-Path $Venv "Scripts\python.exe"
& $VenvPy -m pip install --upgrade pip | Out-Null
& $VenvPy -m pip install -e $Root

Write-Host "==> Installing LLM SDKs into KiCad's Python ($KiCadPy)"
if (Test-Path $KiCadPy) {
    & $KiCadPy -m pip install anthropic openai
} else {
    Write-Warning "KiCad Python not found at $KiCadPy - install 'anthropic' for it manually"
}

Write-Host "==> Installing plugin into $PluginDir"
New-Item -ItemType Directory -Force -Path $PluginDir | Out-Null
$Target = Join-Path $PluginDir "kcaa_plugin"
if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
try {
    New-Item -ItemType Junction -Path $Target -Target $Here | Out-Null
} catch {
    Copy-Item -Recurse $Here $Target   # junction failed (e.g. different drive): copy instead
}

Write-Host "==> Writing settings"
New-Item -ItemType Directory -Force -Path $SettingsDir | Out-Null
$SettingsFile = Join-Path $SettingsDir "settings.json"
$data = @{}
if (Test-Path $SettingsFile) {
    (Get-Content $SettingsFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $data[$_.Name] = $_.Value }
}
$data["python_path"] = $VenvPy
$data | ConvertTo-Json | Set-Content -Encoding UTF8 $SettingsFile

Write-Host ""
Write-Host "Done. Restart KiCad and open Tools > External Plugins > KiCad AI Assistant."
Write-Host "Set ANTHROPIC_API_KEY (or OPENAI_API_KEY), or enter a key in the plugin Settings."
