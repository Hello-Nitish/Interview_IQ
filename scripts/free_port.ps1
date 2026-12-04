<#
.SYNOPSIS
  Frees a TCP port for the InterviewIQ sidecar without touching unrelated programs.

.DESCRIPTION
  If the port is held by a previous InterviewIQ sidecar (command line contains
  "sidecar.server"), that process is stopped. If any other program holds the port,
  nothing is killed and the script exits with code 2 so the user can decide.

.PARAMETER Port
  TCP port to free (default 8000).
#>
param([int]$Port = 8000)

$owners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique

foreach ($ownerPid in $owners) {
    if (-not $ownerPid -or $ownerPid -eq 0) { continue }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $ownerPid" -ErrorAction SilentlyContinue
    $cmd = if ($proc) { [string]$proc.CommandLine } else { "" }
    if ($cmd -match 'sidecar\.server') {
        Stop-Process -Id $ownerPid -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped previous InterviewIQ sidecar (PID $ownerPid)."
    }
    else {
        Write-Host "Port $Port is in use by another program (PID $ownerPid). It was NOT stopped."
        Write-Host "Close that program or use a different port, then run launch.bat again."
        exit 2
    }
}
exit 0
