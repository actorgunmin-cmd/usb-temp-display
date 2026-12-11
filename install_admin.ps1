# Installer (administrator part), started by install.ps1.
#  1. Binds the Windows built-in WinUSB driver to the USB screen (1908:0102) with a self-signed catalog
#  2. Configures LibreHardwareMonitor (tray, local web server on 127.0.0.1:8085)
#  3. Registers logon tasks for LibreHardwareMonitor (elevated) and the screen program (normal user)
param([string]$LhmExe = '')
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Start-Transcript -Path (Join-Path $here 'install_admin.log') -Force | Out-Null
function Remove-CertAndKey($c) {
    # New-SelfSignedCertificate keys live in CNG; Remove-Item -DeleteKey cannot delete those ("keyset does not exist")
    if ($c.HasPrivateKey) {
        try {
            $k = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($c)
            if ($k -is [System.Security.Cryptography.RSACng]) { $k.Key.Delete() }
            else { Remove-Item $c.PSPath -DeleteKey -ErrorAction Stop; return }
        } catch { Write-Output "WARN: could not delete private key: $_" }
    }
    Remove-Item $c.PSPath -ErrorAction SilentlyContinue
}

try {
    # ---- 1. driver ----------------------------------------------------------------------
    $subject = 'CN=USBTempDisplay Driver Signing (local)'
    foreach ($store in 'Root', 'TrustedPublisher', 'My') {  # clean up certs from earlier installs
        foreach ($c in Get-ChildItem "Cert:\LocalMachine\$store" | Where-Object Subject -like 'CN=USBTempDisplay Driver Signing*') {
            Remove-CertAndKey $c
        }
    }
    $cert = New-SelfSignedCertificate -Subject $subject -Type CodeSigningCert `
        -CertStoreLocation Cert:\LocalMachine\My -NotAfter (Get-Date).AddYears(20)
    $pkg = Join-Path $env:TEMP 'usbtempdisplay_driver'
    Remove-Item $pkg -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory $pkg | Out-Null
    Copy-Item (Join-Path $here 'driver\usb_display_winusb.inf') $pkg
    $cat = Join-Path $pkg 'usb_display_winusb.cat'
    New-FileCatalog -Path $pkg -CatalogFilePath $cat -CatalogVersion 2 | Out-Null
    $sig = Set-AuthenticodeSignature -FilePath $cat -Certificate $cert
    if ($sig.Status -ne 'Valid' -and $sig.Status -ne 'UnknownError') { Write-Output "WARN: catalog signature $($sig.Status)" }
    # trust only the public certificate; delete the private key so nothing else can be signed with it
    $pub = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2(, $cert.RawData)
    foreach ($store in 'Root', 'TrustedPublisher') {
        $s = New-Object System.Security.Cryptography.X509Certificates.X509Store($store, 'LocalMachine')
        $s.Open('ReadWrite'); $s.Add($pub); $s.Close()
    }
    Remove-CertAndKey (Get-Item "Cert:\LocalMachine\My\$($cert.Thumbprint)")
    pnputil /add-driver (Join-Path $pkg 'usb_display_winusb.inf') /install | Out-Null
    pnputil /scan-devices | Out-Null
    $dev = Get-PnpDevice -InstanceId 'USB\VID_1908&PID_0102\*' -ErrorAction SilentlyContinue | Where-Object Present
    if ($dev -and $dev.Status -eq 'OK') { Write-Output 'OK: USB screen driver installed' }
    elseif ($dev) { Write-Output "WARN: USB screen found but status is $($dev.Status) - replug it" }
    else { Write-Output 'OK: driver added (screen not plugged in now; it will be used when you plug it in)' }

    # ---- 2. LibreHardwareMonitor config ---------------------------------------------------
    $user = "$env:USERDOMAIN\$env:USERNAME"
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    if ($LhmExe -and (Test-Path $LhmExe)) {
        $lhmDir = Split-Path -Parent $LhmExe
        $cfgPath = Join-Path $lhmDir 'LibreHardwareMonitor.config'
        $want = @{ startMinMenuItem = 'true'; minTrayMenuItem = 'true'; minCloseMenuItem = 'true';
                   runWebServerMenuItem = 'true'; listenerIp = '127.0.0.1'; listenerPort = '8085' }
        Get-Process LibreHardwareMonitor -ErrorAction SilentlyContinue | Stop-Process -Force
        Start-Sleep 1
        if (Test-Path $cfgPath) { [xml]$x = Get-Content $cfgPath -Raw }
        else { [xml]$x = '<?xml version="1.0" encoding="utf-8"?><configuration><appSettings /></configuration>' }
        $app = $x.configuration.SelectSingleNode('appSettings')
        if (-not $app) { $app = $x.configuration.AppendChild($x.CreateElement('appSettings')) }
        foreach ($k in $want.Keys) {
            $n = $app.SelectSingleNode("add[@key='$k']")
            if (-not $n) { $n = $app.AppendChild($x.CreateElement('add')); $n.SetAttribute('key', $k) }
            $n.SetAttribute('value', $want[$k])
        }
        $x.Save($cfgPath)
        $p1 = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
        $a1 = New-ScheduledTaskAction -Execute $LhmExe -WorkingDirectory $lhmDir
        Register-ScheduledTask -TaskName 'USBTempDisplay - LibreHardwareMonitor' -Action $a1 `
            -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $user) -Principal $p1 -Settings $settings -Force | Out-Null
        Start-ScheduledTask -TaskName 'USBTempDisplay - LibreHardwareMonitor'
        Write-Output 'OK: LibreHardwareMonitor configured and started'
    } else {
        Write-Output 'WARN: LibreHardwareMonitor not given - skipping (no CPU temperature)'
    }

    # ---- 3. screen program autostart ------------------------------------------------------
    $p2 = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $a2 = New-ScheduledTaskAction -Execute (Join-Path $here '.venv\Scripts\pythonw.exe') `
        -Argument "`"$(Join-Path $here 'temp_display.py')`"" -WorkingDirectory $here
    $t2 = New-ScheduledTaskTrigger -AtLogOn -User $user
    $t2.Delay = 'PT10S'
    Register-ScheduledTask -TaskName 'USBTempDisplay - Screen' -Action $a2 -Trigger $t2 `
        -Principal $p2 -Settings $settings -Force | Out-Null
    Write-Output 'OK: autostart registered'
} catch {
    Write-Output "ERROR: $_"
} finally {
    Stop-Transcript | Out-Null
}
