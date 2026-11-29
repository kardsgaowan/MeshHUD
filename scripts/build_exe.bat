@echo off
REM Build the AGENT-HUD launcher exe (Windows).
REM Output: dist\agent-hud.exe  -- double-click to open the live HUD window.
cd /d "%~dp0.."
python -m PyInstaller --clean --noconfirm agent-hud.spec
echo.
echo Built: dist\agent-hud.exe
echo   double-click        -> live HUD window
echo   agent-hud.exe serve -> stdio MCP server
echo   agent-hud.exe status-> CLI status
pause
