# One-click installer (user part). Run via install.bat.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }

function Find-Python {
    foreach ($c in @(@('py', '-3'), @('python'))) {
        $exe = $c[0]; $pre = @($c | Select-Object -Skip 1)
        try {
            $v = & $exe @pre -c "import sys; print(sys.executable if sys.version_info >= (3, 9) else '')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $v -and (Test-Path $v)) { return $v.Trim() }
        } catch {}
    }
    $found = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if ($found) { return $found.FullName }
    return $null
}

Step 'Python'
$py = Find-Python
if (-not $py) {
    Write-Host 'Python not found - installing Python 3.12 with winget...'
    winget install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements
    $py = Find-Python
    if (-not $py) { throw 'Python install failed. Install Python 3.9+ from python.org and run install.bat again.' }
}
Write-Host "using $py"

Step 'Python packages (.venv)'
if (-not (Test-Path "$here\.venv\Scripts\python.exe")) { & $py -m venv "$here\.venv" }
& "$here\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r "$here\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }

Step 'LibreHardwareMonitor + PawnIO (sensor reader, needed for CPU temperature)'
function Find-Lhm {
    $c = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\LibreHardwareMonitor.LibreHardwareMonitor_*\LibreHardwareMonitor.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return $c.FullName }
    $cmd = Get-Command LibreHardwareMonitor.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}
$lhm = Find-Lhm
if (-not $lhm) {
    winget install --id namazso.PawnIO -e --silent --accept-package-agreements --accept-source-agreements
    winget install --id LibreHardwareMonitor.LibreHardwareMonitor -e --silent --accept-package-agreements --accept-source-agreements
    $lhm = Find-Lhm
}
if ($lhm) { Write-Host "LibreHardwareMonitor: $lhm" } else { Write-Warning 'LibreHardwareMonitor not installed - CPU temperature will show "--" (GPU/RAM still work).' }

Step 'Driver + autostart (Windows will ask for administrator permission)'
$adminArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\install_admin.ps1`"")
if ($lhm) { $adminArgs += @('-LhmExe', "`"$lhm`"") }
Start-Process powershell -Verb RunAs -Wait -ArgumentList $adminArgs
$adminLog = Get-Content "$here\install_admin.log" -ErrorAction SilentlyContinue | Select-String '^(OK|ERROR|WARN):'
$adminLog | ForEach-Object { Write-Host $_.Line }
if (-not $adminLog) { throw 'The administrator step did not run (UAC was declined?). Run install.bat again and click Yes.' }
if ($adminLog | Where-Object Line -like 'ERROR:*') { throw "Administrator step failed - see $here\install_admin.log" }

Step 'Test'
& "$here\.venv\Scripts\python.exe" "$here\temp_display.py" --once | Out-Null
Start-ScheduledTask -TaskName 'USBTempDisplay - Screen' -ErrorAction SilentlyContinue
Write-Host "`nDone! The screen should show your PC temperatures now." -ForegroundColor Green
Write-Host 'Settings: config.json   Log: temp_display.log   Uninstall: uninstall.bat'
