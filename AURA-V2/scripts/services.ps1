# Start / stop / restart the AURA-V2 background services (ports come from .env: MCP_PORT, A2A_VERIFIER_PORT).
# Usage:  .\scripts\services.ps1 start | stop | restart | status
# Only processes from THIS project's .venv are touched, so AURA-V (v1) services keep running.
param([string]$action = "restart")
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
$envVals = @{}
Get-Content (Join-Path $root ".env") | Where-Object { $_ -match '^\s*(\w+)\s*=\s*(.*)$' } | ForEach-Object { $envVals[$Matches[1]] = $Matches[2].Trim() }
$mcpPort = if ($envVals.MCP_PORT) { [int]$envVals.MCP_PORT } else { 8200 }
$a2aPort = if ($envVals.A2A_VERIFIER_PORT) { [int]$envVals.A2A_VERIFIER_PORT } else { 9101 }
$services = @(
    @{ name = "mcp_server.server";   port = $mcpPort; log = "data\mcp.log" },
    @{ name = "agents.verifier_a2a"; port = $a2aPort; log = "data\verifier.log" }
)
$ownVenv = [regex]::Escape((Join-Path $root ".venv"))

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
