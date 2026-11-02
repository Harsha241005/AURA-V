# One-click AURA-V2 demo: starts the MCP tool server, the A2A verifier and the Streamlit dashboard.
# Usage (from the AURA-V2 folder):   .\run_demo.ps1            (add -Reset to clear old incidents first)
# Runs on its own ports (MCP 8200, A2A 9101, dashboard 8502), so AURA-V (v1) can run at the same time.
param([switch]$Reset)
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"
if ($Reset) { & $py scripts\reset_db.py }
& .\scripts\services.ps1 restart
Write-Host "`nOpening AURA-V2 dashboard at http://localhost:8502  (Ctrl+C here to stop the dashboard)`n"
& $py -m streamlit run app\streamlit_app.py --server.port 8502 --server.headless false --browser.gatherUsageStats false
