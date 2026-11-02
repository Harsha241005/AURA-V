# One-click AURA-V demo: starts the MCP tool server, the A2A verifier and the Streamlit dashboard.
# Usage (from the AURA-V folder):   .\run_demo.ps1            (add -Reset to clear old incidents first)
param([switch]$Reset)
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"
if ($Reset) { & $py scripts\reset_db.py }
& .\scripts\services.ps1 restart
Write-Host "`nOpening dashboard at http://localhost:8501  (Ctrl+C here to stop the dashboard)`n"
& $py -m streamlit run app\streamlit_app.py --server.headless false --browser.gatherUsageStats false
