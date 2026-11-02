# Start / stop / restart the AURA-V background services (MCP tool server :8100, A2A verifier :9001).
# Usage:  .\scripts\services.ps1 start | stop | restart | status
param([string]$action = "restart")
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
$services = @(
    @{ name = "mcp_server.server";   port = 8100; log = "data\mcp.log" },
    @{ name = "agents.verifier_a2a"; port = 9001; log = "data\verifier.log" }
)

$ownVenv = [regex]::Escape((Join-Path $root ".venv"))  # only this project's processes (AURA-V2 has its own)

function Stop-Services {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { $_.CommandLine -match $ownVenv -and $_.CommandLine -match "mcp_server\.server|agents\.verifier_a2a" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Start-Services {
    foreach ($s in $services) {
        Start-Process -WindowStyle Hidden -WorkingDirectory $root -FilePath $py `
            -ArgumentList "-m", $s.name -RedirectStandardError (Join-Path $root $s.log) `
            -RedirectStandardOutput (Join-Path $root ($s.log -replace "\.log$", ".out.log"))
    }
}

function Show-Status {
    foreach ($s in $services) {
        $up = $false
        for ($i = 0; $i -lt 30 -and -not $up; $i++) {
            $up = (Test-NetConnection 127.0.0.1 -Port $s.port -WarningAction SilentlyContinue).TcpTestSucceeded
            if (-not $up) { Start-Sleep -Milliseconds 500 }
        }
        "{0,-22} port {1}: {2}" -f $s.name, $s.port, $(if ($up) { "UP" } else { "DOWN (see $($s.log))" })
    }
}

switch ($action) {
    "start"   { Start-Services; Show-Status }
    "stop"    { Stop-Services; "stopped" }
    "restart" { Stop-Services; Start-Sleep -Milliseconds 800; Start-Services; Show-Status }
    "status"  { Show-Status }
}
