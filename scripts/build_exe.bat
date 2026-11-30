@echo off
REM Build the MeshWeave launcher exe (Windows).
REM Output: dist\meshweave.exe  -- double-click to open the live HUD window.
cd /d "%~dp0.."
python -m PyInstaller --clean --noconfirm meshweave.spec
echo.
echo Built: dist\meshweave.exe
echo   double-click        -> live HUD window
echo   meshweave.exe serve -> stdio MCP server
echo   meshweave.exe status-> CLI status
pause
