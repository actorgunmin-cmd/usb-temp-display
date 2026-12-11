# Uninstall: removes the autostart tasks, the WinUSB driver binding and the local signing certificate.
# (LibreHardwareMonitor / PawnIO / Python stay installed; remove them in Windows Settings > Apps if you want.)
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`""
    exit
}
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object CommandLine -match 'temp_display' |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
foreach ($t in 'USBTempDisplay - Screen', 'USBTempDisplay - LibreHardwareMonitor') {
    Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
}
$drivers = (pnputil /enum-drivers) -join "`n" -split "`n\s*`n" | Where-Object { $_ -match 'usb_display_winusb\.inf' }
foreach ($d in $drivers) {
    if ($d -match '(oem\d+\.inf)') { pnputil /delete-driver $Matches[1] /uninstall /force }
}
foreach ($store in 'Root', 'TrustedPublisher', 'My') {
    foreach ($c in Get-ChildItem "Cert:\LocalMachine\$store" | Where-Object Subject -like 'CN=USBTempDisplay Driver Signing*') {
        if ($c.HasPrivateKey) {
            try { [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($c).Key.Delete() } catch {}
        }
        Remove-Item $c.PSPath -ErrorAction SilentlyContinue
    }
}
Write-Host 'Uninstalled. You can delete this folder now.' -ForegroundColor Green
Read-Host 'Press Enter to close'
